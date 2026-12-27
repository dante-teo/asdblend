#!/bin/sh
set -eu
name="asdblend-$(node -p "require('./package.json').version")"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir -p "$stage/$name/dist"
cp dist/cli.js dist/compiler.js dist/native.js dist/session.js dist/watch.js dist/api.js "$stage/$name/dist/"
cp -R LICENSE README.md package.json runtime.py inspection.py review.py delivery.py worker.py docs examples skills "$stage/$name/"
COPYFILE_DISABLE=1 tar -czf "${ASDBLEND_ARCHIVE_DIR:-.}/$name.tar.gz" \
  --exclude '__pycache__' --exclude '*.py[co]' -C "$stage" "$name"
