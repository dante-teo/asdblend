// Read provider-reported counts. Source sizes are not model usage.
export function summarize(trace) {
  const events = trace
    .trim()
    .split(/\r?\n/)
    .map((row) => JSON.parse(row));
  const count = (n) => {
    if (!Number.isSafeInteger(n) || n < 0)
      throw Error("Expected nonnegative integer trace count");
    return n;
  };
  const m = {
    inputTokens: 0,
    outputTokens: 0,
    turns: 0,
    toolCalls: 0,
    failedCalls: 0,
    documentationTokens: 0,
    inspectionTokens: 0,
  };
  let last = 0;
  const previews = [];
  const accepted = [];
  for (const event of events) {
    if (count(event.ms) < last) throw Error("Trace time went backwards");
    last = event.ms;
    if (event.type === "model") {
      m.inputTokens += count(event.inputTokens);
      m.outputTokens += count(event.outputTokens);
      m.turns++;
    } else if (event.type === "tool") {
      m.toolCalls++;
      if (typeof event.failed !== "boolean")
        throw Error("Expected tool failure flag");
      if (event.failed) m.failedCalls++;
      if (event.kind === "docs") m.documentationTokens += count(event.tokens);
      if (event.kind === "inspect") m.inspectionTokens += count(event.tokens);
    } else if (event.type === "preview") {
      if (
        event.stage !== accepted.length + 1 ||
        typeof event.accepted !== "boolean"
      )
        throw Error("Unexpected preview stage or decision");
      previews.push(last);
      if (event.accepted) accepted.push(last);
    } else if (event.type !== "finish" || event !== events.at(-1))
      throw Error("Unexpected event " + event.type);
  }
  if (
    !m.turns ||
    !m.toolCalls ||
    accepted.length !== 5 ||
    events.at(-1).type !== "finish"
  )
    throw Error("Incomplete trial");
  return {
    ...m,
    iterations: previews.length,
    totalTokens: m.inputTokens + m.outputTokens,
    firstPreviewMs: previews[0],
    revisionMs: previews.slice(1).map((t, i) => t - previews[i]),
    acceptedMs: accepted,
    totalMs: last,
  };
}
