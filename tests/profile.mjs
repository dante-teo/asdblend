import test from "node:test";
import { resolve } from "node:path";
import assert from "node:assert/strict";
import { workspace } from "./support/scene.mjs";

test("profile preserves the scene, protects props and measures native hair", (t) => {
  const { run, get, call, fails } = workspace(t);
  run(
    "set",
    `desk=lookup("Cube")
book=group("Notebook")
camera((0,-6,2))
py {
    import bpy
    try:
        mobility(desk,"fixed")
    except ValueError:
        assert mobility(desk)=="UNCLASSIFIED"
    else:
        assert False
    mobility(desk,"STATIC")
    book.parent=desk
    mobility(book,"MOVABLE")
    pages=[box(.1,.1,.01) for i in range(12)]
    for page in pages:
        page.parent=book
        assert mobility(page,"STATIC")=="MOVABLE"
    loose=box(.1,.1,.1)
    loose.parent=desk
    assert mobility(loose)=="UNCLASSIFIED"
    door=box(1,1,1)
    mobility(door,"DYNAMIC")
    keyed=box(1,1,1)
    mobility(keyed,"STATIC")
    keyed.keyframe_insert("location",frame=1)
    hidden=box(1,1,1)
    hidden.hide_render=True
    mobility(hidden,"STATIC")
    assert staticMeshes()==[desk]
    assert len(book.children)==12 and all(p.parent==book for p in pages)
    for i in range(2):
        mat=bpy.data.materials.new("Paper")
        desk.data.materials.append(mat)
    mat.use_nodes=True
    node=mat.node_tree.nodes.new("ShaderNodeTexImage")
    node.image=bpy.data.images.new("Strip",width=4097,height=8)
    paths=[[(i/30,-1.2,0),(i/30,-1.2,1)] for i in range(16)]
    groom=hairCurves(paths,radius=.015)
    twin=groom.copy()
    twin.location.x=-.6
    bpy.context.scene.collection.objects.link(twin)
    hairCurves(paths,name="Hidden").hide_render=True
}`,
    "--output",
    "scene.blend",
  );
  const original = get("scene.blend");
  const profile = (...args) => call("profile", "scene.blend", ...args);
  assert.match(profile(), /Hair fibers\s+32/);
  const scan = JSON.parse(profile("--json"));
  assert.equal(scan.benchmark, undefined);
  assert.equal(scan.hair.length, 2);
  assert.ok(scan.suggestions.some((s) => s.includes("--benchmark hair")));
  assert.equal(scan.hideRender.length, 2);
  const r = JSON.parse(
    profile(
      "--frame",
      "2",
      "--scene",
      "Scene",
      "--benchmark",
      "hair",
      "--output",
      "sheet.png",
      "--json",
    ),
  );
  assert.equal(r.frame, 2);
  assert.equal(r.geometry.hairFibers, 32);
  assert.equal(r.geometry.hairPoints, 64);
  assert.equal(r.geometry.triangles, 16 * 12);
  assert.deepEqual(r.staticMeshes, ["Cube"]);
  assert.equal(r.mobility.MOVABLE.length, 13);
  assert.equal(r.blockedStatic.length, 1);
  assert.deepEqual(r.similarMaterialNames, [["Paper", "Paper.001"]]);
  assert.equal(r.largeTextures[0].width, 4097);
  assert.deepEqual(
    r.benchmark.results.map((x) => x.fibers),
    [32, 16, 8],
  );
  for (const row of r.benchmark.results) {
    assert.equal(row.runs.length, 2);
    assert.ok(row.seconds > 0 && Number.isFinite(row.savedPercent));
    assert.ok(row.mae >= 0 && row.mae <= 1);
  }
  assert.equal(r.benchmark.results[0].mae, 0);
  assert.deepEqual(get("scene.blend"), original);
  const sheet = get("sheet.png");
  assert.equal(sheet.readUInt32BE(16), 3 * r.benchmark.size[0]);
  assert.equal(sheet.readUInt32BE(20), r.benchmark.size[1]);
  assert.ok(r.benchmark.results[2].mae > 0);
  fails(
    /requires --benchmark/,
    "profile",
    "scene.blend",
    "--output",
    "bad.png",
  );
  fails(
    /exist|overwrite|unused/i,
    "profile",
    "scene.blend",
    "--benchmark",
    "hair",
    "--output",
    "sheet.png",
  );
  assert.deepEqual(get("sheet.png"), sheet);
});

test("profile blocks time-dependent modifiers without animation keys", (t) => {
  const { run, json } = workspace(t);
  run(
    "modifiers",
    `desk=lookup("Cube")
py {
    mobility(desk,"STATIC")
    for kind in ("BUILD","WAVE"):
        part=box(1,1,1)
        part.name=kind
        part.modifiers.new(kind,kind)
        mobility(part,"STATIC")
    assert staticMeshes()==[desk]
}`,
    "--output",
    "modifiers.blend",
  );
  const scan = json("profile", "modifiers.blend");
  assert.deepEqual(scan.staticMeshes, ["Cube"]);
  assert.deepEqual(
    scan.blockedStatic.map(({ name, source }) => [name, source]).sort(),
    [
      ["BUILD", "BUILD"],
      ["WAVE", "WAVE"],
    ],
  );
});

test("hair suggestions require a camera and editable curves", (t) => {
  const { run, json, fails } = workspace(t);
  run(
    "local",
    `groom=hairCurves([[(0,0,0),(0,0,1)]]*4,name:"Groom")
py {
    import bpy
    bpy.context.scene.camera=None
}`,
    "--output",
    "local.blend",
  );
  run(
    "linked",
    `camera((0,-4,2))
py {
    import bpy, os
    with bpy.data.libraries.load(os.path.abspath("local.blend"),link=True) as (_,dest):
        dest.objects=["Groom"]
    bpy.context.scene.collection.objects.link(dest.objects[0])
    assert not dest.objects[0].is_editable
}`,
    "--output",
    "linked.blend",
  );
  for (const [file, error] of [
    ["local.blend", /scene camera/],
    ["linked.blend", /editable native hair/],
  ]) {
    const scan = json("profile", file);
    assert.equal(scan.geometry.hairFibers, 4);
    assert.deepEqual(scan.suggestions, []);
    fails(error, "profile", file, "--benchmark", "hair");
  }
});

test("hair benchmark ignores and restores view-layer sample overrides", (t) => {
  const { run } = workspace(t);
  run(
    "samples",
    `camera((0,-4,2))
groom=hairCurves([[(0,0,0),(0,0,1)]]*4)
py {
    import bpy
    from pathlib import Path
    ns=globals().copy()
    for script in ("inspection.py","review.py"):
        exec((Path(${JSON.stringify(resolve("."))})/script).read_text(),ns)
    scene=bpy.context.scene
    scene.cycles.use_layer_samples="USE"
    scene.view_layers[0].samples=3
    seen=[]
    def capture(s,*args):
        seen.append((s.cycles.use_layer_samples,s.cycles.samples))
    bpy.app.handlers.render_pre.append(capture)
    try:
        ns["_scene_profile"]({"benchmark":"hair"})
    finally:
        bpy.app.handlers.render_pre.remove(capture)
    assert seen==[("IGNORE",1)]*7,seen
    assert scene.cycles.use_layer_samples=="USE"
    assert scene.view_layers[0].samples==3
}`,
  );
});
