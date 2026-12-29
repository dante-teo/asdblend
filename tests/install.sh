#!/bin/sh
set -eu
root=$PWD
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
archive_dir="${ASDBLEND_ARCHIVE_DIR:-$root}"
ASDBLEND_ARCHIVE_DIR="$archive_dir" pnpm archive
version=$(node -p "require('./package.json').version")
package="$d/asdblend-$version"
tar -xzf "$archive_dir/asdblend-$version.tar.gz" -C "$d"
test -z "$(find "$package" \( -name __pycache__ -o -name '*.py[co]' \) -print)"
cd "$d"
cli="$package/dist/cli.js"
test "$("$cli" --version)" = "$version"
# A pure py source must still compile when no Blender library is installed.
mkdir compiler-only
cp -R "$package/dist" "$package/package.json" compiler-only/
printf 'py { assert 6 * 7 == 42 }\n' > pure.asdb
compiler-only/dist/cli.js compile pure.asdb -o pure.py
python3 -I pure.py
"$cli" check "$package/examples/study.asdb"
printf 'o=sphere()\npy { assert len(o.data.vertices) == 482 }\n' > demo.asdb
"$cli" run demo.asdb --threads 1 --output demo.blend
"$cli" profile demo.blend --json | grep -q '"hairFibers":0'
"$cli" api staticMeshes mobility | grep -q '^staticMeshes('
"$cli" inspect demo.blend --object Sphere --json | grep -q '"bounds"'
"$cli" exec "$package/examples/portrait.asdb" --start --preview tiny.png --size 32x32 --output live.blend --stop --json | grep -q '"built"'
test -s tiny.png
"$cli" inspect live.blend --components --json | grep -q '"hair"'
"$cli" api --search 'tapered hair locks' --json | grep -q '"name":"sweep"'
"$cli" exec "$package/examples/courier.asdb" --start --explain --output finch.blend --stop --json | grep -q '"diagnostics"'
"$cli" inspect finch.blend --object Finch --fields clips,bones --frame 8 --json | grep -q 'Platform walk'
test -f "$package/docs/procedural.md"
test -f "$package/docs/production.md"
"$cli" api --search 'native hair curves' --json | grep -q '"name":"hairCurves"'
"$cli" api --search 'wood grain' --json | grep -q '"name":"grainUV"'
"$cli" api preset disk ring ellipsoid | grep -q '^ring('
"$cli" api "$package/examples/chair.asdb" | grep -q '^chair(fabric,'
"$cli" bundle "$package/examples/studio.asdb" --output modular --json | grep -q '"files":4'
test -s modular/source/chair.asdb
test -s modular/source/office.asdb
mkdir revised
cp modular/source/studio.asdb modular/source/office.asdb revised/
sed 's/spokes:5/spokes:6/' modular/source/chair.asdb > revised/chair.asdb
"$cli" exec revised/studio.asdb --start --threads 1 --input modular/scene.blend --stop --json > revision.json
node -e 'const r=require("./revision.json"); const a=require("node:assert/strict"); a.deepEqual(r.built,["seats"]); a.deepEqual(r.kept,["desks","stage"])'
"$cli" run "$package/examples/chair.asdb" --threads 1 --output chair.blend
"$cli" inspect chair.blend --object Hub --json | grep -q '"type":"MESH"'
"$cli" run "$package/examples/office.asdb" --threads 1 --output desks.blend
"$cli" inspect desks.blend --object Pull --json | grep -q '"type":"CURVE"'
"$cli" run "$package/examples/workshop.asdb" --threads 1 --output compass.blend
"$cli" inspect compass.blend --scene Tall --camera --fields action,dataAction --json | grep -q '"slotUsers"'
"$cli" preview compass.blend --scenes Tall,Wide --scene-settings --frames 1,1.5 --size 36 -o dial.png --json | grep -q '"camera":"Oblique"'
test -s dial.png
"$cli" render compass.blend --output sequence --scene Wide --frames 1 --size 36 --samples 1 --json | grep -Fq '"rendered":[1]'
"$cli" render compass.blend --output sequence --scene Wide --frames 1:2 --size 36 --samples 1 --resume --json | grep -Fq '"skipped":[1]'
test -s sequence/0002.png
"$cli" handoff sequence --frames 1:2 --output edit.json --json | grep -q '"frames":2'
test -s edit.json
"$cli" compare compass.blend --scene Wide --frames 1,2 --size 36 --samples 1 --scene-settings --reference 'sequence/{frame:04d}.png' -o matched.png --json | grep -Fq '"reference"'
test -s matched.png
"$cli" run "$package/examples/dolly.asdb" --threads 1 --output dolly.blend
"$cli" api --search 'camera dolly' --json | grep -q '"name":"cameraPath"'
if command -v ffmpeg >/dev/null 2>&1 && ffmpeg -encoders 2>/dev/null | grep -q ' libx264 '; then
  "$cli" preview dolly.blend --movie --frames 1:3 --profile motion --size 36 -o dolly.mp4 --json | grep -q '"frames":3'
  test -s dolly.mp4
fi
"$cli" api --search 'cylindrical label' --json | grep -q '"name":"decal"'
"$cli" bundle "$package/examples/vanity.asdb" --include vanity-review.asdb --output studio --json | grep -q '"files":5'
"$cli" bundle studio --verify --json | grep -q '"verified":true'
test -s studio/source/seal.svg
"$cli" run studio/source/vanity-review.asdb --input studio/scene.blend --threads 1 | grep -q 'Peak focus error'
"$cli" inspect studio/scene.blend --object LUMA --frame 271 --json | grep -q '"type":"FONT"'
# Check the archive in both modes. Exercise the installed copy when available.
check_skill() (
  cd "$root/skills/asdblend"
  for file in SKILL.md references/*.md; do
    cmp "$file" "$1/$file"
  done
)
skill="$package/skills/asdblend"
check_skill "$skill"
if [ "${1:-}" != "--archive-only" ]; then
  pnpm dlx skills add "$root" --list
  pnpm dlx skills add "$root" --skill asdblend -a codex -y
  skill="$PWD/.agents/skills/asdblend"
  check_skill "$skill"
fi

mkdir skill-demo
cd skill-demo
node - "$skill/references/modules.md" <<'JS'
const fs = require("node:fs");
const blocks = [...fs.readFileSync(process.argv[2], "utf8").matchAll(/^```asdb\n([\s\S]*?)^```/gm)];
require("node:assert/strict").equal(blocks.length, 2);
["parts.asdb", "set.asdb"].forEach((file, i) => fs.writeFileSync(file, blocks[i][1]));
JS
"$cli" api parts.asdb --json > functions.json
node -e 'require("node:assert/strict").equal(require("./functions.json")[0].name, "shelf")'
"$cli" check set.asdb
"$cli" run set.asdb --threads 1 --output shelves.blend
"$cli" inspect shelves.blend --object Board --fields bounds --json > board.json
node -e 'const dims=require("./board.json").object.bounds.dimensions; require("node:assert/strict").deepEqual(dims.map(n=>Math.round(n*1000)),[900,320,20])'
"$cli" preview shelves.blend --size 96 --samples 1 -o shelves.png
test -s shelves.png
