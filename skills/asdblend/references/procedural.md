# Procedural scenes in 0.4.0

Use `asdblend api NAME --examples` for exact signatures. Start from small functions and native Blender objects. Formalize a new operation in a `py` block first. Keep asset-specific proportions, silhouettes and motion in the scene.

## Shape and fit

- `profile([(0,.2),(.5,1),(1,0)])` returns a scalar function. Smooth preserves shape, linear joins successive knots. `mix` extrapolates, `smoothstep` clamps.
- `spline(points)` returns a normalized path with approximate distance sampling. Use `pathPoints` and `tangentAt` for placement. Closed paths omit the duplicate endpoint. Try `api --search "tapered hair locks"` for sweeps. Set the width axis across the path. Use zero scale only for an open tip. Use `groom` for distributed strands.
- Use `ellipse`, `roundedRect` or `polygon` for XY sections. `loftProfiles` matches first points, `extrude` accepts separate interior holes, `revolve` turns radius and Z pairs around the Z axis.
- Sample a body with `grid`, then derive panels from the same callable. Check winding and inspect tight bends. Surface offset has no collision solver. For existing geometry, use a `surfaceSampler` ray snapshot.

```text
body=loftSurface([(0,.4,.3),(.6,.3,.2),(1,.44,.27)])
torso=grid(40,24,body,wrap:True)
panel=surfacePatch(offsetSurface(body,2cm),u:(.05,.95),v:(.1,.98))
coat=grid(32,20,panel)
solidify(coat,4mm)
assign(smooth(coat),toon(#b64034,shadow:#621830))
```

## Rig and repeat

```text
rig=armature("Rig")
root=bone(rig,"Root",(0,0,-.9),(0,0,.9))
bind(sphere(),rig)
a=clip("Tilt",24,loop:True)
track(a,rig,root,"rotation_euler.z",[(1,0),(13,20deg)])
play(rig,a,repeat:4)
```

Build and mirror rest bones before adding poses and constraints. Use name strings as handles. Automatic skinning needs a suitable unbound mesh. Author matching groups with `region` for manual control, or `transferWeights` to a nearby surface before `bind(obj,rig,weights:"existing")`. Use `attach` for rigid accessories. Keep the rig at rest during binding.

Choose active Action edits with `keys` or schedule clips on NLA tracks. A duration of 24 spans samples 1 to 25. Loop tracks close automatically when the final sample is omitted. Finish all tracks before playback. Use `bakeTrack` for normalized time functions. Inspect `--fields clips,bones --frame 7` on the rig. Compare contact, passing and loop boundary frames from the same camera.

Use `instances` with scatter roots or `alongPath` and `radialArray` to repeat local source geometry. Hide the source separately. Inspect the batch with `--fields instanceCount,dependencies`. The count excludes nested placements. Use `duplicate` for selectable copies. Direct mesh edits need single-user data.

`toon` is a fixed-direction, banded emission shader. `outline` adds an inverted mesh shell in local units. `gradient`, `colorRamp` and `fresnel` return native nodes. Check pixels under the target render engine.
