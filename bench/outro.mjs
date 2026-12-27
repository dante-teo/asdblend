// Opt-in. Only the script and anonymous measurements belong in the checkout.
import assert from "node:assert/strict";
import { parseArgs } from "node:util";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import {
  copyFileSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  renameSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { getEncoding } from "js-tiktoken";
import { compile } from "../dist/compiler.js";

const {
  positionals: [input, ...rest],
  values: { proofs, delivery },
} = parseArgs({
  allowPositionals: true,
  options: {
    proofs: { type: "boolean", default: false },
    delivery: { type: "string" },
  },
});
if (!input?.endsWith(".blend") || rest.length)
  throw Error(
    "pnpm bench:outro /path/to/approved.blend [--proofs] [--delivery track.m4a]",
  );
const file = resolve(input);
const mix = delivery && resolve(delivery);
const digest = () => {
  const hash = createHash("sha256").update(readFileSync(file));
  if (mix) hash.update(readFileSync(mix));
  return hash.digest("hex");
};
const before = digest();
const tokens = getEncoding("o200k_base");
const jobs = [];
const dolly050 = readFileSync("bench/dolly-0.5.asdb", "utf8");
function pair(name, py, src, legacy) {
  jobs.push({
    name,
    py,
    legacy: compile(legacy, true, true).code,
    code: compile(src, true, true).code,
    tokens: {
      python: tokens.encode(py).length,
      asdblend050: tokens.encode(legacy).length,
      asdblend: tokens.encode(src).length,
    },
  });
}

pair(
  "dolly",
  `aim=bpy.data.objects.new("Aim",None)
s.collection.objects.link(aim)
for f,p,t,l in poses:
    c.location=p
    c.keyframe_insert(data_path="location",frame=f)
    aim.location=t
    aim.keyframe_insert(data_path="location",frame=f)
    c.data.lens=l
    c.data.keyframe_insert(data_path="lens",frame=f)
c.data.dof.use_dof=True
c.data.dof.focus_object=None
for f in range(poses[0][0],poses[-1][0]+1):
    s.frame_set(f)
    d=aim.matrix_world.translation-c.matrix_world.translation
    c.rotation_euler=d.to_track_quat("-Z","Y").to_euler()
    c.keyframe_insert(data_path="rotation_euler",frame=f)
    c.data.dof.focus_distance=d.length
    c.data.keyframe_insert(data_path="dof.focus_distance",frame=f)`,
  "aim=cameraPath(c,poses)",
  dolly050,
);

pair(
  "drawer",
  `parts=[root,*root.children_recursive]
copies={o:o.copy() for o in parts}
for o,new in copies.items():
    s.collection.objects.link(new)
    if o!=root:
        new.parent=copies[o.parent]
        new.matrix_parent_inverse=o.matrix_parent_inverse.copy()
    for slot in new.material_slots:
        if slot.material==old:
            slot.link='OBJECT'
            slot.material=tint
result=copies[root]
bpy.context.view_layer.update()`,
  "py { replacements={old:tint} }\nresult=variant(root,materials:replacements)",
  `py {
    copies={o:duplicate(o) for o in [root,*children(root,True)]}
    for o,new in copies.items():
        if o!=root:
            new.parent=copies[o.parent]
            new.matrix_parent_inverse=o.matrix_parent_inverse
        for i,m in enumerate(new.material_slots):
            if m.material==old: replaceMaterial(new,tint,i)
    result=copies[root]
    bpy.context.view_layer.update()
}`,
);
pair(
  "reveal",
  `socket=shader.inputs['Value_001']
for f,v in stops:
    socket.default_value=v
    socket.keyframe_insert(data_path='default_value',frame=f)`,
  'animateInput(shader,"Value_001",stops)',
  'keys(shader.id_data,shader.inputs["Value_001"].path_from_id("default_value"),stops)',
);

pair(
  "audio",
  `editor=audio.sequence_editor_create()
for path,ch,f,gain in cues:
    strip=editor.strips.new_sound(path.split('/')[-1],path,ch,f)
    strip.volume=gain
    strip.sound.pack()`,
  `py {
    for path,ch,f,gain in cues:
        sound(path,at=f,channel=ch,volume=gain,pack=True,scene=audio)
}`,
  `py {
    editor=audio.sequence_editor_create()
    for path,ch,f,gain in cues:
        strip=editor.strips.new_sound(path.split('/')[-1],path,ch,f)
        strip.volume=gain
        strip.sound.pack()
}`,
);

pair(
  "blockout",
  readFileSync("bench/rebuild.py", "utf8"),
  readFileSync("bench/rebuild.asdb", "utf8"),
  readFileSync("bench/rebuild-0.5.asdb", "utf8") + dolly050,
);

function deliver(cwd, mix) {
  const options = { cwd, encoding: "utf8", stdio: "pipe" };
  const cli = (...args) =>
    JSON.parse(
      execFileSync(resolve("dist/cli.js"), [...args, "--json"], options),
    );
  // Take a private copy. Deliver from the moved bundle after removing
  // the source directory from its original location.
  const source = join(cwd, "inputs");
  mkdirSync(source);
  copyFileSync(file, join(source, "base.blend"));
  copyFileSync("bench/proof.asdb", join(source, "proof.asdb"));
  const bundle = cli(
    "bundle",
    "inputs/proof.asdb",
    "--input",
    "inputs/base.blend",
    "--output",
    "package",
  );
  assert.equal(bundle.files, 3);
  renameSync(source, join(cwd, "originals"));
  renameSync(join(cwd, "package"), join(cwd, "moved"));
  assert.equal(cli("bundle", "moved", "--verify").verified, true);
  const render = [
    "render",
    "moved/scene.blend",
    "--size",
    "54x96",
    "--frames",
    "1:271",
    "--output",
    "frames",
    "--samples",
    "1",
    "--depth",
    "8",
    "--sample-overrides",
    "271=3",
  ];
  const start = performance.now();
  const first = cli(...render);
  const renderedMs = Math.round(performance.now() - start);
  const next = cli(...render, "--resume");
  assert.equal(first.rendered.length, 271);
  assert.deepEqual(next.skipped, first.rendered);
  assert.deepEqual(next.rendered, []);
  cli(
    "handoff",
    "frames",
    "--output",
    "review.json",
    "--frames",
    "1:271",
    "--movie",
    "--sound",
    mix,
    "--copy-audio",
  );
  const handoff = JSON.parse(readFileSync(join(cwd, "review.json"), "utf8"));
  assert.equal(handoff.frames.length, 271);
  assert.deepEqual(handoff.timeBase, [1, 60]);
  assert.ok(handoff.sound.copied.packetsSha256);
  const packets = (path) =>
    execFileSync(
      "ffprobe",
      [
        "-v",
        "error",
        "-select_streams",
        "a:0",
        "-show_packets",
        "-show_data_hash",
        "sha256",
        "-show_entries",
        "packet=pts,dts,duration,data_hash",
        "-of",
        "csv",
        path,
      ],
      options,
    );
  const audio = packets(mix);
  assert.equal(audio, packets("review.mp4"));
  const [picture, sound] = JSON.parse(
    execFileSync(
      "ffprobe",
      ["-v", "error", "-show_streams", "-of", "json", "review.mp4"],
      options,
    ),
  ).streams;
  assert.deepEqual(
    [picture.width, picture.height, picture.avg_frame_rate, picture.nb_frames],
    [54, 96, "60/1", "271"],
  );
  assert.equal(sound.duration, picture.duration);
  execFileSync(
    "ffmpeg",
    [
      "-v",
      "error",
      "-xerror",
      "-threads",
      "1",
      "-i",
      "review.mp4",
      "-f",
      "null",
      "-",
    ],
    options,
  );
  return {
    bundledFiles: bundle.files,
    renderedMs,
    rendered: first.rendered.length,
    reused: next.skipped.length,
    audioPackets: Number(sound.nb_frames),
    packetsIdentical: true,
    duration: Number(picture.duration),
    decoded: true,
  };
}

const cwd = mkdtempSync(join(tmpdir(), "asdblend-outro-"));
try {
  writeFileSync(
    join(cwd, "legacy.py"),
    execFileSync("git", ["show", "v0.5.0:runtime.py"]),
  );
  writeFileSync(join(cwd, "jobs.json"), JSON.stringify({ jobs, proofs }));
  try {
    execFileSync(
      process.env.BLENDER || "blender",
      [
        "-b",
        "--factory-startup",
        "--disable-autoexec",
        "-t",
        "1",
        file,
        "--python-exit-code",
        "1",
        "-P",
        resolve("bench/outro.py"),
      ],
      { cwd, stdio: "pipe", maxBuffer: 16 * 1024 * 1024 },
    );
  } catch (e) {
    throw Error(String(e.stderr) + String(e.stdout).slice(-3000));
  }
  const result = JSON.parse(readFileSync(join(cwd, "report.json"), "utf8"));
  if (mix) result.delivery = deliver(cwd, mix);
  console.log(
    JSON.stringify({ ...result, unchanged: digest() === before }, null, 2),
  );
} finally {
  rmSync(cwd, { recursive: true, force: true });
  if (digest() !== before) throw Error("Source checksum changed");
}
