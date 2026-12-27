# Assemblies, artwork and finishes (0.7.0+)

In a source checkout, build `examples/vanity.asdb` for a complete fictional studio. Edit its local Python module to change the design. Use the following operations for general-purpose sets.

```text
case=cylinder(.1,.2)
decal(case,text("N",.04),wrap:True)
kit=assembly("Canister",[case])
mark=anchor(kit,"top",(0,0,.1))
other=variant(kit)
arrange([kit,other],box(.7,.5,.08),gap:.04,above:True)
```

Group independent roots. Supply a world pivot, then local coordinates for named anchors. Use place with a face, world ray position or anchor. Parent parts separately. Arrange fits rotated bounds in an inner guide box. Check actual contact on sloped or hollow surfaces. Variants share data and actions. For individual finishes pass a material ID mapping from a py block. Use linked:False for independent type or mesh edits. Inspect drivers and external references.

```text
m=material(#dcc9a4,metallic:.92,anisotropy:.4)
assign(box(1,1,.1),m)
b=microSurface(m,1mm,.02mm)
mixNode=layer(m,mask:.1,transmission:.6)
animateInput(mixNode,"Fac",[(1,0),(14,.6)])
```

Use mapping for free texture Vector inputs. Animate a specific node when there are multiple Principled shaders. Pass a path to imagePlane for independent color settings or an Image to share them. Use svg for trusted paths. A flat decal accepts grouped art. Wrap a single mesh, curve or editable text only. Confirm projection coverage on the evaluated mesh.
