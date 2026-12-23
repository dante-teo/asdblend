#!/bin/sh
set -eu
root=$PWD
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
pnpm archive
version=$(node -p "require('./package.json').version")
tar -xzf "asdblend-$version.tar.gz" -C "$d"
cd "$d"
cli="$d/asdblend-$version/dist/cli.js"
test "$("$cli" --version)" = "$version"
"$cli" check "$root/examples/study.asdb"
printf 'o=sphere()\npy { assert len(o.data.vertices) == 482 }\n' > demo.asdb
"$cli" run demo.asdb --threads 1
if [ "${1:-}" = "--archive-only" ]; then exit 0; fi
pnpm dlx skills add "$root" --list
pnpm dlx skills add "$root" --skill asdblend -a codex -y
test -f .agents/skills/asdblend/SKILL.md
