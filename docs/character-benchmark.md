# Character revision benchmark

The [Finch scene](../examples/courier.asdb) uses 5012 source tokens including 20 inline Python tokens. It is built once with asdblend 0.4.0. Both runtimes start each edit from an identical copy of that file. This compares the cost of **revisions**. It excludes creating the original model, helper implementation, docs lookup, and agent retries.

![Finch in the station](courier.png)

433 source tokens on 0.3.0 and 289 on 0.4.0 (33.3% reduction). Inline Python accounts for 55 and 0 of those tokens respectively.

Revision | Old tokens | New tokens | Old inline | New inline | Old ms | New ms | Changed pixels | Mean RGB difference
---|---:|---:|---:|---:|---:|---:|---:|---:
Cuff on posed shin | 112 | 54 | 34 | 0 | 3.83 | 6.20 | 99 | 0.000000
Tapered aerial | 79 | 59 | 9 | 0 | 3.41 | 3.45 | 215 | 0.000000
Curved belt inlay | 68 | 51 | 9 | 0 | 3.21 | 3.78 | 147 | 0.000000
Deck lights | 75 | 56 | 3 | 0 | 3.68 | 4.58 | 854 | 0.000000
Looping head nod | 99 | 69 | 0 | 0 | 3.61 | 3.74 | 3180 | 0.000000

All 30 scripted edit runs completed without execution errors. Blender 5.3.1 checked evaluated geometry, instance positions or bone poses according to the task. Changed pixels compare the current edit with the untouched fixture. Mean RGB difference compares old and new edits under the same camera, light, pose and seed in decoded linear color at 96×96, two Cycles samples, one thread. Small differences can result from stochastic sampling and object ordering. The checks cover these specific views and properties.

Reproduce with `pnpm bench:character` from a checkout with the v0.3.0 tag. The paired scripts in bench/character.mjs use the current compiler for both sources and the tagged or working tree runtime. Blender probes in bench/character.py take the median of three warm executions per side, alternating order, including Python execution and view layer update. Timings exclude file loading, runtime preload, DSL compilation, rendering and verification. Token counts use o200k_base. The ordinary test suite checks the walk at every frame, hair topology and jacket weight coverage.
