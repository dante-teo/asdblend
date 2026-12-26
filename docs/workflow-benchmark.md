# Five-edit portrait workflow

Three rounds in rotating order on Blender 5.3.1, Node v26.14.0, one thread, 48 × 48 Cycles CPU, one sample. Each workflow starts from a separate copy of the same fixture. It adds 24 tapered locks, deforms one cheek with a weighted key, constructs a procedural pigment and bump shader, fits two landmarks and revises the hair and cheek after checking the key. Each edit produces a preview. The final project is saved, reopened and rendered again for scoring.

Approach | Source tokens | Command tokens | Stdout tokens | Inspection subset | CLI calls | First preview ms | Mean revision ms | Total ms | Worst frame MAE
---|---:|---:|---:|---:|---:|---:|---:|---:|---:
Blender Python | 791 | 144 | 1130 | 18 | 5 | 945 | 982 | 4866 | 0.0000000
asdblend 0.2.1 | 571 | 103 | 1178 | 18 | 5 | 1095 | 1067 | 5306 | 0.0000000
asdblend 0.4.0 | 279 | 55 | 160 | 38 | 5 | 1076 | 110 | 1534 | 0.0000017

Each variant ran first, second and third once. Times and stdout counts are the median of three runs. Mean revision time averages the four intervals after the first preview in each run. Worst frame MAE covers all 15 frames per approach. Every preview and reopened final render passed the pixel gate. The independent verifier checks hair count, taper, radius, weighted vertex deltas, key value, shader nodes and camera fit in the saved files. Mean absolute error (MAE) uses decoded RGBA in [0,1]. The per-frame limit is 0.001, with at most 0.5% of channels differing by more than 0.05. This tests fidelity to the fixture, without judging artistic quality.

These are scripted runs with five prescribed iterations apiece, zero retries and no documentation calls. Source, command arguments and stdout are tokenized separately with o200k_base. Inspection is part of stdout. No model was called, so these counts exclude prompts, model usage, reasoning and image tokens. The [agent trial protocol](agent-benchmark.md) records those separately from a live agent trace.

Python and 0.2.1 reopen the preceding project between edits. The current CLI uses one session, including start, save and stop in the total. Both old workflows use a closed-form fit specific to this fixture. The current version uses the general landmark solver. All three workflows include the key query in edit four. The live CLI starts with edit one and saves and stops with edit five. File writes are timed but are not separate CLI calls. Fixture creation, baseline compilation, tokenization, scoring and human decision time are excluded. Tool outputs include normal Blender stdout, which varies by installation. Local timings include startup and cache effects.

Reproduce with `pnpm bench:workflow` in a checkout with the v0.2.1 tag or set ASDBLEND_BASELINE to the 0.2.1 executable. See bench/edits.mjs, bench/workflow.mjs and bench/portrait.py.
