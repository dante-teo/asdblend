import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import {
  mkdtempSync,
  realpathSync,
  readFileSync,
  writeFileSync,
  rmSync,
  symlinkSync,
  existsSync,
} from "node:fs";
import { join, resolve } from "node:path";
import { tmpdir } from "node:os";
import { compile } from "../dist/compiler.js";

const cli = resolve("dist/cli.js");
const cwd = realpathSync(mkdtempSync(join(tmpdir(), "asdb-live-")));
const options = { cwd, encoding: "utf8", stdio: "pipe", timeout: 30000 };
const call = (...args) => execFileSync(cli, args, options);
const json = (...args) => JSON.parse(call(...args, "--json"));
const put = (file, s) => writeFileSync(join(cwd, file), s);
const get = (file) => readFileSync(join(cwd, file));
const exec = (source, ...args) =>
  JSON.parse(
    execFileSync(cli, ["exec", "-", "--json", ...args], {
      ...options,
      input: source,
    }),
  );
const inspect = (...args) => json("inspect", ...args);
const fails = (fn, re) =>
  assert.throws(fn, (e) => e.status !== 0 && re.test(e.stderr));
function live(fn, ...args) {
  const started = json("session", "start", ...args);
  try {
    fn(started);
  } finally {
    call("session", "stop");
  }
}
test.after(() => rmSync(cwd, { recursive: true, force: true }));

test("component validation, pure Python and runtime API discovery", () => {
  for (const [source, re] of [
    ["component a(b) { x=1 }", /unknown component/],
    ["component a(b) { x=1 }\ncomponent b(a) { y=1 }", /cycle/],
    ["component a { x=1 }\ncomponent a { x=2 }", /duplicate/],
    ["component a(x y) { x=1 }", /expected component/],
    ["component a { }", /empty/],
    ["if True { component a { x=1 } }", /top-level/],
    ["component a { x=1 }\nx=1", /before component/],
  ])
    assert.throws(() => compile(source), re);
  assert.throws(
    () => compile("component a { x=1 }", false),
    /require the runtime/,
  );
  assert.doesNotMatch(compile("py { x=3 }").code, /import bpy|def _rebuild/);
  assert.match(compile("component { color:1 }").code, /component.color = 1/);
  const api = json("api");
  for (const name of [
    "loft",
    "grid",
    "ellipsoid",
    "near",
    "deform",
    "inflate",
    "surfaceSampler",
    "paint",
    "procedural",
    "scatter",
    "strands",
    "groom",
    "landmarks",
    "alignCamera",
  ]) {
    const entry = api.find((e) => e.name === name);
    assert.ok(entry?.details && entry.example, name);
    compile(entry.example);
  }
});

test("real geometry, masks, painting, surface queries and guide roots", () => {
  put(
    "creative.asdb",
    `fn sample(u,v) { return (u,v,u*v) }
o=grid(6,5,sample)
tube=grid(5,3,sample,wrap:True)
h=loft([(0,1,1),(1,1,1),(0,0,2,.5,.5)],resolution:8)
e=ellipsoid((1,2,3),(3,0,0))
mask=near(o,(0,0,0),.4,falloff:"linear")
k=deform(mask,(0,0,.1),key:"Up")
t=inflate(mask,.1,key:"Lift")
c=paint(mask,"Blush",#ff0000)
m=procedural(#ffeecc,#aaaaaa,bump:.001,attribute:"Blush")
assign(o,m)
hit=surfaceSampler(h)
roots=scatter(mask,100,seed:7)
hair=groom(roots,[[(0,0,0),(0,0,.2),(0,.1,.4)]],variation:.2)
lines=strands([[(0,0,0,2),(0,0,.2,.4)]],taper:.5,material:m)
py {
    import bpy,math
    assert len(o.data.polygons)==20 and len(tube.data.polygons)==10
    assert o.data.vertices[-1].co[:]==(1,1,1)
    assert len(h.data.polygons)==18 and h.data.polygons[-1].normal.z>.99
    assert h.data.polygons[-2].normal.z<-.99
    assert all(abs(a-b)<.001 for a,b in zip(e.dimensions,(2,4,6)))
    assert tuple(e.scale)==(1,1,1) and not near(e,(0,0,0),.1,space="world")[1]
    assert near(e,(3,0,3),.1,space="world")[1]
    assert k.data[0].co.z>.09 and t.data[0].co.z>.09
    assert abs(k.data[1].co.z-.05)<1e-5 and k.data[-1].co==o.data.vertices[-1].co
    assert tuple(c.data[0].color)==(1,0,0,1) and abs(c.data[1].color[0]-.5)<1e-5
    assert len(m.node_tree.links)==6
    assert findNode(m,"ShaderNodeVertexColor").layer_name=="Blush"
    assert findNode(m,"ShaderNodeBsdfPrincipled").inputs["Normal"].is_linked
    assert abs(hit((0,0,3))[0].z-2)<.001 and hit((4,0,3)) is None
    move(h,(4,0,0))
    assert hit((0,0,3)) and not surfaceSampler(h)((0,0,3))
    assert roots==scatter(mask,100,seed=7) and roots!=scatter(mask,100,seed=8)
    assert all(p.x<.61 and p.y<.76 and abs(n.length-1)<1e-5 for p,n in roots)
    assert len(hair.data.splines)==100
    for root,spline in zip(roots,hair.data.splines):
        assert (root.position-spline.points[0].co.xyz).length<1e-6
        assert abs(spline.points[-1].radius-.1)<1e-6
    assert lines.active_material==m and abs(lines.data.splines[0].points[1].radius-.2)<1e-6
    assert len(groom(scatter(e,4)).data.splines)==4
    for bad in [lambda: loft([(1,1,1),(0,1,1)]),lambda: grid(1,3,sample),
                lambda: near(o,(0,0,0),0),lambda: scatter((o,{}),4),
                lambda: deform(mask,(1,0,0),key="Up"),lambda: strands([[(1,0,0)]]),
                lambda: groom(roots,[]),lambda: paint(mask,'position',(1,0,0,1))]:
        try: bad()
        except ValueError: pass
        else: raise AssertionError(bad)
}`,
  );
  call("run", "creative.asdb", "--threads", "1", "--output", "creative.blend");
  const { object } = inspect(
    "creative.blend",
    "--object",
    "Grid",
    "--fields",
    "keys,materials",
  );
  assert.deepEqual(
    object.keys.map((k) => k.name),
    ["Basis", "Up", "Lift"],
  );
  assert.equal(object.materials[0].name, "Procedural");
});

test("calibrate perspective and orthographic lenses and shifts, including rejected fits", () => {
  put(
    "calibrate.asdb",
    `cam=camera((0,-7,0))
points=[(-1,0,0),(1,.5,0),(0,0,1)]
py {
    import bpy
    r=bpy.context.scene.render
    r.pixel_aspect_x=1.1
    for kind in ("PERSP","ORTHO"):
        d=cam.data
        d.type=kind
        d.lens=46
        d.ortho_scale=7
        d.shift_x,d.shift_y=.12,-.08
        bpy.context.view_layer.update()
        pose=cam.matrix_world.copy()
        xy=landmarks(cam,points,(800,450))
        d.lens=77
        d.ortho_scale=3
        d.shift_x,d.shift_y=-.25,.33
        rms=alignCamera(cam,points,xy,(800,450))
        assert rms<.001 and cam.matrix_world==pose,(kind,rms)
        assert abs(d.shift_x-.12)<.0001 and abs(d.shift_y+.08)<.0001
        assert abs(d.lens-46 if kind=="PERSP" else d.ortho_scale-7)<.001
        for bad in [lambda: landmarks(cam,[(0,-9,0)]),lambda: alignCamera(cam,points,xy[:2]),
                    lambda: alignCamera(cam,[points[0]]*3,xy),lambda: alignCamera(cam,points,[(1e9+x,y) for x,y in xy])]:
            try: bad()
            except ValueError: pass
            else: raise AssertionError()
        assert abs(d.shift_x-.12)<.0001 and abs(d.shift_y+.08)<.0001
}`,
  );
  call("run", "calibrate.asdb", "--threads", "1");
});

test("live checkpoints, rollback, named isolation, mapped errors, input safety and inspection", () => {
  put("base.asdb", 'x=lookup("Cube")\nx.name="Block"');
  call("run", "base.asdb", "--output", "base.blend", "--threads", "1");
  const original = get("base.blend");
  put("neighbor.py", 'label="loaded"');
  live((started) => {
    assert.equal(started.pid, json("session", "status").pid);
    fails(() => call("session", "start"), /already active/);
    fails(() => call("inspect", "--session", "other"), /No running session/);
    fails(() => call("session", "checkpoint", "../bad"), /Invalid checkpoint/);
    assert.equal(json("session", "checkpoint").checkpoint, "checkpoint-1");
    fails(
      () => call("session", "checkpoint", "checkpoint-1"),
      /already exists/,
    );
    fails(() => call("session", "save", "base.blend"), /existing path/);
    const output = exec(
      'py { from neighbor import label }\nprint(label)\nmove(lookup("Block"),(2,0,0))',
    );
    assert.equal(output.stdout, "loaded\n");
    assert.deepEqual(output.changed, {
      added: [],
      removed: [],
      modified: ["Block"],
    });
    assert.deepEqual(inspect("--changed").changed, output.changed);
    assert.deepEqual(inspect("--object", "Block", "--fields", "origin"), {
      object: { origin: [2, 0, 0] },
    });
    fails(
      () => inspect("--object", "Block", "--fields", "nonexistent"),
      /Unknown field/,
    );
    assert.equal(inspect("--frame", "41").frame, 41);
    assert.equal(inspect().frame, 1);
    exec(
      'obj=lookup("Block")\nother=box(1,1,1)\nassign(other,obj.active_material)\nboolean(other,obj)',
    );
    const info = inspect(
      "--shared",
      "--dependents",
      "Block",
      "--object",
      "Box",
      "--fields",
      "parameters,dependencies",
    );
    assert.deepEqual(info.shared.Material, ["Block", "Box"]);
    assert.equal(info.dependents[0].object, "Box");
    assert.equal(info.object.dependencies[0].object, "Block");
    assert.equal(
      info.object.parameters.modifiers.BOOLEAN.operation,
      "DIFFERENCE",
    );
    assert.deepEqual(inspect("--find", "Bl*", "--fields", "type").matches, [
      { name: "Block", type: "MESH" },
    ]);
    put("bad.asdb", 'move(lookup("Block"),(4,0,0))\nmissing()');
    fails(
      () => call("exec", "bad.asdb", "--atomic"),
      /bad.asdb:2[\s\S]*Restored/,
    );
    assert.deepEqual(
      inspect("--object", "Block", "--fields", "origin").object.origin,
      [2, 0, 0],
    );
    assert.equal(
      json("session", "save", "edited.blend").saved,
      join(cwd, "edited.blend"),
    );
    fails(() => call("session", "save", "edited.blend"), /existing path/);
    assert.equal(json("session", "rollback").restored, "checkpoint-1");
    assert.deepEqual(
      inspect("--object", "Block", "--fields", "origin").object.origin,
      [0, 0, 0],
    );
    assert.equal(inspect().objects, 3);
    assert.deepEqual(get("base.blend"), original);
    exec(
      'py { import sys; assert "sphere" not in globals() and "obj" not in globals() and "asdblend" not in sys.modules }',
    );
    exec('print(1)\npy { assert "sphere" not in globals() }', "--no-lib");
  }, "base.blend");
  fails(() => call("session", "status"), /No running session/);
  assert.deepEqual(
    inspect("edited.blend", "--object", "Block", "--fields", "origin").object
      .origin,
    [2, 0, 0],
  );
  assert.deepEqual(get("base.blend"), original);
});

test("components rebuild dependents only, survive round-trip and protect unmanaged users", () => {
  const source = `component hair(face) {
    h=lookup("Head")
    strands=groom(scatter(h,12),name:"Locks")
    parent(strands,h)
}
component face {
    o=ellipsoid((1,1,2),name:"Head")
    assign(o,procedural())
}
component studio {
    lamp=light((1,2,3))
    lamp.name="Studio"
}`;
  const revised = source.replace("1,1,2", "1,1,3");
  live(() => {
    const partial = exec(source, "--component", "hair");
    assert.deepEqual(partial.built, ["face", "hair"]);
    assert.deepEqual(partial.skipped, ["studio"]);
    assert.deepEqual(exec(source).built, ["studio"]);
    const unrelated = source.replace("lamp=light", "lamp=doesNotExist");
    assert.deepEqual(exec(unrelated, "--component", "face").built, [
      "face",
      "hair",
    ]);
    const stamp = exec('print(lookup("Studio").session_uid)').stdout;
    assert.deepEqual(exec(source).built, []);
    assert.deepEqual(exec(source, "--component", "hair").built, ["hair"]);
    assert.deepEqual(exec(revised).built, ["face", "hair"]);
    assert.equal(exec('print(lookup("Studio").session_uid)').stdout, stamp);
    const report = inspect(
      "--components",
      "--object",
      "Head",
      "--fields",
      "bounds",
    );
    assert.deepEqual(report.components.hair.deps, ["face"]);
    assert.ok(Math.abs(report.object.bounds.dimensions[2] - 6) < 1e-4);
    fails(() => exec(revised.replace("h,12", "h,0")), /Restored pre-edit/);
    assert.deepEqual(exec(revised).built, []);
    assert.equal(inspect("--find", "Locks*").matches.length, 1);
    call("session", "save", "parts.blend");
    exec('boolean(lookup("Cube"),lookup("Head"))');
    fails(() => exec(source), /still used by Cube/);
    assert.equal(
      inspect("--object", "Head", "--fields", "bounds").object.bounds.max[2],
      3,
    );
  });
  live(() => {
    assert.deepEqual(exec(revised).built, []);
    assert.deepEqual(exec(revised, "--component", "face").kept, ["studio"]);
    exec(
      'py { import bpy }\no=lookup("Head").copy()\nbpy.context.collection.objects.link(o)',
    );
    fails(() => exec(source), /duplicate ownership/);
  }, "parts.blend");
  put("parts.asdb", source);
  call(
    "run",
    "parts.asdb",
    "--input",
    "parts.blend",
    "--output",
    "parts-new.blend",
    "--threads",
    "1",
  );
  assert.equal(
    inspect("parts-new.blend", "--object", "Head", "--fields", "bounds").object
      .bounds.max[2],
    2,
  );
});

test("targeted rebuilds include side inputs of affected consumers and protect omitted dependents", () => {
  const graph = `component stage { box(1,1,1) }
component trim { sphere() }
component assembly(stage,trim) { cylinder(1,2) }
component independent { plane(2,2) }`;
  live(() => {
    const first = exec(graph, "--component", "stage", "--explain");
    assert.deepEqual(first.diagnostics.independent, {
      status: "skipped",
      reasons: ["new"],
    });
    assert.deepEqual(first.diagnostics.assembly.reasons, [
      "new",
      "rebuilt stage",
      "rebuilt trim",
    ]);
    assert.deepEqual(first.built, ["stage", "trim", "assembly"]);
    assert.deepEqual(first.skipped, ["independent"]);
    assert.deepEqual(exec(graph, "--component", "trim").built, [
      "trim",
      "assembly",
    ]);
    fails(
      () => exec("component stage { box(2,1,1) }"),
      /Include dependent component assembly/,
    );
    assert.deepEqual(exec(graph).built, ["independent"]);
    fails(
      () =>
        exec(
          "missing()",
          "--preview",
          "bad.png",
          "--reference",
          resolve("docs/study.png"),
          "--opacity",
          "0x1",
        ),
      /Expected opacity/,
    );
    fails(() => inspect("--size", "bad", "--at", "0,0"), /Expected size/);
  });
});

test("concurrent session writers execute serially on one Blender process", async () => {
  call("session", "start");
  try {
    await Promise.all(
      [1, 2, 3].map(
        (n) =>
          new Promise((done, fail) => {
            const child = spawn(cli, ["exec", "-"], { cwd, timeout: 30000 });
            let errors = "";
            child.on("error", fail);
            child.stderr.on("data", (x) => (errors += x));
            child.on("close", (code) =>
              code === 0 ? done() : fail(new Error(errors)),
            );
            child.stdin.end('move(lookup("Cube"),(' + n + ",0,0))");
          }),
      ),
    );
    assert.deepEqual(
      inspect("--object", "Cube", "--fields", "origin").object.origin,
      [6, 0, 0],
    );
  } finally {
    call("session", "stop");
  }
});

test("frame reports preserve unkeyed live edits even on failure", () => {
  live(() => {
    exec(`o=lookup("Cube")
keys(o,"location.x",[(1,0),(10,3)])
o.location.x=7`);
    const origin = (...args) =>
      inspect("--object", "Cube", "--fields", "origin", ...args).object.origin;
    assert.deepEqual(origin(), [7, 0, 0]);
    assert.deepEqual(origin("--frame", "10"), [3, 0, 0]);
    assert.deepEqual(origin(), [7, 0, 0]);
    fails(() => inspect("--frame", "10", "--object", "Missing"), /Missing/);
    assert.deepEqual(origin(), [7, 0, 0]);
    assert.equal(inspect().frame, 1);
  });
});

test("same-camera checkpoint comparison, frame and setting restoration, crops, overlays and contact sheets", () => {
  const pngSize = (file) => [
    get(file).readUInt32BE(16),
    get(file).readUInt32BE(20),
  ];
  const render = (cmd, file, ...args) => {
    const report = json(cmd, "--size", "48x36", "--output", file, ...args);
    assert.deepEqual(pngSize(file), report.size);
    return report;
  };
  live(() => {
    exec(`c=camera((0,-8,0))
c.name="Side"
c.data.type="ORTHO"
c.data.ortho_scale=5
py {
    import bpy
    s=bpy.context.scene
    s.camera=lookup("Camera")
    s.timeline_markers.new("cut",frame=1).camera=s.camera
    s.render.resolution_percentage=71
    s.render.filepath="//untouched.png"
    s.render.border_min_x=.25
    s.render.use_border=True
    s.render.use_crop_to_border=False
    s.cycles.samples=37
    s.frame_set(5,subframe=.25)
}`);
    const original = inspect();
    const pixels = inspect(
      "--view",
      "Side",
      "--size",
      "48x36",
      "--at",
      "24,18",
      "--landmarks",
      "Cube",
      "--fields",
      "type",
    );
    const region = inspect(
      "--view",
      "Side",
      "--size",
      "48x36",
      "--region",
      "22,16,4,4",
      "--fields",
      "type",
    ).region;
    assert.deepEqual(region, {
      samples: 16,
      objects: [{ name: "Cube", type: "MESH", hits: 16 }],
    });
    assert.equal(pixels.hit.name, "Cube");
    assert.equal(pixels.hit.type, "MESH");
    assert.ok(Math.abs(pixels.hit.point[1] + 1) < 1e-4);
    assert.ok(Math.abs(pixels.landmarks.Cube[1] - 18) < 1e-4);
    assert.equal(inspect("--size", "48x36", "--at", "24,18").hit.name, "Cube");
    assert.equal(
      inspect("--view", "Side", "--size", "48x36", "--at", "0,0").hit,
      null,
    );
    fails(() => inspect("--size", "48x36", "--at", "99,99"), /outside frame/);
    call("session", "checkpoint", "origin");
    const base = render("preview", "ref.png");
    assert.deepEqual(base.size, [48, 36]);
    const before = get("ref.png");
    const alternate = render(
      "compare",
      "alternate.png",
      "--reference",
      "ref.png",
      "--view",
      "Side",
    );
    assert.ok(alternate.views[0].changedPixels > 0);
    const crop = render(
      "preview",
      "crop.png",
      "--region",
      "7,9,19,14",
      "--frame",
      "12",
    );
    assert.deepEqual(crop.size, [19, 14]);
    assert.deepEqual(crop.views[0].crop, [7, 9, 19, 14]);
    const object = render(
      "preview",
      "obj.png",
      "--object",
      "Cube",
      "--padding",
      "15%",
    );
    assert.ok(object.size[0] > 0 && object.size[0] < 48);
    const pad = render(
      "preview",
      "padded.png",
      "--region",
      "Cube",
      "--padding",
      "15%",
    );
    assert.deepEqual(pad.size, object.size);
    assert.deepEqual(
      render("preview", "sheet.png", "--views", "Camera,Side", "--columns", "1")
        .size,
      [48, 72],
    );
    const overlay = render(
      "compare",
      "overlay.png",
      "--reference",
      "ref.png",
      "--mode",
      "overlay",
      "--opacity",
      ".3",
    );
    assert.equal(overlay.views[0].changedPixels, 0);
    exec('move(lookup("Camera"),(.65,0,0))');
    assert.equal(
      render("compare", "identical.png", "--before", "origin", "--mode", "diff")
        .views[0].maxError,
      0,
    );
    exec('move(lookup("Cube"),(1,0,0))');
    const diff = render("compare", "changed.png", "--before", "origin");
    assert.ok(diff.views[0].mae > 0 && diff.views[0].changedPixels > 0);
    assert.deepEqual(diff.size, [96, 72]);
    const side = render(
      "compare",
      "side.png",
      "--reference",
      "ref.png",
      "--mode",
      "side",
      "--region",
      "0,0,24,18",
    );
    assert.deepEqual(side.size, [48, 18]);
    assert.deepEqual(inspect("--changed").changed.modified, ["Cube"]);
    assert.deepEqual(inspect(), original);
    exec(`py {
    import bpy,numpy as np
    s=bpy.context.scene
    assert s.timeline_markers["cut"].camera==s.camera==s.objects["Camera"]
    assert abs(s.frame_subframe-.25)<1e-5 and s.frame_current==5
    assert s.render.filepath=="//untouched.png" and s.cycles.samples==37
    assert s.render.use_border and s.render.border_min_x==.25 and not s.render.use_crop_to_border
    assert len(bpy.data.scenes)==1 and len(bpy.data.objects)==4 and len(bpy.data.cameras)==2
    def rgba(file):
        image=bpy.data.images.load(file)
        return np.array(image.pixels[:]).reshape(image.size[1],image.size[0],4)
    ref=rgba("ref.png")
    assert ref.std()>.01 and np.allclose(ref,rgba("overlay.png"),atol=.01)
    assert rgba("identical.png")[:,:,:3].max()==0
    assert not np.array_equal(*np.split(rgba("sheet.png"),2))
}`);
    fails(() => render("preview", "ref.png"), /existing path/);
    symlinkSync("absent.png", join(cwd, "alias.png"));
    fails(() => render("preview", "alias.png"), /existing path/);
    assert.ok(!existsSync(join(cwd, "absent.png")));
    fails(
      () => render("preview", "fail.png", "--region", "80,80,1,1"),
      /no area/,
    );
    fails(
      () => render("compare", "bad.png", "--reference", "sheet.png"),
      /aspect ratio/,
    );
    fails(
      () => render("compare", "bad.png", "--before", "absent"),
      /Unknown checkpoint/,
    );
    assert.ok(!existsSync(join(cwd, "bad.png")));
    assert.deepEqual(get("ref.png"), before);
    call("session", "save", "visual.blend");
    call("session", "rollback", "origin");
    assert.equal(
      render("compare", "restored.png", "--before", "origin", "--view", "Side")
        .views[0].changedPixels,
      0,
    );
    exec('move(lookup("Cube"),(1,0,0))');
    assert.ok(
      render("compare", "edited.png", "--before", "origin", "--frame", "5")
        .views[0].changedPixels > 0,
    );
  });
  const file = get("visual.blend");
  assert.deepEqual(
    render("preview", "offline.png", "visual.blend", "--view", "Side").size,
    [48, 36],
  );
  assert.equal(
    render(
      "compare",
      "offline-compare.png",
      "visual.blend",
      "--view",
      "Side",
      "--reference",
      "offline.png",
    ).views[0].changedPixels,
    0,
  );
  assert.deepEqual(get("visual.blend"), file);
});

test("one-call edit, preview and save plus checkpoint errors stay recoverable", () => {
  const args = ["--session", "combined"];
  try {
    const start = json(
      "exec",
      resolve("examples/portrait.asdb"),
      "--start",
      ...args,
      "--preview",
      "two.png",
      "--size",
      "48x48",
      "--views",
      "Front,ThreeQuarter",
    );
    assert.deepEqual(start.preview.size, [96, 48]);
    assert.deepEqual(start.built, ["face", "hair", "pedestal", "studio"]);
    assert.equal(
      inspect(...args, "--at", "24,24", "--size", "48x48").hit.name,
      "Face",
    );
    json("session", "checkpoint", "before", ...args);
    fails(
      () =>
        exec(
          'move(lookup("Face"),(0,0,.3))',
          ...args,
          "--preview",
          "invalid.png",
          "--before",
          "missing",
          "--atomic",
          "--stop",
        ),
      /Unknown checkpoint[\s\S]*Restored/,
    );
    assert.deepEqual(
      inspect(...args, "--object", "Face", "--fields", "origin").object.origin,
      [0, 0, 0],
    );
    const result = exec(
      'move(lookup("Face"),(0,0,.1))',
      ...args,
      "--preview",
      "latest.png",
      "--size",
      "48x48",
      "--before",
      "before",
      "--mode",
      "diff",
      "--object",
      "Face",
      "--fields",
      "keys",
      "--output",
      "combined.blend",
      "--stop",
    );
    assert.equal(result.object.keys[1].name, "Smile");
    assert.ok(result.preview.views[0].changedPixels > 0);
    assert.ok(existsSync(join(cwd, "combined.blend")));
    fails(() => call("session", "status", ...args), /No running session/);
  } finally {
    try {
      call("session", "stop", ...args);
    } catch {}
  }
});
test("agent trial accounting keeps retries and token sources separate", async () => {
  const { summarize } = await import("../bench/trace.mjs");
  const events = [
    { ms: 0, type: "model", inputTokens: 100, outputTokens: 20 },
    { ms: 1, type: "tool", kind: "docs", failed: false, tokens: 8 },
    { ms: 2, type: "tool", kind: "inspect", failed: true, tokens: 4 },
    { ms: 3, type: "preview", stage: 1, accepted: false },
    ...[1, 2, 3, 4, 5].map((stage) => ({
      ms: 10 * stage,
      type: "preview",
      stage,
      accepted: true,
    })),
    { ms: 60, type: "finish" },
  ];
  const encode = (events) => events.map((e) => JSON.stringify(e)).join("\n");
  assert.deepEqual(summarize(encode(events)), {
    turns: 1,
    inputTokens: 100,
    outputTokens: 20,
    totalTokens: 120,
    toolCalls: 2,
    failedCalls: 1,
    documentationTokens: 8,
    inspectionTokens: 4,
    iterations: 6,
    firstPreviewMs: 3,
    revisionMs: [7, 10, 10, 10, 10],
    acceptedMs: [10, 20, 30, 40, 50],
    totalMs: 60,
  });
  assert.throws(() => summarize(encode(events.slice(0, -1))), /Incomplete/);
  assert.throws(() => summarize(encode([events[1], events[0]])), /backwards/);
});

test("checkpoints and atomic recovery preserve relative textures, including export to another directory", () => {
  put("swatch.png", readFileSync(resolve("docs/study.png")));
  put(
    "texture.asdb",
    `image=tex("swatch.png",srgb)
replaceMaterial(lookup("Cube"),material(image))
image.filepath="//swatch.png"`,
  );
  call("run", "texture.asdb", "--threads", "1", "--output", "texture.blend");
  const original = get("texture.blend");
  const verify = `py { import bpy,os }
paths=missingAssets()
py {
    assert os.path.exists(bpy.data.filepath)
    assert not paths, paths
    im=bpy.data.images["swatch.png"]
    assert os.path.samefile(bpy.path.abspath(im.filepath),"swatch.png")
}`;
  const sub = mkdtempSync(join(cwd, "copy-"));
  const output = join(sub, "texture.blend");
  live(() => {
    call("session", "checkpoint", "safe");
    call("session", "rollback", "safe");
    exec(verify);
    fails(
      () => exec('move(lookup("Cube"),(0,1,0))\nmissing()', "--atomic"),
      /Restored/,
    );
    exec(verify);
    call("session", "save", output);
  }, "texture.blend");
  live(() => exec(verify), output);
  assert.deepEqual(get("texture.blend"), original);
});

test("large change summaries, bounded Python output, restart and session separation", () => {
  fails(
    () => call("session", "start", "--blender", join(cwd, "no-such-blender")),
    /failed to start/,
  );
  fails(() => call("session", "start", "--session", ".."), /Invalid session/);
  live(() => {
    const result = exec(`py {
    import bpy
    for i in range(50):
        bpy.context.collection.objects.link(bpy.data.objects.new(f"Point{i:02d}",None))
}`);
    assert.equal(result.changeCounts.added, 50);
    assert.equal(result.changed.added.length, 20);
    assert.equal(result.truncated, true);
    assert.equal(inspect("--changed").changed.added.length, 50);
    assert.equal(
      inspect("--changed", "--find", "Point2*").changed.added.length,
      10,
    );
    const log = exec('print("x"*1100000)');
    assert.ok(log.stdout.length < 33000 && log.stdout.includes("truncated"));
    const a = json("session", "status");
    const b = json("session", "start", "--session", "other");
    try {
      assert.notEqual(a.pid, b.pid);
      assert.equal(inspect("--session", "other").objects, 3);
      assert.equal(inspect().objects, 53);
    } finally {
      call("session", "stop", "--session", "other");
    }
  });
});
