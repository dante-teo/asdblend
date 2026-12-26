# Five edits to the portrait fixture

Use only the assigned authoring workflow. Preserve base.blend. Each edit builds on the previous one. Render the result of each numbered edit to 1.png through 5.png using the fixture's existing 48 × 48 Cycles CPU settings, one thread and one sample. Check the results before the next step. Deliver the editable final.blend and keep the authored scripts.

1. Add one 3D POLY curve object named Hair with 24 open locks. Set bevel depth to 0.08 and bevel resolution to zero. For i from 0 through 23, use a = i × 2π / 24, x = cos(a), y = sin(a). The three XYZ points are (0.8x, 0.8y, 0.58), (0.72x, 0.72y, 1) and (0.42x + 0.22, 0.42y, 1.22). Their radius multipliers are 1, 0.6 and 0.2.
2. Create a relative shape key named Cheek on Face. Shift vertices by up to −0.16 along local Y around (0.45, −0.85, 0). For distance d, use t = max(0, 1 − d / 0.65) and weight t²(3 − 2t). Set the key value to 1.
3. Assign Face a new Principled material. Mix linear RGB (0.5, 0.13, 0.08) and (0.9, 0.57, 0.24) with the factor of a default noise texture at scale 8 in generated coordinates. Feed that factor into bump height with distance 0.01. Keep other shader defaults.
4. Keep the camera pose. Fit lens and XY shift to project world points (−0.5, 0, 0) and (0.5, 0, 0) to top-left pixel coordinates (15, 21) and (31, 21) respectively. Inspect and report the actual Cheek value.
5. Reduce Hair bevel depth to 0.05 and the Cheek value to 0.55. Render and save the final file.

Use fresh paths for retries. Keep the accepted images under the requested names.
