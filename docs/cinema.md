# Directing a shot

Available in 0.6.0. The [dolly example](../examples/dolly.asdb) follows a bouncing ball, shifts focus and settles over a block.

## Pose a camera

```text
c=camera((0,-6,1))
goal=cameraPath(c,[
    (1,(0,-6,1),(0,0,0),45),
    (10,(1,-5,2),(.2,0,0),50),
    (21,(2,-5,2),(0,0,.3),55)
])
checkCamera(range(1,22),maxTurn:10deg)
```

Each row supplies a frame, camera position in world coordinates, aim point in world coordinates and focal length in mm. The helper creates native location and lens keys, plus a separate aim Empty. Pass that Empty back with `aim:goal` to revise the same path. For coordinates, the aim has the same easing as the position. If any aim is an Object, name or callback, all aims are evaluated at the sample time and blended between poses with smoothstep. Keep targets independent of the camera. A callback takes `(scene,frame)` and returns an object, name or XYZ.

By default the camera aims along local −Z with +Y up and focuses on the aim. Near vertical, rotation follows the previous orientation to avoid a roll reversal. Bake densely for fast moves. `step:2` samples every other frame plus all pose frames. With `constantSpeed:True` only the position track changes to equal-time samples along an arc-length spline with linear keys. Interior position times no longer constrain that track. Speed is approximate between samples. Keep distinct successive positions for a spline.

For independent timing, author location, lens and subject motion separately. Rebake after editing any driving track. Supply `focus:None` to leave existing DOF settings alone. A different target uses its depth along the view direction. Manual focus replaces any focus-object binding on the camera data.

```text
c=camera((0,-5,2))
subject=lookup("Cube")
keys(c,"location.x",[(1,0),(13,1)])
keys(c.data,"lens",[(1,45),(13,52)])
fn rack(s,f) { return mix((0,-1,0),(1,0,0),smoothstep(3,12,f)) }
bakeCamera(c,subject,range(1,14),focus:rack)
```

Use an editable, unparented perspective camera with Euler rotations, no constraints, delta transforms, drivers or NLA, and single-user camera data. The camera and its data can share one Action in distinct, uniquely bound slots. Outside users block edits. Path creation replaces location, lens and aim keys within the pose range. Baking replaces rotation and optional manual focus keys within the sample range. Both reject an edit before changing tracks if Blender could overwrite a key just outside the interval (within 0.01 frame at Blender precision). Move the endpoint or explicitly include that key. Both restore the scene time and re-evaluate animation. Work on a copy or use live `exec --atomic` for recovery on invalid input.

For a stationary camera use `composeCamera(c,subject,anchor:(.5,.6),width:.4)` before keying. This translates the camera along all three axes with fixed rotation and lens. It fits the horizontal extent and centers projected bounds at the normalized position, measured from bottom left. Shift and pixel aspect are included. Check the vertical margins with `checkFraming`. Very tall subjects can extend beyond the image. Projection uses the same vertex and hair bounds as `screenBounds`.

## Direct timing

```text
o=lookup("Cube")
land=beat("Land",13)
animate(o,"location.z",[(1,2),(land,0),(19,.1)],ease:["QUAD:IN","BACK:OUT"])
animate(o,"rotation_euler.y",settle(land,land+24,0,.08),ease:"LINEAR")
retime([o],1,37,offset:4,markers:["Land"])
```

Read an existing marker with `beat("Land")`. Its integer value is captured at build time. Pass a single easing name or one per outgoing segment. Use Blender's native CONSTANT, LINEAR, BEZIER (also called smooth), or SINE, QUAD, CUBIC, QUART, QUINT, EXPO, CIRC, BACK, BOUNCE and ELASTIC with optional `:IN`, `:OUT` or `:IN_OUT`. `animate` inserts keys and preserves intervening keys. Use `clearKeys` before replacing an entire interval. Python callers can supply a one-shot iterable of easing names to `cameraPath` or `stagger`. Both validate the sequence before writing the tracks. Stagger repeats the track with a frame delay and deterministic amplitude variation. A damped sine from `settle` has zero displacement at both ends. Use sufficient samples.

Retiming applies a positive scale about the given start, then an offset in frames. Supply IDs for all their active channels or pairs like `(o,"location.x")`. Include both camera and camera data when they share an Action. Only named ordinary timeline markers move. A marker must land on an integer. Retiming preflights the group for key collisions and preserves manual handle timing. Blender recalculates automatic handles. It leaves NLA timing, drivers, modifiers and sound strips alone. Sample the timeline again after edits.

## Review in motion

```sh
asdblend run examples/dolly.asdb --threads 1 --output shot.blend
asdblend preview shot.blend --movie --frames 1:37 --profile motion --size 96 -o movement.mp4
asdblend preview shot.blend --movie --frames 5:24 --profile delivery --size 96 --region 8,4,80,56 -o detail.mp4
```

Install FFmpeg with libx264 for movie review. This is optional for PNGs, inspection, execution and compilation. Request one view and consecutive integer frames. A movie also works with `exec` or `watch --preview shot.mp4 --movie --frames 1:37`. Revision outputs get numbered filenames. Output paths must be unused.

| Profile | Image settings |
| --- | --- |
| look (default) | Fast Cycles CPU review, one sample by default |
| motion | Fast review with neutral material override and no secondary bounces or motion blur |
| delivery | Saved scene settings, equivalent to `--scene-settings` |

All three use the review size, default 256 on the long edge. For a crop, pass a fixed pixel `--region` in review coordinates, measured from top left. Variable crop dimensions fail. The encoder pads odd sizes to even dimensions at the right and bottom. Temporary PNGs are stored on disk. H.264 is lossy. Use matching PNGs for pixel checks.

Use `--audio` for a stereo AAC mix of the scene's sequencer sound at the selected frame range. The sequence must contain sound, and the interval must lie inside the scene range. Blender's final audio block is trimmed to the frame duration. This is a new review mix. For packet-preserving delivery with an existing AAC track, [use handoff with --copy-audio](reliability.md#preserve-approved-audio) in 0.8.0 or later. Picture still comes directly from the camera. Composited sequencer video and multiview output remain outside review.
