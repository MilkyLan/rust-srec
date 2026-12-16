#!/usr/bin/env bash
set -euo pipefail
dir=$(cd "$(dirname "$0")" && pwd)
cd "${1:?Pass the path to a clean upstream checkout}"
git diff --quiet && git diff --cached --quiet || { echo 'Upstream checkout has changes' >&2; exit 1; }
target=rust-srec/frontend/cdn-fallback
[[ -f rust-srec/frontend/Dockerfile && ! -e "$target" ]] || { echo 'Check upstream path and frontend build inputs' >&2; exit 1; }
patches=()
for number in {01..09}; do
  files=("$dir"/patches/"$number"-*.patch)
  [[ ${#files[@]} == 1 && -f ${files[0]} ]] || { echo "Expected one patch for $number" >&2; exit 1; }
  patches+=("${files[0]}")
done
for patch in "${patches[@]}"; do
  echo "Checking ${patch##*/}"
  git apply --check --index "$patch"
done
# Each path belongs to exactly one patch. Apply them as one transaction.
git apply --index "${patches[@]}"
git diff --cached --check
cp -R "$dir/frontend" "$target"
