#!/bin/bash
here="$(cd "$(dirname "$0")" && pwd -P)" || exit 1
exec bash "$here/scripts/run-python.sh" "$here/start_tutor.py" --desktop "$@"
