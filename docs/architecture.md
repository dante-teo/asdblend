# Execution model

src/compiler.ts lexes DSL tokens with line and column positions. src/native.ts uses the host CPython tokenizer inside an open delimiter to locate each py boundary, ignoring string and comment braces. Only source text passes through this build step. The recursive parser groups statements and nested block bodies into a tree. Emission validates block shapes, return scope, keywords, properties and literals. Expression token rewriting delegates precedence and final syntax checks to CPython compile without executing user code.

Mixed scripts embed runtime.py once. Python-only scripts skip reading that resource entirely. No runtime process, object bridge or Node dependency in Blender. The CLI keeps a generated-line to input-line map for execution diagnostics. Runtime helper frames remain in the traceback. Generated columns can differ after expansion. Configuration calls map to the block header.

Both execution modes use the same Blender arguments and source map. The default runner buffers the child’s output. The streaming runner pipes the original bytes to each destination and decodes a separate copy for traceback matching. It keeps a bounded tail per channel for split lines and a set of mapped source lines. Waiting for the child’s `close` event lets both pipes finish before reporting locations and removing temporary files. See [output and cancellation](compatibility.md#output-and-cancellation).

Add a helper first in py, move to a sibling module and import normally. For distribution add an ordinary function in runtime.py with the existing signature and docstring convention for API discovery. Add a real data assertion and regenerate the API reference. No compiler changes for new operations.

The CLI builds inspection reports from runtime helpers and inspection.py in a temporary Blender script. Only the CLI loads the report code. Categories come from section comments in runtime.py. After building, run `node scripts/api.mjs` to regenerate the reference from `asdblend api --json`.
