#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir -p dist "$stage/Jul-Transcripts"
out="$PWD/dist"
git archive HEAD | tar -x -C "$stage/Jul-Transcripts"
cp Jul-Transcripts.exe "$stage/Jul-Transcripts/"
cd "$stage/Jul-Transcripts"
find . -type f ! -name SHA256SUMS.txt -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS.txt
sha256sum -c SHA256SUMS.txt --quiet
cd ..
name=Jul-Transcripts-Windows-x64.zip
python -m zipfile -c "$name" Jul-Transcripts
sha256sum "$name" > "$name.sha256"
mv "$name" "$name.sha256" "$out/"
