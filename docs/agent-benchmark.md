# Running a live agent trial

The [scripted replay](workflow-benchmark.md) checks repeatable edits and pixel fidelity. A live trial additionally measures the cost of finding, writing and correcting the solution. Use the same model, reasoning effort, tools, environment, time allowance and starting knowledge across three fresh contexts. Assign one of direct Blender Python, the 0.2.1 CLI and the checkout's CLI to each. Vary the order across repetitions and report failures as well as accepted trials. Keep network, documentation availability and any reusable modules comparable.

## Start and grade one trial

From the checkout after building, choose a new directory and run the initializer. It creates a 48 × 48 Blender project and the five-stage brief. Give the agent only that directory, the selected executable and the brief. Keep the reference implementation and grader outside its workspace. Retain the original fixture. Run on trusted files only.

```sh
pnpm bench:agent init /tmp/portrait-trial-a
# Run the agent and export its event log to the trial directory.
pnpm bench:agent score /tmp/portrait-trial-a
```

The grader generates an independent Blender Python reference in a fresh temporary directory, opens the candidate final.blend with automatic scripts disabled, checks geometry, shape key deltas, shader nodes and camera parameters and compares all five PNGs. An incomplete trace, incorrect project or excessive image error fails the command. The scorer does not launch or bill a model. It reads counts supplied by the host. Keep the raw run log for audit and verify that the reported previews came from the candidate.

## Event log

Write UTF-8 `trace.jsonl`, one JSON object per line in chronological order. Use integer milliseconds elapsed from the start of the task, including reasoning, tool time and retries. Record every model response using the provider's input and output usage. Record every tool call, including reads, writes and failed commands. For documentation and inspection calls also record tokens returned to the model. These are subsets of input, so the scorer reports them separately. Use the same tokenizer for these subsets across variants.

```jsonl
{"ms":550,"type":"model","inputTokens":380,"outputTokens":70}
{"ms":800,"type":"tool","kind":"docs","failed":false,"tokens":96}
{"ms":1300,"type":"tool","kind":"inspect","failed":false,"tokens":80}
{"ms":3250,"type":"tool","kind":"exec","failed":true}
{"ms":4200,"type":"tool","kind":"exec","failed":false}
{"ms":4280,"type":"preview","stage":1,"accepted":false}
{"ms":5500,"type":"preview","stage":1,"accepted":true}
```

These rows illustrate the schema only. Continue through accepted stages 2 to 5, including intervening model, tool and preview events. End with a single `{"type":"finish","ms":21000}` using the actual total elapsed time. A preview records each visual attempt. Only an accepted preview advances the stage. Record the first preview, the intervals between successive previews, time to each accepted stage, total time, model tokens, tool counts and failures. The visual gate is specific to this controlled task. Use separate human judgments for creative likeness and appeal.
