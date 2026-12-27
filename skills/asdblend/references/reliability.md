# Production checks and delivery

Use 0.8.0 or later. Inspect the scene and camera first. Give pixel checks the intended render size. Use point checks for motion, simple mesh proxies for collision and a few tiny proof renders for appearance. Preserve the original, use fresh destinations and render with one thread for tests.

```text
o=lookup("Cube")
c=camera((0,-6,0))
focusOn(c,o)
lens=checkFocus(o,[1,8,16],maxBlurPixels:1)
travel=checkMotion(o,range(1,17),maxJerk:.01)
pixels=checkScreenMotion(o,range(1,17))
hold=checkHold(o,range(12,17),maxPixels:1)
py { print(pixels["peaks"],hold["passed"]) }
```

Use increasing sample times and name a subject or supply a world point. A hold measures drift from the first position. Speed, acceleration and jerk use frames as the time unit. Check edges too if rotation or zoom matters. Thin-lens blur is an estimate. An absent threshold gives a measurement for motion.

```text
o=lookup("Cube")
c=camera((0,-6,0))
prop=move(box(1,.2,1),(.6,-2,0))
gap=checkClearance(o,prop,[1,2],minimum:1cm)
view=checkVisibility(o,[1],grid:16,raiseOnFail:False)
hit=checkOcclusion(o,prop,[1],grid:16,raiseOnFail:False)
py { print(view["coverage"],hit["maximum"]) }
```

Read offscreen and blocker counts separately. Rays use visible viewport meshes, skip disabled render geometry and respect Cycles camera visibility. A hidden blocker gives zero occlusion. Rays ignore material opacity. Clearance is unsigned triangle separation. Check containment, hair, instances and legibility independently.

For native sound strips use `sound("cue.wav",at:12,volume:.8,pack:True)`. Trim, duration and linear fades take frames. Auto placement chooses a free channel. Use `preview --movie --audio` for the sequencer mix. Use `packAssets()` to embed supported local images, sounds and fonts before saving a copy.

The following commands use the asdblend checkout. In another project, substitute your own entry file, included dependencies and review script.

```sh
asdblend bundle examples/vanity.asdb --include vanity-review.asdb --output project
asdblend bundle project --verify
asdblend run project/source/vanity-review.asdb --threads 1 --input project/scene.blend
asdblend render project/scene.blend --frames 1:8 --samples 1 --size 72 --sample-overrides 8=3 --output seq
asdblend handoff seq --frames 1:8 --movie --output edit.json
```

Use `--json` for a terminal report. Inspect the handoff file separately. Each frame’s `number` identifies the PNG, `sourceFrame` gives Blender time and `pts` starts at zero for the cut. Multiply `pts` by `timeBase[0] / timeBase[1]` for seconds.

Bundle from trusted code. The working directory is the entry directory or `--import-root`. Keep dependencies there. Use `--include` for opaque reads. Inspect the manifest and test a rebuild from the copied source. A packed asset’s original path is inferred as a source only if its bytes still match. Verification checks hashes. Review for private inputs before sharing.

Repeat the full sample plan on resume. Keep receipts with the PNGs. For a reviewed join, `--splice 5=tail` reads frame 5 and later from a compatible second batch. The JSON lists timing, revisions and hashes. Compare the frames on both sides of the join for lighting and exposure changes. For an excerpt use `--sound mix.wav --movie` with a mix starting at scene start. Without `--movie`, the timing file only records the audio path, hash and offset. For an approved AAC track that exactly spans the picture, start at scene start and use `--sound approved.m4a --copy-audio --movie`. Movie output needs FFmpeg with libx264. Packet verification needs ffprobe.
