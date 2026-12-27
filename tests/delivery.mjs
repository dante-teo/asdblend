import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import {
  existsSync,
  mkdirSync,
  readFileSync,
  renameSync,
  symlinkSync,
  writeFileSync,
} from "node:fs";
import { join } from "node:path";
import { movieTools, workspace } from "./support/scene.mjs";

const digest = (bytes) => createHash("sha256").update(bytes).digest("hex");
const scene = `py {
    import bpy
    s=bpy.context.scene
    s.render.engine='CYCLES'
    s.cycles.samples=2
    s.cycles.use_denoising=False
    s.render.fps=24
    s.render.resolution_x,s.render.resolution_y=24,18
    s.render.resolution_percentage=100
    s.frame_start=3
    s.frame_set(5,subframe=.25)
}
animate(lookup("Cube"),"location.x",[(3,-1),(12,1)],ease:"LINEAR")
`;

test("sample overrides affect native Cycles rendering and identify a resumable batch", (t) => {
  const { run, json, fails, get, cwd } = workspace(t);
  run(
    "overrides",
    scene +
      `
py {
    seen=[]
    def capture(*args):
        seen.append(s.cycles.samples)
    bpy.app.handlers.render_pre.append(capture)
    try:
        opts=dict(samples=1,depth=8,overrides={3:2,5:{"samples":3}})
        a=renderBatch("first",[3,4,5],"r",**opts)
        b=renderBatch("first",[5,6],"r",resume=True,**opts)
        assert seen==[2,1,3,1],seen
        assert a["rendered"]==[3,4,5] and b["skipped"]==[5]
        for bad in [{3:0},{3:True},{3:{"noise":1}},{3.5:2}]:
            try: renderBatch("invalid",[3],"r",overrides=bad)
            except ValueError: pass
            else: assert False
    finally:
        bpy.app.handlers.render_pre.remove(capture)
    assert s.cycles.samples==2 and s.frame_current_final==5.25
}`,
    "--output",
    "saved.blend",
  );
  assert.ok(!existsSync(join(cwd, "invalid")));
  assert.deepEqual(JSON.parse(get("first/asdblend.json")).sampleOverrides, {
    3: 2,
    5: 3,
  });
  const args = [
    "render",
    "saved.blend",
    "--output",
    "take",
    "--frames",
    "3:4",
    "--samples",
    "1",
    "--sample-overrides",
  ];
  assert.deepEqual(json(...args, "3:4=2,5=3").rendered, [3, 4]);
  assert.deepEqual(json(...args, "5=3,3:4=2", "--resume").skipped, [3, 4]);
  fails(/settings changed/, ...args, "3:4=2", "--resume");
  fails(/Duplicate sample/, ...args, "3:4=1,4=1", "--resume");
  fails(/sample overrides/, ...args, "3=0");
});

test("handoff checks every reused frame and preserves timing and provenance across revisions", (t) => {
  const { run, json, fails, get, cwd } = workspace(t);
  run(
    "batches",
    scene +
      `
py {
    renderBatch("a",[3,4,5],"look",fps=48,samples=1)
    renderBatch("b",[6,7,8],"final",fps=48,samples=2)
    renderBatch("wrong",[6],"rate",fps=24,samples=1)
    s.render.fps_base=1.001
    renderBatch("ntsc",[3,4],"film",samples=1)
}`,
    "--output",
    "ntsc.blend",
  );
  const base = [
    "handoff",
    "a",
    "--frames",
    "4:8",
    "--splice",
    "6=b",
    "--output",
    "handover/take.json",
  ];
  const original = get("a/0004.png");
  const report = json(...base);
  assert.equal(report.batches, 2);
  const record = JSON.parse(get("handover/take.json"));
  assert.deepEqual(record.timeBase, [1, 48]);
  json("handoff", "ntsc", "--frames", "3:4", "-o", "ntsc.json");
  const ntsc = JSON.parse(get("ntsc.json"));
  assert.deepEqual(ntsc.timeBase, [1001, 24000]);
  if (movieTools()) {
    const preview = json(
      "preview",
      "ntsc.blend",
      "--frames",
      "3:4",
      "--movie",
      "--size",
      "24x18",
      "-o",
      "ntsc.mp4",
    );
    assert.equal(preview.fps, ntsc.fps);
  }
  assert.deepEqual(
    ntsc.frames.map((x) => x.sourceFrame),
    [3, 4],
  );
  assert.equal(record.durationSeconds, 5 / 48);
  assert.deepEqual(
    record.sources.map((item) => item.revision),
    ["look", "final"],
  );
  assert.deepEqual(
    record.frames.map((item) => item.pts),
    [0, 1, 2, 3, 4],
  );
  assert.deepEqual(
    record.frames.map((item) => item.sourceFrame),
    [3.5, 4, 4.5, 5, 5.5],
  );
  assert.equal(record.frames[0].file, "../a/0004.png");
  assert.equal(record.frames[2].file, "../b/0006.png");
  for (const { file, sha256 } of record.frames)
    assert.equal(sha256, digest(get("handover/" + file)));
  assert.deepEqual(get("a/0004.png"), original);
  fails(/Refusing existing path/, ...base);
  fails(
    /Incompatible/,
    "handoff",
    "a",
    "--frames",
    "4:6",
    "--splice",
    "6=wrong",
    "-o",
    "bad.json",
  );
  fails(/consecutive/, "handoff", "a", "--frames", "3,5", "-o", "bad.json");
  fails(
    /Missing or unsafe/,
    "handoff",
    "a",
    "--frames",
    "3:6",
    "-o",
    "bad.json",
  );
  const last = json(
    "handoff",
    "a",
    "--frames",
    "5:6",
    "--splice",
    "6=b",
    "-o",
    "cut.json",
  );
  assert.equal(last.frames, 2);
  assert.deepEqual(
    JSON.parse(get("cut.json")).frames.map(({ file }) => file),
    ["a/0005.png", "b/0006.png"],
  );
  const damaged = Buffer.from(original);
  damaged[42] ^= 1;
  writeFileSync(join(cwd, "a/0004.png"), damaged);
  fails(
    /Unverified frame/,
    "handoff",
    "a",
    "--frames",
    "3:5",
    "-o",
    "bad.json",
    "--movie",
  );
  assert.deepEqual(get("a/0004.png"), damaged);
  assert.ok(
    !existsSync(join(cwd, "bad.json")) && !existsSync(join(cwd, "bad.mp4")),
  );
});

test(
  "handoff MP4 trims a full mix to selected output frames and pads silence",
  { skip: !movieTools() },
  (t) => {
    const { run, get, exec, json, fails } = workspace(t);
    run(
      "film",
      scene +
        `
py {
    import wave,math,struct
    s.render.pixel_aspect_x=2
    with wave.open("mix.wav","wb") as w:
        w.setparams((1,2,48000,0,"NONE",""))
        w.writeframes(bytes(2*6000)+b"".join(struct.pack("<h",int(12000*math.sin(.1*i))) for i in range(4000)))
    renderBatch("images",range(3,11),"movie",samples=1,depth=8)
}`,
    );
    const args = [
      "handoff",
      "images",
      "--frames",
      "5:10",
      "--sound",
      "mix.wav",
      "--movie",
      "-o",
      "edit.json",
    ];
    json(...args);
    const m = JSON.parse(get("edit.json"));
    assert.equal(m.sound.offsetSeconds, 2 / 24);
    assert.equal(m.sound.sha256, digest(get("mix.wav")));
    assert.equal(m.movie.sha256, digest(get("edit.mp4")));
    const streams = JSON.parse(
      exec(
        "ffprobe",
        "-v",
        "error",
        "-show_streams",
        "-of",
        "json",
        "edit.mp4",
      ),
    ).streams;
    assert.deepEqual(
      streams.map((x) => x.codec_name),
      ["h264", "aac"],
    );
    assert.equal(streams[0].nb_frames, "6");
    assert.equal(streams[0].sample_aspect_ratio, "2:1");
    for (const stream of streams)
      assert.ok(Math.abs(Number(stream.duration) - 0.25) < 0.001);
    exec(
      "ffmpeg",
      "-threads",
      "1",
      "-v",
      "error",
      "-i",
      "edit.mp4",
      "-ac",
      "1",
      "-ar",
      "48000",
      "-f",
      "s16le",
      "audio.raw",
    );
    const samples = get("audio.raw");
    const peak = (a, b) =>
      Math.max(
        ...Array.from({ length: b - a }, (_, i) =>
          Math.abs(samples.readInt16LE((i + a) * 2)),
        ),
      );
    assert.ok(
      peak(0, 1200) < 100 && peak(2600, 5400) > 1000 && peak(7000, 11000) < 100,
    );
    fails(/Refusing existing path/, ...args);
    exec(
      "ffmpeg",
      "-threads",
      "1",
      "-v",
      "error",
      "-i",
      "mix.wav",
      "-af",
      "apad=whole_len=12000",
      "-c:a",
      "aac",
      "approved.m4a",
    );
    const copy = [
      "handoff",
      "images",
      "--sound",
      "approved.m4a",
      "--copy-audio",
      "--movie",
      "--frames",
    ];
    fails(/scene start/, ...copy, "5:10", "-o", "copy.json");
    fails(/video duration/, ...copy, "3:7", "-o", "copy.json");
    fails(
      /requires --movie/,
      "handoff",
      "images",
      "--copy-audio",
      "--frames",
      "3:8",
      "-o",
      "copy.json",
    );
    json(...copy, "3:8", "-o", "copy.json");
    const signature = (path) =>
      exec(
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "a",
        "-show_packets",
        "-show_data_hash",
        "sha256",
        "-show_entries",
        "packet=pts,dts,duration,data_hash",
        "-of",
        "csv",
        path,
      );
    assert.equal(signature("approved.m4a"), signature("copy.mp4"));
    assert.equal(
      JSON.parse(get("copy.json")).sound.copied.packetsSha256,
      digest(signature("approved.m4a")),
    );
  },
);

test("portable bundle rebuilds from moved sources, packs media, records imports and detects edits", (t) => {
  const { run, get, json, fails, put, cwd } = workspace(t);
  mkdirSync(join(cwd, "project/main"), { recursive: true });
  run(
    "setup",
    `py {
    import bpy,wave,os,shutil
    original=os.path.join(bpy.utils.system_resource("DATAFILES",path="fonts"),"Inter.woff2")
    shutil.copyfile(original,"project/title.woff2")
    with wave.open("project/tap.wav","wb") as w:
        w.setparams((1,2,48000,0,"NONE",""))
        w.writeframes(bytes(96000))
    img=bpy.data.images.new("tile",width=4,height=4)
    img.filepath_raw=os.path.abspath("project/tile.png")
    img.save()
    bpy.data.images.remove(img)
    bpy.context.scene.frame_end=12
}`,
    "--output",
    "project/base.blend",
  );
  put(
    "project/main/shot.asdb",
    `py {
    import detail,bpy
    assert bpy.context.scene.frame_end==12
    assert detail.value==17
}
mark=svg("mark.svg",width:1)
snd=sound("tap.wav",at:3,pack:True)
art=imagePlane("tile.png")
label=text("Type",font:"title.woff2",name:"Label")
`,
  );
  put("project/detail.py", "from sizes import value\n");
  put("project/sizes.py", "value=17\n");
  put("project/mark.svg", readFileSync("examples/seal.svg"));
  put("project/notes.txt", "explicit input");
  put("project/.env", "private");
  const build = [
    "bundle",
    "project/main/shot.asdb",
    "--input",
    "project/base.blend",
    "--import-root",
    "project",
    "--include",
    "notes.txt",
    "--include",
    "detail.py",
    "--output",
    "copy",
  ];
  mkdirSync(join(cwd, "other"));
  fails(
    /root containing the entry/,
    "bundle",
    "project/main/shot.asdb",
    "--import-root",
    "other",
    "-o",
    "invalid-root",
  );
  const original = digest(get("project/base.blend"));
  const result = json(...build);
  assert.equal(result.packed, 2);
  assert.equal(digest(get("project/base.blend")), original);
  const manifest = JSON.parse(get("copy/bundle.json"));
  assert.equal(manifest.base, "source/base.blend");
  assert.equal(
    manifest.files.find((f) => f.path === "source/detail.py").role,
    "module",
  );
  assert.equal(manifest.entry, "source/main/shot.asdb");
  assert.deepEqual(manifest.files.map((x) => x.path).sort(), [
    "scene.blend",
    "source/base.blend",
    "source/detail.py",
    "source/main/shot.asdb",
    "source/mark.svg",
    "source/notes.txt",
    "source/sizes.py",
    "source/tap.wav",
    "source/tile.png",
    "source/title.woff2",
  ]);
  assert.ok(!existsSync(join(cwd, "copy/source/.env")));
  fails(/Refusing existing path/, ...build);
  renameSync(join(cwd, "copy"), join(cwd, "moved"));
  renameSync(join(cwd, "project"), join(cwd, "elsewhere"));
  assert.equal(json("bundle", "moved", "--verify").verified, true);
  run(
    "open",
    `absent=missingAssets()
py {
    import bpy
    assert not absent,absent
    assert bpy.context.scene.sequence_editor.strips[0].sound.packed_file
    assert bpy.data.images["tile.png"].packed_file
    assert bpy.context.scene.objects["Label"].data.font.packed_file
}`,
    "--input",
    "moved/scene.blend",
  );
  const rebundle = json(
    "bundle",
    "moved/source/main/shot.asdb",
    "--input",
    "moved/source/base.blend",
    "--import-root",
    "moved/source",
    "--include",
    "notes.txt",
    "-o",
    "second",
  );
  assert.equal(rebundle.files, result.files);
  assert.deepEqual(rebundle.render, result.render);
  writeFileSync(join(cwd, "moved/source/sizes.py"), "value=12");
  fails(/content changed/, "bundle", "moved", "--verify");
});

test("packed media cannot pull unrelated replacement files into a bundle", (t) => {
  const { put, run, json, get, cwd } = workspace(t);
  run(
    "pack",
    `
py {
    import wave
    with wave.open("cue.wav","wb") as w:
        w.setparams((1,2,48000,0,"NONE",""))
        w.writeframes(bytes(96000))
}
cue=sound("cue.wav",pack:True)
`,
    "--output",
    "base.blend",
  );
  put("edit.asdb", 'o=lookup("Cube")');
  const build = ["bundle", "edit.asdb", "--input", "base.blend", "-o"];
  json(...build, "matching");
  assert.deepEqual(get("matching/source/cue.wav"), get("cue.wav"));
  writeFileSync(join(cwd, "cue.wav"), Buffer.alloc(get("cue.wav").length, 1));
  json(...build, "replaced");
  assert.equal(json("bundle", "replaced", "--verify").verified, true);
  assert.ok(!existsSync(join(cwd, "replaced/source/cue.wav")));
  run(
    "reopen",
    `py {
    import bpy
    assert bpy.context.scene.sequence_editor.strips[0].sound.packed_file.data[:4]==b"RIFF"
}`,
    "--input",
    "replaced/scene.blend",
  );
});

test("bundling excludes symlink escapes, outside dependencies, and changed inputs", (t) => {
  const { put, cwd, fails, json } = workspace(t);
  mkdirSync(join(cwd, "src"));
  put("separate.svg", readFileSync("examples/seal.svg"));
  put("src/unsafe.asdb", 'logo=svg("../separate.svg")');
  put(
    "src/only.asdb",
    'py { import sys; assert "asdblend" not in sys.modules }',
  );
  put("src/changed.asdb", 'py { open("note.txt","w").write("new value") }');
  put("src/note.txt", "old value");
  symlinkSync("../separate.svg", join(cwd, "src/shortcut.svg"));
  for (const path of ["../separate.svg", "shortcut.svg"])
    fails(
      /without symlinks/,
      "bundle",
      "src/only.asdb",
      "--include",
      path,
      "-o",
      "unsafe",
    );
  fails(/without symlinks/, "bundle", "src/unsafe.asdb", "-o", "unsafe");
  fails(
    /changed during build/,
    "bundle",
    "src/changed.asdb",
    "--include",
    "note.txt",
    "-o",
    "unsafe",
  );
  assert.ok(!existsSync(join(cwd, "unsafe")));
  assert.equal(json("bundle", "src/only.asdb", "-o", "pure").files, 2);
});

test("bundling a saved component refreshes its local imports and leaves the base unchanged", (t) => {
  const { put, get, run, json, cwd } = workspace(t);
  put("dimensions.py", "span=1\n");
  run(
    "cabinet",
    `component door {
    py { from dimensions import span }
    panel=box(span,1,1)
    panel.name="Panel"
}`,
    "--output",
    "existing.blend",
  );
  const before = digest(get("existing.blend"));
  writeFileSync(join(cwd, "dimensions.py"), "span=4\n");
  json(
    "bundle",
    "cabinet.asdb",
    "--input",
    "existing.blend",
    "--output",
    "portable",
  );
  const file = JSON.parse(get("portable/bundle.json")).files.find(
    (x) => x.path === "source/dimensions.py",
  );
  assert.equal(file?.role, "module");
  assert.equal(file.sha256, digest(get("dimensions.py")));
  run(
    "rebuilt",
    `panel=lookup("Panel")
py { assert panel.dimensions.x==4 and len(find("Panel*"))==1 }`,
    "--input",
    "portable/scene.blend",
  );
  assert.equal(digest(get("existing.blend")), before);
});
