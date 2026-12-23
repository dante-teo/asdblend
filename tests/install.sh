#!/bin/sh
set -eu
root=$PWD
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
pnpm pack --pack-destination "$d"
cd "$d"
echo '{"private":true}' >package.json
pnpm add ./asdblend-0.1.0.tgz
pnpm exec asdblend --version
pnpm exec asdblend check "$root/examples/study.asdb"
echo 'print(len(sphere().data.vertices))' > demo.asdb
pnpm exec asdblend run demo.asdb --threads 1
pnpm dlx skills add "$root" --list
pnpm dlx skills add "$root" --skill asdblend -a codex -y
test -f .agents/skills/asdblend/SKILL.md
