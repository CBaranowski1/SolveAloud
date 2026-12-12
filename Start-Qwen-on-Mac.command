#!/bin/bash
here="$(cd "$(dirname "$0")" && pwd -P)" || exit 1
for python in /opt/homebrew/bin/python3 /usr/local/bin/python3 "$(command -v python3)"; do
    if [[ -x "$python" ]] && "$python" -c 'import sys;sys.exit(sys.version_info < (3,8))'; then
        "$python" "$here/start_tutor.py" "$@"
        status=$?
        if [[ "$status" -ne 0 && -t 0 ]]; then read -r -p 'Press Return to close. ' unused; fi
        exit "$status"
    fi
done
echo 'Install current Python 3 from https://www.python.org/downloads/macos/ and run again.'
if [[ -t 0 ]]; then read -r -p 'Press Return to close. ' unused; fi
exit 1
