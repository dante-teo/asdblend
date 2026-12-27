# Two runnable starting points

Each example starts from factory defaults. Save one as `edit.asdb` and run in a directory with unused output names.

```sh
asdblend check edit.asdb
asdblend run edit.asdb --threads 1 --output candidate.blend
asdblend preview candidate.blend --size 96 -o proof.png
```

## Build a rounded metal block

```text
block=lookup("Cube")
bevel(block,12cm)
replaceMaterial(block,material(#e89857,metallic:.7,rough:.25))
light((-3,-4,5),600,type:"AREA",size:4,target:(0,0,0))
```

Inspect the bevel in the saved project and check the highlight along the edges in the proof.

## Lift the top with a reversible shape key

```text
o=lookup("Cube")
py {
    def above_center(v):
        return v.co.z > 0
}
region(o,"top",above_center)
lift=displace(o@top,2cm,key:"Lift")
py {
    assert lift.value == 1
    assert len(o.vertex_groups) >= 1
}
```

Run `asdblend inspect candidate.blend --object Cube --fields bounds,keys --json`. Toggle Lift between 0 and 1 in Blender. The selected vertices move along local normals.

For an existing project, inspect its mesh, groups and shape keys first. Use a fresh key name. If a suitable group exists, skip region creation and select it directly, for example `o@group("cheek.L")`. Add `--input base.blend` to the run command.
