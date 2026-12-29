# Editing existing projects

## Inspect, edit and verify a copy

Run these commands from the checkout after the [source setup](../README.md#get-started). Use a directory with fresh output names. The [drawer example](../examples/drawer.asdb) starts from Blender’s factory scene. It parents a cylinder to the animated Cube and keys the camera lens.

```sh
./dist/cli.js run examples/drawer.asdb --threads 1 --output drawer.blend
./dist/cli.js inspect drawer.blend
./dist/cli.js inspect drawer.blend --find '*cyl*' --json
./dist/cli.js inspect drawer.blend --object Cylinder --frame 11 --json
./dist/cli.js inspect drawer.blend --camera --frame 21 --json
```

At frame 11, the cylinder’s local Y is 0 and its world Y is −0.5. Its parent moved it. The camera report at frame 21 shows a 52 mm lens. The lens keys appear under `dataAnimation` because the camera data owns the lens.

Save this as `lens.asdb` to change only the final focal length. The assertion checks the evaluated value before the CLI saves a copy.

```text
cam = lookup("Camera")
keys(cam.data,"lens",[(21,60)])
py {
    import bpy
    bpy.context.scene.frame_set(21)
    assert cam.data.lens == 60
}
```

```sh
./dist/cli.js check lens.asdb
./dist/cli.js run lens.asdb --input drawer.blend --output candidate.blend --threads 1
./dist/cli.js inspect candidate.blend --camera --frame 1 --json
./dist/cli.js inspect candidate.blend --camera --frame 21 --json
```

Check `object.lens` for 45 mm at frame 1 and 60 mm at frame 21. The source file still has 52 mm at frame 21. For your own scene, check the object name and shared data before editing.

## Follow a running job

Save this as `camera.asdb`. It uses the default camera in a fresh scene. The two camera data edits go together so they finish before Blender can share the action with the camera object.

```text
cam = lookup("Camera")
py {
    print("Keying lens and focus", flush=True)
}
keys(cam.data,"lens",[(1,35),(24,50)])
keys(cam.data,"dof.focus_distance",[(1,3),(24,4)])
py {
    print("Keying camera position", flush=True)
}
keys(cam,"location.x",[(1,0),(24,1)])
```

```sh
./dist/cli.js run camera.asdb --stream --threads 1 --output camera.blend
./dist/cli.js inspect camera.blend --camera --frame 24 --json
```

At frame 24, check that `object.lens` is 50 and the first component of `object.local` is 1. Under `object.dataAnimation`, look for both `lens` and `dof.focus_distance` with frames `[1, 24]`. Keying the focus distance leaves the depth of field enable switch unchanged.

`flush=True` makes Python send each message immediately. Blender can also write its own logs. If you launch the CLI from another process, read both stdout and stderr as they arrive and wait for the exit code before using the saved file. Closing a log reader leaves the job running. See [output and cancellation](compatibility.md#output-and-cancellation) for how to stop it.

## Reading inspection results

Start with the summary. Use `--find` with a quoted, case-insensitive glob, then `--object` with an exact scene name or `--camera` for the active camera. Add `--frame` to evaluate a particular frame and `--json` for machine-readable output.

| Detail field | How to use it |
| --- | --- |
| `local`, `origin`, `matrixWorld` | Compare parent-relative translation with the world origin and full world transform. |
| `bounds` | Read world-space minimum, maximum, midpoint and dimensions. Cameras and objects without measurable vertices can return `null`. |
| `dataObjects`, `materials` | Check which objects share the data and how each material slot is linked. Material user counts include Blender data-block users. |
| `animation`, `dataAnimation` | Check active action paths, component indices and frame ranges on the object and its data. Drivers and NLA mixing are outside these lists. |
| `viewport`, `hideRender` | Check view-layer visibility and the object’s own render exclusion flag. Neither establishes final pixel visibility. |

Inspection runs single-threaded Blender with factory settings and automatic Python execution disabled. It never saves the project. Add-ons and scripted drivers may evaluate differently.

For a scene-wide breakdown, [profile the saved project](profile.md). Use `profile` to rank meshes and native hair by size, then `inspect --object` to check the parent, materials and shared data before editing a specific object.

## Measurements

`bbox` scans converted vertices in the viewport dependency graph, at the current frame. The cost grows with vertex count. Its center is halfway between opposite corners. Object origins can be arbitrarily far away. Local coordinates use the root object's axes, including for recursive queries. Original geometry excludes modifiers. Children include hidden objects. Instances and unsupported geometry need custom Python. Transform helpers assume ordinary unconstrained object parenting without shear, drivers or delta transforms. Set the frame first, then measure. Use Python for bone parenting or special rigs.

`project` and `screenBounds` use full-frame camera coordinates before clipping, compositing and occlusion. A point inside the frame can still be hidden. Test a specific line of sight with `raycast`, and check reflections in a small matching render. `fitCamera` fits a conservative box along camera axes. It leaves lens, clipping planes and orientation unchanged.

For a flat outline, `curve(points,fill:True,radius:0,extrude:9mm)` discards input Z and extends 9 mm on each side of the XY plane. The total thickness is 18 mm. Use `closed:True` without fill to close a 3D path while keeping its Z coordinates.

## Scoped animation edits

Run this independent example in a fresh factory scene. It removes the frame 21 Y key and then adds the lens animation.

```text
cam = lookup("Camera")
keys(cam,"location.y",[(1,-5m),(21,-3m)])
clearKeys(cam,"location.y",12,21)
keys(cam.data,"lens",[(1,45),(21,52)],interpolation:"LINEAR")
```

Pass the Blender data-block that owns the property. For instance, `cam` owns `location`, and `cam.data` owns `lens` and `dof.focus_distance`. A component suffix selects one channel.

Blender can reuse a key within 0.01 frame of the requested time. Interpolation follows the updated key. For removal, inclusive endpoints use Blender’s single-precision frame coordinates. Removal leaves empty curves in place.

**Choose the action owner and slot.** Blender 5.3.1 can put camera transforms and lens animation in two slots of one action. Inspect `--camera --fields action,dataAction`. Once both owners use that action, `keys` and `clearKeys` require an [explicit slot](production.md#select-a-shared-action-slot). For example, use `keys(cam.data,"lens",[(8,55)],slot:cam.data.animation_data.action_slot)` to edit optics when that slot is uniquely bound.

For example, moving the position edit between the lens and focus edits in the [camera walkthrough](#follow-a-running-job) can produce this error on the focus line.

```text
ValueError: Cannot edit action "CameraAction": shared action with 2 real users (owner=CAMERA, slot=CACamera)
```

Here `CAMERA` identifies the camera data. The camera object uses a different slot in the same action. The count excludes Blender’s fake user, which keeps an action saved even when nothing uses it. If the action has a single user, check the specific reason reported for the layer count, strip count, missing slot or NLA tweak mode.

The action must have one layer, one strip and an active slot outside tweak mode. For explicit edits the slot must have exactly one owner and that owner must reference the action only once. Editing a shared data-block still affects its users. Inspect data users first. As with native Python, errors can leave earlier operations in memory.

## Editing a shared material

Use an existing, nonempty material slot. This example expects one Principled BSDF with unlinked Metallic and Roughness inputs.

```text
o = lookup("Cube")
m = uniqueMaterial(o)
shader = findNode(m,"ShaderNodeBsdfPrincipled")
setInput(shader,"Metallic",.98)
noise = node(m,"ShaderNodeTexNoise")
link(noise,"Fac",shader,"Roughness")
```

`uniqueMaterial` copies the material into an object-linked slot, preserving the shared mesh. Use `replaceMaterial` to put a different material in that slot. `assign` appends a slot to the underlying data, which can affect every object using it. Nested node groups and images can remain shared. Existing connections are protected. Choose a specific node through native Python for ambiguous graphs. For per-ray visibility use native properties such as `o.visible_camera = False`.

## Rendering

| Starting point | Use | What happens on a second run |
| --- | --- | --- |
| Saved `.blend` | [`asdblend render`](production.md#resume-a-frame-sequence) | Add `--resume` to verify existing frames and render missing ones. |
| Scene being built in a script | [`renderBatch`](production.md#resume-from-a-script) | Pass `resume:True` with the same revision and settings. Change the revision and output directory after editing the scene. |
| Single PNG or short sequence without a manifest | `render` helper below | Supply fresh paths or select only missing frames. |

The two batch interfaces restore temporary render settings and can resume interrupted jobs. The `render` helper leaves its render settings on the scene.

Check `./dist/cli.js doctor --devices --json` before requesting a GPU. Look for the target type in `devices`. The `backends` list reports compiled support. Device selection applies to the current Blender session.

```text
device("CPU")
render(out:"review",frames:[1,11,21],size:(24,16),samples:1,denoise:False)
```

The directory receives 0001.png, 0011.png and 0021.png. Before writing any image, the helper checks every requested frame against Blender’s supported range and checks destinations for collisions. Sequence rendering restores the original frame. Render settings remain changed and completed files survive interruption. Use a fresh directory. For existing quality settings pass `engine:None,size:None,samples:None`. To retry an interrupted sequence, pass only the missing frames. The helper does not validate or skip existing images.
