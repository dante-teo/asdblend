# Execution model

src/compiler.ts lexes DSL tokens with line and column positions. src/native.ts uses the host CPython tokenizer inside an open delimiter to locate each py boundary, ignoring string and comment braces. Only source text passes through this build step. The recursive parser groups statements and nested block bodies into a tree. Emission validates block shapes, return scope, keywords, properties and literals. Expression token rewriting delegates precedence and final syntax checks to CPython compile without executing user code.

For inputs of at least 64 KiB both the tokenizer and syntax check read standard input from a private temporary file descriptor to avoid blocking a full synchronous child pipe. The host closes the descriptor and removes the temporary directory even on Python failure.

Mixed scripts embed runtime.py once. Python-only scripts skip reading that resource entirely. A standalone script needs no separate service, object bridge or Node dependency in Blender. The CLI keeps a generated-line to input-line map for execution diagnostics. Runtime helper frames remain in the traceback. Generated columns can differ after expansion. Configuration calls map to the block header.

Both execution modes use the same Blender arguments and source map. The default runner buffers the child’s output. The streaming runner pipes the original bytes to each destination and decodes a separate copy for traceback matching. It keeps a bounded tail per channel for split lines and a set of mapped source lines. Waiting for the child’s `close` event lets both pipes finish before reporting locations and removing temporary files. See [output and cancellation](compatibility.md#output-and-cancellation).

Add a helper first in py, move to a sibling module and import normally. For distribution add an ordinary function in runtime.py with the existing signature and docstring convention for API discovery. Add a real data assertion and regenerate the API reference. No compiler changes for new operations.

The CLI loads inspection.py, review.py and delivery.py through worker.py. Live review and one-shot commands share the same renderer. Packaging and handoff run in one-shot processes. Render recovery and handoff share the batch receipt lookup, PNG validation and output-to-source frame mapping in `runtime.py`. Preview and handoff use the same frame-rate conversion and FFmpeg encoder in `review.py`. Standalone compilation excludes these files. Categories come from section comments in runtime.py. After building, run `node scripts/api.mjs` to regenerate the reference from `asdblend api --json`.

## Procedural operations

Profiles, paths and surfaces are callables, sections are XY sequences, and authored meshes, materials, armatures and Actions use native Blender types. No new grammar, object bridge or compiler dispatch is needed. The agent can prototype an operation in a Python block or locally imported module before extracting a reusable helper. Scene-specific proportions, attachment points and gait math live in the example. Intent search in src/api.ts ranks runtime signatures, descriptions and a small local keyword index.

Standalone mixed scripts embed all helpers so closures and dynamic lookups work without an installed helper package. This increases the generated size for even a short mixed script. The runtime preserves public input bindings already supplied by hosts calling Python `exec`. It registers the documented helpers as an in-process `asdblend` module with dedicated globals. Sibling modules can keep calling `ab.grid` after a local script shadows `mesh`. As with any Python module, assigning a helper name in a script can shadow it. Use unique variable names. Live workers keep helper globals separate from each fresh edit namespace. Pure Python and `--no-lib` builds skip injection.

## Local .asdb libraries

The compiler resolves literal `use` paths from the importing file and confines them to the real entry directory. It embeds each library once with a source line map. A library key hashes its relative path and generated code, which includes the keys of nested imports. Changing a nested function therefore changes the fingerprint of each builder that uses it.

The runtime loads a library into its own namespace on first use and caches it for one execution. The compiler groups builders by their direct and indirect imports. The rebuild planner propagates changes in both directions within each group so a partial edit cannot split a shared material across two library instances. Only declared component dependencies determine build order. See [the material identity regression](../tests/modules.mjs).

## Optional live worker

src/session.ts starts a detached, background Blender. A per-user and per-directory name identifies a private request directory with owner and permission checks on POSIX. Each client writes a uniquely named JSON job and renames it into the inbox when complete. The main thread in worker.py consumes one job at a time. It publishes responses by the same rename protocol. One-shot reports and sessions share the Blender launcher arguments. The CLI validates review options before dispatch. The worker acknowledges a successful stop in its reply before the client removes temporary state. There is no network listener. This is a trusted local code execution interface. The temporary directory provides isolation between ordinary local users, with no sandbox for a script running under your account.

Live compilation uses the ordinary parser, syntax check and line map. The client omits the embedded helper source. The worker makes a fresh script namespace and copies preloaded helper bindings only for mixed scripts. Blender data and cached Python modules stay in the worker. Inspection defers expensive bounds scans until requested. Changes combine lightweight before and after signatures with dependency graph notifications. Review renders to a private folder and creates the requested image exclusively.

### Animation and camera isolation

Blender reevaluates animated properties when it returns to a frame. A round trip with `frame_set()` can therefore discard an unkeyed value. For explicit scene, frame, frame-list or scene-settings requests, `worker.py` saves a disposable copy and passes the request, checkpoint paths and last change summary to a one-shot worker. The live worker waits for its reply. This isolation also applies to previews attached to exec or watch. A plain current-pose query stays in the live process.

Rollback opens a working copy beside the checkpoint so relative asset paths keep the same base directory. Blender refuses to append from the file it currently has open. Keeping the checkpoint separate lets `compare --before` append its scene even immediately after rollback.

For each view, `review.py` temporarily unbinds timeline cameras during rendering and restores the bindings and scene camera on exit. The checkpoint scene receives a copy of the current evaluated camera pose and optics. Both images use the same crop. The worker removes the temporary scene and its imported data after comparison.

### Component rebuilds

The compiler lowers top-level components to zero-argument Python builders, checks and orders their declared edges and fingerprints emitted code plus shared setup. The runtime stores a registry in a scene custom property and opaque ownership identifiers on newly created local data. It follows prerequisites and invalidated consumers through a work queue, checks ownership and external users for the complete replacement set, then rebuilds in dependency order. The same plan supplies the built, kept and skipped lists and the reasons shown by `--explain`. Live replacement takes one recovery copy per dirty batch. A no-op does not write a snapshot. Component names are scoped to a scene. See [component boundaries](language.md#components).

### Watch ownership

The foreground watcher in src/watch.ts serializes stable content changes through the ordinary exec path. The worker saves a private starting scene and issues exclusive editing access to one watch token. Another watch, a manual edit or rollback discards the token and its snapshot. The worker signals supersession explicitly so script output cannot be mistaken for a lost session. A stale token cannot replace the scene or stop the worker. Plain rebuilds and removals of previous component names restore a working copy inside the atomic edit boundary. On failure the pre-edit recovery copy still contains the last successful revision.

The worker scopes a source loader to the trusted project tree. It reads fresh source bytes and reports fingerprints from the code actually compiled, including failed imports. The worker retains earlier dependencies through failed or partial builds and replaces them after a complete rebuild. The watcher polls that returned set and sends only changed fingerprints. Local sources are evicted around watch revisions and explicit `exec --reload` calls. If a different project cached a Python module with the same name, the worker sets its module tree aside and restores it after the edit, including on failure. Component plans refresh selected builders for dependency discovery and changes.

### Delivery

Scene-settings reviews and `renderBatch` use one temporary-settings renderer. Batch jobs stage each frame in its output filesystem and publish it with an exclusive hard link. An immutable manifest and per-frame checksums guard resume. A separate hard link to each published frame lets repair distinguish in-place damage from a replacement at the same path. Rate changes compose Blender time remapping with the original scene mapping so Cycles can evaluate the shutter interval in the new timeline. See [sequence delivery](production.md#resume-a-frame-sequence).

## Portable inputs and output checks

Shot checks call ordinary runtime functions through the existing scene and timeline scopes. Triangle queries operate on temporary evaluated meshes. Sampling uses Blender camera projection and returns ordinary dictionaries. Audio strips and gain keys are native sequencer and animation data. All operations are available in mixed scripts or the in-process Python module. The language has no product, shot or editor-specific constructs.

Bundle creation reuses the worker's local Python import tracking. During the build an input callback records source assets consumed by helpers, including imports that become editable curves. The entry, imported modules and declared inputs are checked again before publishing. Blender file dependencies are checked separately. Creating the directory exclusively and publishing the manifest last keeps existing paths protected. `bundle --verify` reads the listed files without running the entry script.

Batch overrides identify the Cycles sample count by output number. The handoff reads existing manifests, validates receipt hashes and PNG dimensions, and derives source times with the same frame-rate mapping as rendering. For a movie, frame links are numbered privately from zero, with a copy fallback across filesystems. Review and handoff share a single-threaded FFmpeg encoder. Optional AAC stream copying compares compressed packet content and timing before publication. These command implementations stay outside the standalone runtime.
