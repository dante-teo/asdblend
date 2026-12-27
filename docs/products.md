# Building and revising a set

The [vanity example](../examples/vanity.asdb) uses [a local module](../examples/vanity.py) and a [vector seal](../examples/seal.svg). It builds a fictional studio with a 271-frame camera move. No client file is needed.

![A drawer closes, the camera passes a vase and a studio mark appears in a mirror](vanity.png)

```sh
asdblend run examples/vanity.asdb --threads 1 --output vanity.blend
asdblend preview vanity.blend --frames 1,37,92,140,271 --size 144x256 --columns 5 --scene-settings --samples 12 -o sheet.png
```

## Reuse a product

```text
painted=material(#d68973,coat:.4)
body=cylinder(.1,.26)
assign(body,painted)
decal(body,text("M",.08),wrap:True)
unitRoot=assembly("Bottle",[body],pivot:(0,0,-.13))
neck=anchor(unitRoot,"Neck",(0,0,.26))
lid=place(cylinder(.08,.08),unitRoot,anchor:"Neck")
parent(lid,unitRoot)
py { finishes={painted:material(rgb("#3a6a68"))} }
second=variant(unitRoot,materials:finishes)
stand=box(.6,.4,.05)
arrange([unitRoot,second],stand,columns:2,gap:.04,above:True)
```

Assembly creates an Empty at a world pivot and preserves the parts' world transforms. Group independent roots, excluding their children from the input list. Attach new parts with `parent`. Anchors use **local** XYZ. Query one with `anchor(second,"Neck")`. Names are scoped to direct children.

A variant copies the object hierarchy into one collection and detaches the root from its previous parent. Internal parents and direct object pointers on modifiers and constraints follow their copies. This supports a label whose Shrinkwrap target moves with the duplicated bottle. Drivers, node inputs, nested constraint targets and other external references require inspection. Avoid sheared roots. Provide a Python dictionary mapping original Material IDs or exact material names to replacements. The new slots are object-linked. Use `linked:False` to edit the new geometry or text independently. Actions remain shared. A keyed transform can override placement on evaluation.

## Place parts

Use the support's rotated axes. Front is −Y, right is +X and top is +Z. Place aligns the center of the opposing bounds face without rotating the object. By default a ray through the support center finds its first surface in that direction. Set `at` to a world point or object to move the ray laterally, `surface:False` to use the outer bounds plane, or `anchor` to align to an explicit attachment. For an Empty, use a named anchor or bounds. A single ray cannot guarantee support across an uneven footprint.

Arrange uses actual evaluated vertex extents including descendants. It centers a row-major grid in the container's bounding box. Without a column count it tries all counts, minimizing the larger fractional span. Set padding in XY, gap between rows and columns, and `above:True` to stand on top. Otherwise parts start at the box floor and must fit the height. For a hollow or round tray supply its usable inner volume as a separate guide box. Grid fit only checks rectangular bounds. Neither placement helper automatically parents the result.

## Finish a surface

```text
panel=box(2,.03,2)
glass=material(#ebfaf6,transmission:.84,ior:1.46)
assign(panel,glass)
bump=microSurface(glass,.6mm,.02mm)
animateInput(glass,"Roughness",[(1,.45),(20,.12)],ease:"SINE:IN_OUT")
coat=layer(glass,mask:.2,base:#fbd98f,metallic:.8,rough:.3,anisotropy:.4)
animateInput(coat,"Fac",[(1,0),(21,.45)])
```

Use `material` for metals and dielectrics. Transmission, anisotropy and separate alpha control the Principled shader. `microSurface` connects an object-coordinate noise texture and a Bump node. Grain is in the object's local units. Object scaling changes the apparent grain. For texture transforms use `mapping(texture,"Generated",scale:(2,2,1))` or `mapping(texture,uv:"Label")` before connecting any other Vector input.

Layer wraps the current surface with a Mix Shader. Its second shader can be a native node from that tree or a fresh Principled created from keywords. A mask accepts a factor or an existing output socket. Use `animateInput` on an unlinked socket by identifier or unique name. On a Material this looks for one Principled shader. After layering, pass the intended node explicitly. Assign the material to an object before evaluating animation. Editing a shared material affects every user.

## Place artwork

Use `text` for native multiline labels. Set tracking to additional character spacing (0 is normal), spacing to line spacing (1 is normal), and supply a font path for glyphs missing from Blender's default font. Use `imagePlane` for a proportional UV image with alpha, or `svg` for trusted paths supported by Blender's SVG importer. Passing a path to `imagePlane` loads a separate image with Blender’s default color interpretation for that file. Pass an Image directly to share its color settings. Outline custom SVG type first. The imported paths remain editable under a centered parent.

Mount any free XY artwork with `decal(body,art)`. It faces out along the chosen axis and becomes a child of the target. For a curved surface choose `wrap:True` with a single text, curve or mesh. The native Simple subdivision and Shrinkwrap modifiers project toward the surface along the face normal. Increase `subdivisions` for broad graphics. Keep the label within the visible silhouette. Projection misses leave vertices on the original plane and projecting a full circumference requires a different UV layout.
