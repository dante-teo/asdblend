#!/bin/sh
set -eu
root=$PWD
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
archive_dir="${ASDBLEND_ARCHIVE_DIR:-$root}"
ASDBLEND_ARCHIVE_DIR="$archive_dir" pnpm archive
version=$(node -p "require('./package.json').version")
tar -xzf "$archive_dir/asdblend-$version.tar.gz" -C "$d"
test -z "$(find "$d/asdblend-$version" \( -name __pycache__ -o -name '*.py[co]' \) -print)"
cd "$d"
cli="$d/asdblend-$version/dist/cli.js"
test "$("$cli" --version)" = "$version"
# A pure py source must still compile when no Blender library is installed.
mkdir compiler-only
cp -R "asdblend-$version/dist" "asdblend-$version/package.json" compiler-only/
printf 'py { assert 6 * 7 == 42 }\n' > pure.asdb
compiler-only/dist/cli.js compile pure.asdb -o pure.py
python3 -I pure.py
"$cli" check "$root/examples/study.asdb"
printf 'o=sphere()\npy { assert len(o.data.vertices) == 482 }\n' > demo.asdb
"$cli" run demo.asdb --threads 1 --output demo.blend
"$cli" inspect demo.blend --object Sphere --json | grep -q '"bounds"'
"$cli" exec "$d/asdblend-$version/examples/portrait.asdb" --start --preview tiny.png --size 32x32 --output live.blend --stop --json | grep -q '"built"'
test -s tiny.png
"$cli" inspect live.blend --components --json | grep -q '"hair"'
"$cli" api --search 'tapered hair locks' --json | grep -q '"name":"sweep"'
"$cli" exec "$d/asdblend-$version/examples/courier.asdb" --start --explain --output finch.blend --stop --json | grep -q '"diagnostics"'
"$cli" inspect finch.blend --object Finch --fields clips,bones --frame 8 --json | grep -q 'Platform walk'
test -f "$d/asdblend-$version/docs/procedural.md"
test -f "$d/asdblend-$version/docs/production.md"
"$cli" api --search 'native hair curves' --json | grep -q '"name":"hairCurves"'
"$cli" run "$d/asdblend-$version/examples/workshop.asdb" --threads 1 --output compass.blend
"$cli" inspect compass.blend --scene Tall --camera --fields action,dataAction --json | grep -q '"slotUsers"'
"$cli" preview compass.blend --scenes Tall,Wide --scene-settings --frames 1,1.5 --size 36 -o dial.png --json | grep -q '"camera":"Oblique"'
test -s dial.png
"$cli" render compass.blend --output sequence --scene Wide --frames 1 --size 36 --samples 1 --json | grep -Fq '"rendered":[1]'
"$cli" render compass.blend --output sequence --scene Wide --frames 1:2 --size 36 --samples 1 --resume --json | grep -Fq '"skipped":[1]'
test -s sequence/0002.png
"$cli" compare compass.blend --scene Wide --frames 1,2 --size 36 --samples 1 --scene-settings --reference 'sequence/{frame:04d}.png' -o matched.png --json | grep -Fq '"reference"'
test -s matched.png
if [ "${1:-}" = "--archive-only" ]; then exit 0; fi
pnpm dlx skills add "$root" --list
pnpm dlx skills add "$root" --skill asdblend -a codex -y
test -f .agents/skills/asdblend/SKILL.md
test -f .agents/skills/asdblend/references/live.md
cmp "$root/skills/asdblend/references/procedural.md" .agents/skills/asdblend/references/procedural.md
cmp "$root/skills/asdblend/references/production.md" .agents/skills/asdblend/references/production.md
