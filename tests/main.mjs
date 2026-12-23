import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync, mkdtempSync, rmSync } from "node:fs";
import { resolve } from "node:path";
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
