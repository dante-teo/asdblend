import { native } from "./native.js";
import { readFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
type Token = {
  v: string;
  line: number;
  col: number;
  raw?: [string, boolean][];
};
type Statement = { head: Token[]; body?: Statement[] };
function fail(t: Token, msg: string): never {
  throw Error(t.line + ":" + t.col + ": " + msg);
}
export function lex(source: string) {
  let s = source.replace(/\r\n?/g, "\n"),
    line = 1,
    col = 1;
  const tokens: Token[] = [];
  while (s) {
    const m =
      /^(?:[ \t]+|\/\/[^\n]*|\n|py\b[ \t]*\{|[A-Za-z_]\w*|(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?\w*|#\w*|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|==|!=|<=|>=|\*\*|[-+*\/%=<>.,:(){}@\[\]])/.exec(
        s,
      );
    if (!m) throw Error(line + ":" + col + ": unexpected " + s[0]);
    let part = m[0],
      t: Token = { v: part, line, col };
    if (part.startsWith("py") && part.endsWith("{")) {
      try {
        const rest = s.slice(part.length),
          [n, raw] = native(rest);
        part += Array.from(rest).slice(0, n).join("");
        t.raw = raw;
        t.v = "py";
      } catch (e) {
        fail(t, String(e));
      }
    }
    if (!/^(?:[ \t]|\/\/)/.test(part)) tokens.push(t);
    const lines = part.split("\n");
    line += lines.length - 1;
    col = lines.length === 1 ? col + part.length : lines.at(-1)!.length + 1;
    s = s.slice(part.length);
  }
  return tokens;
}
export function parse(ts: Token[]) {
  let i = 0;
  function block(open?: Token): Statement[] {
    const nodes: Statement[] = [];
    while (i < ts.length) {
      const t = ts[i++];
      if (t.v === "\n") continue;
      if (t.v === "}") {
        if (!open) fail(t, "unexpected }");
        return nodes;
      }
      const node: Statement = { head: [t] };
      nodes.push(node);
      if (t.raw) continue;
      if (t.v === "{") fail(t, "missing block target");
      let depth = Number(["(", "["].includes(t.v));
      while (i < ts.length) {
        const x = ts[i];
        if (x.raw) fail(x, "py blocks must be standalone statements");
        if (x.v === "}" || (!depth && x.v === "\n")) break;
        i++;
        if (x.v === "{") {
          node.body = block(x);
          break;
        }
        if (["(", "["].includes(x.v)) depth++;
        if ([")", "]"].includes(x.v)) depth--;
        if (x.v !== "\n") node.head.push(x);
      }
    }
    if (open) fail(open, "missing }");
    return nodes;
  }
  return block();
}
const id = /^[a-zA-Z_]\w*$/;
// These tokens cannot be the callee of a parenthesized selector target.
const boundaries = new Set(
  "return if elif while for in is not and or else yield await".split(" "),
);
function expr(ts: Token[]): string {
  const parts: string[] = [];
  const delimiters: string[] = [];
  for (let i = 0; i < ts.length; i++) {
    const t = ts[i];
    let v = t.v;
    if (v === "(" || v === "[") delimiters.push(v);
    if (v === ")" || v === "]") delimiters.pop();
    if (
      v === ":" &&
      (delimiters.at(-1) !== "(" || !id.test(ts[i - 1]?.v ?? ""))
    )
      fail(t, "use name:value inside calls");
    if (v === "=" && delimiters.length) fail(t, "use name:value for keywords");
    if (v === "@") {
      const name = ts[++i];
      if (!name || !id.test(name.v)) fail(t, "expected region");
      let region = name.v;
      while (ts[i + 1]?.v === "." && id.test(ts[i + 2]?.v ?? "")) {
        region += "." + ts[i + 2].v;
        i += 2;
      }
      let key = JSON.stringify(region);
      if (region === "group" && ts[i + 1]?.v === "(") {
        let end = i + 2,
          depth = 1;
        for (; end < ts.length; end++) {
          if (ts[end].v === "(") depth++;
          if (ts[end].v === ")" && !--depth) break;
        }
        if (depth) fail(t, "missing )");
        key = expr(ts.slice(i + 2, end));
        i = end;
      }
      let start = parts.length - 1,
        depth = 0;
      for (; start >= 0; start--) {
        const p = parts[start];
        if ([")", "]"].includes(p)) depth++;
        else if (depth) {
          if (["(", "["].includes(p)) depth--;
        } else if (boundaries.has(p) || (p !== "." && !id.test(p))) {
          break;
        } else if (start > 0 && parts[start - 1] !== "." && p !== ".") {
          start--;
          break;
        }
      }
      const obj = join(parts.splice(start + 1));
      if (!obj) fail(t, "missing selector target");
      v = "select(" + obj + ", " + key + ")";
    } else if (v.startsWith("#")) {
      if (!/^#[0-9a-f]{6}$/i.test(v)) fail(t, "expected #RRGGBB");
      v = 'rgb("' + v + '")';
    } else if (/^(?:\d|\.\d)/.test(v)) {
      const m = /^((?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)(\w+)?$/.exec(v)!;
      if (m[2]) {
        if (!["mm", "m", "cm", "um", "rad", "deg"].includes(m[2]))
          fail(t, "unknown unit " + m[2]);
        v = "unit(" + m[1] + ', "' + m[2] + '")';
      }
    } else if (v === ":") v = "=";
    parts.push(v);
  }
  return join(parts);
}
function join(p: string[]) {
  return p
    .map(
      (v, i) =>
        (i &&
        ![".", ",", ")", "]", "(", "["].includes(v) &&
        ![".", "(", "["].includes(p[i - 1])
          ? " "
          : "") + v,
    )
    .join("");
}
export function compile(source: string, library = true) {
  const tree = parse(lex(source)),
    lines: string[] = [],
    map: number[] = [];
  function emit(s: string, l: number) {
    lines.push(s);
    map.push(l);
  }
  function walk(nodes: Statement[], pad = "", fn = false) {
    for (const { head: h, body } of nodes) {
      const t = h[0],
        k = t.v;
      if (t.raw) {
        t.raw.forEach(([s, keep], i) =>
          emit(keep || !s ? s : pad + s, t.line + i),
        );
        continue;
      }
      if (
        [
          "import",
          "from",
          "def",
          "class",
          "try",
          "with",
          "global",
          "nonlocal",
          "raise",
          "assert",
          "del",
          "async",
        ].includes(k)
      )
        fail(t, "use a py block for Python statements");
      if (["fn", "for", "if", "else", "elif", "while"].includes(k)) {
        if (!body) fail(t, "expected block");
        emit(
          pad +
            (k === "fn" ? "def" : k) +
            (h.length > 1 ? " " + expr(h.slice(1)) : "") +
            ":",
          t.line,
        );
        walk(body, pad + "    ", fn || k === "fn");
        continue;
      }
      if (k === "return" && !fn) fail(t, "return outside function");
      if (!body) {
        emit(pad + expr(h), t.line);
        continue;
      }
      const keys = new Set<string>();
      const props = body.map((p) => {
        const [key, c, ...rest] = p.head;
        if (
          !id.test(key.v) ||
          c?.v !== ":" ||
          !rest.length ||
          p.body ||
          (p.head.filter((x) => x.v === ":").length > 1 &&
            !rest.some((x) => x.v === "("))
        )
          fail(key, "expected property: value, one per line");
        if (keys.has(key.v)) fail(key, "duplicate " + key.v);
        keys.add(key.v);
        return { key, value: expr(rest) };
      });
      if (
        h.some((x) => x.v === "=") ||
        (k === "render" && h.length === 1) ||
        h.at(-1)?.v === ")"
      ) {
        let prefix = expr(h);
        if (prefix.endsWith(")"))
          prefix = prefix.slice(0, -1) + (prefix.endsWith("()") ? "" : ", ");
        else prefix += "(";
        emit(
          pad +
            prefix +
            props.map(({ key, value }) => key.v + "=" + value).join(", ") +
            ")",
          t.line,
        );
      } else {
        if (!props.length) fail(t, "empty property block");
        for (const { key, value } of props)
          emit(pad + expr(h) + "." + key.v + " = " + value, key.line);
      }
    }
  }
  // Keep module docstrings and future imports before helper definitions.
  if (
    library &&
    tree.some((n) => !n.head[0].raw) &&
    tree[0]?.head[0].raw?.some(([s]) =>
      s.trim().startsWith("from __future__ import"),
    )
  )
    walk(tree.splice(0, 1));
  if (library && tree.some((n) => !n.head[0].raw)) {
    const runtime = readFileSync(
      new URL("../runtime.py", import.meta.url),
      "utf8",
    );
    for (const l of runtime.split("\n")) emit(l, 0);
  }
  walk(tree);
  const code = lines.join("\n") + "\n";
  const r = spawnSync(
    process.env.PYTHON || "python3",
    [
      "-I",
      "-c",
      `import sys
try: compile(sys.stdin.read(),'<generated>','exec')
except SyntaxError as e: print(e.lineno,e.offset,e.msg);sys.exit(1)`,
    ],
    { input: code, encoding: "utf8" },
  );
  if (r.status !== 0) {
    const [n, c, ...msg] = r.stdout?.trim().split(" ") || [];
    throw Error(
      (map[+n - 1] || "generated " + n) +
        ":" +
        c +
        ": " +
        (msg.join(" ") || r.error || r.stderr),
    );
  }
  return { code, map };
}
