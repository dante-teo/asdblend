#!/bin/sh
set -eu
root=$PWD
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
archive_dir="${ASDBLEND_ARCHIVE_DIR:-$root}"
ASDBLEND_ARCHIVE_DIR="$archive_dir" pnpm archive
version=$(node -p "require('./package.json').version")
tar -xzf "$archive_dir/asdblend-$version.tar.gz" -C "$d"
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
if [ "${1:-}" = "--archive-only" ]; then exit 0; fi
pnpm dlx skills add "$root" --list
pnpm dlx skills add "$root" --skill asdblend -a codex -y
test -f .agents/skills/asdblend/SKILL.md
test -f .agents/skills/asdblend/references/live.md
cmp "$root/skills/asdblend/references/procedural.md" .agents/skills/asdblend/references/procedural.md
