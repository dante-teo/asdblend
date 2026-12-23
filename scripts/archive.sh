#!/bin/sh
set -eu
name="asdblend-$(node -p "require('./package.json').version")"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir -p "$stage/$name/dist"
cp dist/cli.js dist/compiler.js dist/native.js "$stage/$name/dist/"
cp -R LICENSE README.md package.json runtime.py docs examples skills "$stage/$name/"
COPYFILE_DISABLE=1 tar -czf "$name.tar.gz" -C "$stage" "$name"
