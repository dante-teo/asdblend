import test from "node:test";
import assert from "node:assert/strict";
import { once } from "node:events";
import { spawn, execFileSync } from "node:child_process";
import {
  existsSync,
  readFileSync,
  writeFileSync,
  mkdtempSync,
  rmSync,
} from "node:fs";
import { dirname, resolve } from "node:path";
import { tmpdir } from "node:os";
import { lex, parse, compile } from "../dist/compiler.js";
const dir = mkdtempSync(tmpdir() + "/asdtest-");
const cli = resolve("dist/cli.js");
const run = (bin, ...args) =>
  execFileSync(bin, args, { cwd: dir, encoding: "utf8", stdio: "pipe" });
const put = (name, data) => writeFileSync(dir + "/" + name, data);
test.after(() => rmSync(dir, { recursive: true }));
test("lexer, tree, deterministic generation, diagnostics", () => {
  const s = "fn f(o) { return foo(o@cheek.L,n:.8mm) }";
  assert.equal(parse(lex(s))[0].body[0].head[0].v, "return");
  assert.deepEqual(compile(s), compile(s));
  assert.match(compile(s).code, /return foo\(select\(o, "cheek.L"\), n = unit/);
  for (const bad of [
    "x=2km",
    "x=#ffa",
    "return x",
    "x { y }",
    "if x {",
    "py { x = }",
    "fn ( {",
    "x=)",
  ])
    assert.throws(() => compile(bad), /1:/);
  assert.ok(JSON.parse(run(cli, "api", "--json")).length >= 16);
  run(cli, "--help");
  run(cli, "--version");
  run(cli, "doctor");
});
test("large Unicode Python input preserves bytes, standalone independence and line diagnostics", () => {
  const literal = "山{a}".repeat(70_000);
  const source = 'py { label = "' + literal + '" }';
  assert.equal(compile(source).code.trim(), 'label = "' + literal + '"');
  assert.match(compile(source + "\nx=2mm").code, /def unit/);
  assert.throws(() => compile(source + "\npy { bad = }"), /2:/);
});
test("shared lexical scope", () => {
  const s = `py {
    import math, contextlib
    from functools import cache
    # }
    class C:
        d = {"}": {"{": 3}}
    text = """{
  }"""
    @cache
    def f(x):
        def g():
            return f"{x}}}"
        with contextlib.suppress(ValueError):
            raise ValueError()
        return g()
}
fn work(a) {
    py { z = [i for i in range(a)] }
    for i in z {
        if i == 1 {
            py { z[0] = C.d["}"]["{"] }
        }
    }
    return z[0]
}
x=work(a:2)
y=math.sqrt(9)
v=f(x)
py {
    assert work(2)==x==y==3 and v=="3}" and text=="{\\n  }"
}`;
  run("python3", "-c", compile(s, false).code);
});
test("no runtime, direct Blender, local imports, saved project roundtrip", () => {
  const blender = (...a) =>
    run(
      "blender",
      "-b",
      "--factory-startup",
      "-t",
      "1",
      "--python-exit-code",
      "1",
      ...a,
    );
  run(
    cli,
    "compile",
    resolve("examples/native.asdb"),
    "--no-lib",
    "-o",
    "native.py",
  );
  assert.doesNotMatch(readFileSync(dir + "/native.py", "utf8"), /def sphere/);
  put("native.png", "protected");
  assert.throws(
    () => blender("-P", "native.py"),
    (e) => (e.stdout + e.stderr).includes("FileExistsError"),
  );
  assert.equal(readFileSync(dir + "/native.png", "utf8"), "protected");
  rmSync(dir + "/native.png");
  blender("-P", "native.py");
  const original = readFileSync(dir + "/native.blend");
  put("helper.py", "def same(o): return o");
  put(
    "edit.asdb",
    `py {
    import bpy
    from helper import same
    s=bpy.context.scene
    assert s.camera and any(o.type=="LIGHT" for o in s.objects)
    assert bpy.data.materials["Copper"].users
    for scale in (1,.01):
        s.unit_settings.system="METRIC"
        s.unit_settings.scale_length=scale
        assert abs(unit(1,"mm")*scale-.001)<1e-8
    s.unit_settings.system="NONE"
}
o=lookup("Sphere")
a=same(o)
d=[1mm,2cm,3m,35um,45deg,1rad]
region(o,"a.L",[0])
py {
    assert a is o and isinstance(a,bpy.types.Object)
    assert all(abs(x-y)<1e-7 for x,y in zip(d,[.001,.02,3,.000035,.78539816,1]))
    region(o,"mask",{0:.5})
    try: select(o,"unknown")
    except KeyError: pass
    else: raise AssertionError()
}
k=displace(o@group("mask"),2cm,key:"Lift")
c=curve([(0,0,0),(1,1,1)])
m=material(base:tex("native.png",srgb),normal:tex("native.png",linear),disp:tex("native.png",linear),scale:.2mm)
assign(c,m)
subdiv(o,1)
py {
    assert len(set(bpy.data.images.load("native.png").pixels[:]))>10
}`,
  );
  run(cli, "check", "edit.asdb");
  const args = [
    "run",
    "edit.asdb",
    "--threads",
    "1",
    "--input",
    "native.blend",
    "--output",
  ];
  assert.throws(() => run(cli, ...args, "native.blend"));
  run(cli, ...args, "new.blend", "--keep", "edit.py");
  assert.deepEqual(original, readFileSync(dir + "/native.blend"));
  put(
    "verify.py",
    `import bpy
o=bpy.data.objects['Sphere']
a,b=o.data.shape_keys.key_blocks
assert abs((b.data[0].co-a.data[0].co).length-.01)<1e-6
assert all(x.co==y.co for x,y in list(zip(a.data,b.data))[1:])
assert o.data.uv_layers and o.modifiers[0].levels==1
c=bpy.data.objects['Path'].data
assert len(c.splines[0].points)==2 and c.bevel_depth>0
nodes=c.materials[0].node_tree
assert len(nodes.links)==6
assert {n.image.colorspace_settings.name for n in nodes.nodes if n.type=='TEX_IMAGE'}=={'sRGB','Non-Color'}`,
  );
  blender("new.blend", "-P", "verify.py");
  put("fail.asdb", "x=1\nmissing(x)");
  assert.throws(
    () => run(cli, "run", "fail.asdb", "--threads", "1"),
    (e) => e.stderr.includes("fail.asdb:2"),
  );
});
test("stream forwards flushed output on both channels before Blender exits", async () => {
  put(
    "progress.asdb",
    `py {
    import sys, time, pathlib
    print("BEGIN-✓", flush=True)
    print("WARNING-✓", file=sys.stderr, flush=True)
    for _ in range(500):
        if pathlib.Path("received").exists():
            break
        time.sleep(.01)
    else:
        raise AssertionError("logs never arrived")
    print("END-✓", flush=True)
}`,
  );
  const child = spawn(
    cli,
    [
      "run",
      "progress.asdb",
      "--threads",
      "1",
      "--stream",
      "--output",
      "progress.blend",
    ],
    { cwd: dir },
  );
  let out = "",
    err = "",
    acknowledged = false;
  function acknowledge() {
    if (!acknowledged && out.includes("BEGIN-✓") && err.includes("WARNING-✓")) {
      acknowledged = true;
      put("received", "");
    }
  }
  child.stdout.setEncoding("utf8").on("data", (chunk) => {
    out += chunk;
    acknowledge();
  });
  child.stderr.setEncoding("utf8").on("data", (chunk) => {
    err += chunk;
    acknowledge();
  });
  const [status] = await once(child, "close");
  assert.equal(status, 0, out + err);
  assert.deepEqual(out.match(/(BEGIN|WARNING|END)-✓/g), ["BEGIN-✓", "END-✓"]);
  assert.deepEqual(err.match(/(BEGIN|WARNING|END)-✓/g), ["WARNING-✓"]);
  assert.throws(
    () => run(cli, "check", "progress.asdb", "--stream"),
    /requires run/,
  );
});

test("stream waits for Blender cancellation before cleaning up", async () => {
  put(
    "cancel.asdb",
    `py {
    import os, pathlib, signal, time
    def stop(signum, frame):
        time.sleep(.1)
        assert pathlib.Path(__file__).exists()
        pathlib.Path("stopped").write_text(__file__)
        os._exit(0)
    signal.signal(signal.SIGTERM, stop)
    print("READY", flush=True)
    time.sleep(4)
}`,
  );
  const child = spawn(
    cli,
    [
      "run",
      "cancel.asdb",
      "--threads",
      "1",
      "--stream",
      "--output",
      "cancel.blend",
    ],
    { cwd: dir },
  );
  let out = "",
    err = "";
  child.stderr.on("data", (chunk) => (err += chunk));
  child.stdout.on("data", (chunk) => {
    const ready = out.includes("READY");
    out += chunk;
    if (!ready && out.includes("READY")) child.kill("SIGTERM");
  });
  const [status] = await once(child, "close");
  assert.equal(status, 143, out + err);
  const script = readFileSync(dir + "/stopped", "utf8");
  assert.ok(!existsSync(dirname(script)));
  assert.ok(!existsSync(dir + "/cancel.blend"));
});

test("stream drains a closed stdout or stderr while Blender finishes", async () => {
  for (const channel of ["stdout", "stderr"]) {
    const other = channel === "stdout" ? "stderr" : "stdout";
    put(
      "pipe.asdb",
      `py {
    import pathlib, sys, time
    print("PIPE_READY", file=sys.${channel}, flush=True)
    for _ in range(500):
        if pathlib.Path("${channel}.closed").exists():
            break
        time.sleep(.01)
    else:
        raise AssertionError("reader still open")
    print("x" * 1048576, file=sys.${channel}, flush=True)
    print("FINISHED", file=sys.${other}, flush=True)
    pathlib.Path("${channel}.done").write_text(__file__)
}`,
    );
    const child = spawn(
      cli,
      ["run", "pipe.asdb", "--threads", "1", "--stream"],
      { cwd: dir },
    );
    let output = "",
      received = "";
    child[other].on("data", (chunk) => (output += chunk));
    child[channel].on("data", (chunk) => {
      received += chunk;
      if (received.includes("PIPE_READY")) {
        child[channel].destroy();
        put(channel + ".closed", "");
      }
    });
    const [status] = await once(child, "close");
    assert.equal(status, 0, output);
    assert.match(output, /FINISHED/);
    const script = readFileSync(dir + "/" + channel + ".done", "utf8");
    assert.ok(!existsSync(dirname(script)));
  }
});

test("camera shared action diagnostics and safe authoring order", () => {
  const camera = 'cam=lookup("Camera")';
  const move = 'keys(cam,"location.x",[(1,0),(24,1)])';
  const lens = 'keys(cam.data,"lens",[(1,35),(24,50)])';
  const focus = 'keys(cam.data,"dof.focus_distance",[(1,3),(24,4)])';
  for (const name of ["keys", "clearKeys"])
    assert.match(run(cli, "api", name), /single-user.*active slot/);
  for (const edit of [focus, 'clearKeys(cam.data,"lens",1,24)']) {
    put("camera.asdb", [camera, move, lens, edit].join("\n"));
    for (const flags of [[], ["--stream"]]) {
      assert.throws(
        () => run(cli, "run", "camera.asdb", "--threads", "1", ...flags),
        (e) => {
          assert.equal(e.status, 1);
          assert.match(
            e.stdout + e.stderr,
            /CameraAction.*shared action with 2 real users.*owner=CAMERA, slot=CACamera/,
          );
          assert.equal(e.stderr.match(/camera\.asdb:4\b/g)?.length, 1);
          return true;
        },
      );
    }
  }
  put(
    "ordered.asdb",
    [
      camera,
      lens,
      `py {
    cam.data.animation_data.action.use_fake_user = True
}`,
      focus,
      move,
      `py {
    import bpy
    bpy.context.scene.frame_set(24)
    assert cam.location.x == 1 and cam.data.lens == 50 and cam.data.dof.focus_distance == 4

    def refused(reason):
        try:
            clearKeys(cam, "location.x")
        except ValueError as exc:
            assert reason in str(exc), str(exc)
        else:
            raise AssertionError(reason)

    action = bpy.data.actions.new("Empty")
    cam.animation_data.action = action
    refused("expected one layer, found 0")
    layer = action.layers.new("Layer")
    refused("expected one strip, found 0")
    layer.strips.new(type="KEYFRAME")
    refused("no active action slot")
}`,
    ].join("\n"),
  );
  run(cli, "run", "ordered.asdb", "--threads", "1", "--stream");
});
test("load, reacquire, edit and save a new project", () => {
  put(
    "again.asdb",
    `load("native.blend")
o=lookup("Sphere")
region(o,"north",[0])
displace(o@north,1mm,falloff:1cm,key:"North")
py {
    assert o.data.shape_keys.key_blocks["North"].value == 1
}
save("another.blend")`,
  );
  run(cli, "run", "again.asdb", "--threads", "1");
  assert.ok(readFileSync(dir + "/another.blend").length > 1000);
  run(
    cli,
    "run",
    resolve("examples/edit.asdb"),
    "--threads",
    "1",
    "--output",
    "edited.blend",
  );
});
test("selector targets exclude keywords and retain calls and indexing", () => {
  const source = `py {
    def select(o, name):
        assert o is sentinel and name == "tip"
        return True
    sentinel = object()
    def get():
        return [sentinel]
}
fn f(o) { return (o)@tip }
x = not (sentinel)@tip
y = True and (get()[0])@tip
z = get()[0]@tip
py { assert f(sentinel) and not x and y and z }`;
  run("python3", "-c", compile(source, false).code);
});
test("reject py expressions at the block location", () => {
  for (const s of [
    "x = py { sphere() }",
    "foo(py { pass })",
    "x {\n  a: py { pass }\n}",
  ]) {
    assert.throws(() => compile(s), /\d+:\d+: py blocks must be standalone/);
  }
  assert.throws(() => compile("x = 1\ny = py { pass }"), /2:5: py blocks/);
});
test("protect base mesh and render destinations", () => {
  put("protected.png", "original");
  put(
    "guard.asdb",
    `py {
    import bpy, os
    bpy.context.scene.cycles.use_denoising=False
    os.symlink("protected.png","linked.png")
    os.symlink("absent.png","broken.png")
    for name in ("protected.png","linked.png","broken.png"):
        try: render(name,size=16,samples=1)
        except FileExistsError: pass
        else: raise AssertionError(name)
    assert not os.path.exists("absent.png")
    assert open("protected.png","rb").read()==b"original"
}
render(out:"linked.png",size:16,samples:1,overwrite:True)
o=sphere()
region(o,"tip",[0])
py {
    assert not os.path.islink("linked.png")
    assert open("linked.png","rb").read(4)==b"\\x89PNG"
    assert open("protected.png","rb").read()==b"original"
    before=[tuple(v.co) for v in o.data.vertices]
    for key in ("","   ",False,0):
        try: displace(select(o,"tip"),.1,key=key)
        except ValueError: pass
        else: raise AssertionError(key)
    assert o.data.shape_keys is None
    assert before==[tuple(v.co) for v in o.data.vertices]
}
displace(o@tip,1mm)
py { assert tuple(o.data.vertices[0].co)!=before[0] }`,
  );
  run(cli, "run", "guard.asdb", "--threads", "1");
});

test("discover, animate and inspect a saved drawer without changing the file", () => {
  const file = "drawer.blend";
  run(
    cli,
    "run",
    resolve("examples/drawer.asdb"),
    "--threads",
    "1",
    "--output",
    file,
  );
  const before = readFileSync(dir + "/" + file);
  const inspect = (...args) =>
    JSON.parse(run(cli, "inspect", file, "--json", ...args));
  const result = inspect(
    "--frame",
    "21",
    "--object",
    "Cylinder",
    "--find",
    "*CuB*",
  );
  assert.equal(result.matches[0].name, "Cube");
  assert.equal(result.object.parent, "Cube");
  assert.ok(Math.abs(result.object.bounds.center[1]) < 1e-5);
  assert.equal(inspect("--camera", "--frame", "1").object.lens, 45);
  assert.deepEqual(readFileSync(dir + "/" + file), before);
  assert.deepEqual(
    JSON.parse(
      run(cli, "api", "--search", "key", "--category", "animation", "--json"),
    )
      .map((entry) => entry.name)
      .sort(),
    ["animate", "clearKeys", "keys", "retime"],
  );
  assert.match(run(cli, "doctor", "--devices", "--json"), /CPU/);
});

test("spatial queries, original geometry, camera and scoped action edits", () => {
  put(
    "spatial.asdb",
    `o=lookup("Cube")
root=box(1,1,1)
move(root,(5,0,0))
parent(o,root)
py {
    import bpy
    from mathutils import Vector
    s=bpy.context.scene
    assert o in children(root,True)
    assert o.matrix_world.translation.length<1e-5
    for v in o.data.vertices: v.co.x+=2
    o.data.update()
    assert centerOf(o).x == 2 and bbox(root,recursive=True).min.x==1
    assert raycast((2,0,5),(0,0,-1))[4]==o
}
move(o,(1,0,0))
rotate(o,90deg,pivot:(0,0,0))
py {
    assert (centerOf(o)-Vector((0,3,0))).length<1e-4
    assert abs(centerOf(o,space="local").x-2)<1e-4
}
panel=plane(2,3)
solidify(panel,5mm)
py {
    assert bbox(panel).min.z < -.0049 and bbox(panel,evaluated=False).min.z==0
}
c=camera((0,-8,2))
lookAt(c,centerOf(o))
fitCamera(c,[o],margin:.15)
py {
    b=screenBounds(c,o)
    assert b.min.x>=.149 and b.max.y<=.851
    assert abs(project(c,centerOf(o)).x-.5)<.0001
    assert b.max.x>.75 or b.max.y>.75
    panel["opening"]=0.
    keys(panel,'["opening"]',[(1,0.),(21,1.)],interpolation="LINEAR")
    keys(panel,"rotation_quaternion.w",[(1,1.),(21,.5)],interpolation="LINEAR")
}
keys(root,"location.x",[(1,2),(21,4)],interpolation:"LINEAR")
keys(root,"location.y",[(1,1),(11,6),(21,3)],interpolation:"LINEAR")
removed=clearKeys(root,"location.y",10,12)
py {
    s.frame_set(11)
    assert abs(panel["opening"]-.5)<.0001 and abs(panel.rotation_quaternion.w-.75)<.0001
    assert removed==1 and tuple(root.location)==(3,2,0)
    assert find("*box*",type="MESH")==[root]
    root.hide_viewport=True
    bpy.context.view_layer.update()
    assert root not in find(visible=True)
    other=root.copy()
    s.collection.objects.link(other)
    try: clearKeys(root,"location.x")
    except ValueError: pass
    else: raise AssertionError("shared action")
}`,
  );
  run(cli, "run", "spatial.asdb", "--threads", "1");
});

test("shared mesh, material links, geometry, environment and selected frames", () => {
  put(
    "materials.asdb",
    `o=lookup("Cube")
py {
    import bpy,os
    s=bpy.context.scene
    other=o.copy()
    s.collection.objects.link(other)
    old=other.active_material
}
m=uniqueMaterial(o)
shader=findNode(m,"ShaderNodeBsdfPrincipled")
setInput(shader,"Metallic",.8)
noise=node(m,"ShaderNodeTexNoise")
link(noise,"Fac",shader,"Roughness")
py {
    assert o.data==other.data and other.active_material==old and o.active_material==m!=old
    assert shader.inputs["Roughness"].is_linked
    for fn in (lambda: setInput(shader,"Roughness",.2),lambda: link(noise,"Fac",shader,"Roughness")):
        try: fn()
        except ValueError: pass
        else: raise AssertionError("occupied socket")
    assert not findNode(old,"ShaderNodeBsdfPrincipled").inputs["Roughness"].is_linked
}
replaceMaterial(o,material(metallic:.9,coat:.1))
path=curve([(0,0,0),(1,0,0),(1,1,0),(0,1,0)],radius:0,fill:True,extrude:1cm)
b=box(1,2,3)
bevel(b,2mm)
cut=smooth(cylinder(.1,4))
boolean(b,cut)
light((1,-2,3),type:"AREA",size:2,target:b,color:#ffffff)
device("CPU")
py {
    assert len(b.modifiers)==2 and cut.data.polygons[0].use_smooth
    assert abs(bbox(path).max.z-.01)<.0001
    assert other.active_material==old and o.active_material!=m
    s.frame_set(9)
}
render(out:"review",frames:[1,5],samples:1,size:(24,16),denoise:False,fps:60)
world=environment("review/0001.png",rotation:20deg)
py {
    assert world==s.world and s.frame_current==9 and s.render.fps==60
    assert not missingAssets()
    for f in (1,5):
        assert tuple(bpy.data.images.load(f"review/{f:04d}.png").size)==(24,16)
    try: render("review",frames=[2,5])
    except FileExistsError: pass
    else: raise AssertionError("collision")
    assert not os.path.exists("review/0002.png")
}`,
  );
  run(cli, "run", "materials.asdb", "--threads", "1");
});

test("filled curves, fractional animation edits and frame preflight", () => {
  put(
    "boundaries.asdb",
    `o=lookup("Cube")
points=[(0,0,1),(1,0,2),(1,1,3),(0,1,4)]
flat=curve(points,radius:0,fill:True,extrude:1cm)
spatial=curve(points,radius:0,closed:True)
py {
    import bpy, os
    errors=[]
    b=bbox(flat)
    if abs(b.min.z+.01)>1e-6 or abs(b.max.z-.01)>1e-6:
        errors.append("filled Z")
    assert [p.co.z for p in spatial.data.splines[0].points]==[1,2,3,4]
}
keys(o,"location.x",[(1.1,1),(2,2),(2.02,3)],interpolation:"CONSTANT")
keys(o,"location.x",[(2.00001,4)],interpolation:"LINEAR")
py {
    ad=o.animation_data
    fc=ad.action.layers[0].strips[0].channelbag(ad.action_slot).fcurves[0]
    assert len(fc.keyframe_points)==3
    a,b,c=fc.keyframe_points
    assert b.co.y==4 and a.interpolation==c.interpolation=="CONSTANT"
    if b.interpolation!="LINEAR": errors.append("overwritten interpolation")
    if clearKeys(o,"location.x",1.1,1.1)!=1: errors.append("fractional removal")
    keys(o,"location.y",[(2,0),(2.015,1)],"CONSTANT")
    keys(o,"location.y",[(2.009,9)],"LINEAR")
    y=ad.action.layers[0].strips[0].channelbag(ad.action_slot).fcurves.find("location",index=1)
    assert [(p.co.y,p.interpolation) for p in y.keyframe_points]==[(9,"LINEAR"),(1,"CONSTANT")]
    keys(o,"location.z",[(1,0),(2,1),(2.015,2),(3,3)],"CONSTANT")
    keys(o,"location.z",[(2.009,9)],"LINEAR")
    z=ad.action.layers[0].strips[0].channelbag(ad.action_slot).fcurves.find("location",index=2)
    assert [(p.co.y,p.interpolation) for p in z.keyframe_points if p.interpolation!="CONSTANT"]==[(9,"LINEAR")]
    s=bpy.context.scene
    frame=s.frame_current
    limits=s.bl_rna.functions["frame_set"].parameters["frame"]
    for invalid in [limits.hard_max+1,limits.hard_min-1]:
        folder="invalid"+str(invalid)
        try: render(folder,frames=[1,invalid],samples=1,size=16,denoise=False)
        except ValueError as e: assert str(invalid) in str(e)
        else: errors.append("accepted invalid frame")
        if os.path.exists(folder): errors.append("frame preflight "+str(invalid))
        assert s.frame_current==frame
    assert not errors, errors
}`,
  );
  run(cli, "run", "boundaries.asdb", "--threads", "1");
});
