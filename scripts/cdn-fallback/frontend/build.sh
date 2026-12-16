#!/bin/sh
set -eu
pnpm run extract
node cdn-fallback/merge.mjs
pnpm run compile
# The TanStack Start plugin regenerates routeTree.gen.ts during the Vite build.
pnpm run build
