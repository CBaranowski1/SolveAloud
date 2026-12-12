#!/bin/bash
# Used by Finder and terminal launchers. Preserve the caller's working directory.
set -u
for python in "$(command -v python3 || true)" /opt/homebrew/bin/python3 /usr/local/bin/python3; do
    if [[ -x "$python" ]] && "$python" -c 'import sys; sys.exit(sys.version_info < (3, 9))'; then
        "$python" "$@"
        status=$?
        if [[ -t 0 && ${1##*/} == desktop_setup.py && $(uname -s) == Darwin ]] || [[ -t 0 && $status != 0 ]]; then
            read -r -p 'Press Return to close. ' unused
        fi
        exit "$status"
    fi
done
echo 'Install Python 3.9 or newer with your package manager or from https://www.python.org/downloads/' >&2
if [[ -t 0 ]]; then read -r -p 'Press Return to close. ' unused; fi
exit 1
