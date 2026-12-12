#!/bin/sh
set -eu
cd "$(dirname "$0")"
"${ESBUILD:-esbuild}" fallback-entry.js --bundle --platform=browser --format=iife --target=chrome90 --minify --legal-comments=inline --outfile=../app/src/main/assets/fallback.js
