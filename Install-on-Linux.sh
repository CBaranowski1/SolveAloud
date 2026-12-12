#!/bin/bash
# Reuse the USB device checks shared with macOS.
if [[ -z "${ANDROID_HOME:-}${ANDROID_SDK_ROOT:-}" && -x "$HOME/Android/Sdk/platform-tools/adb" ]]; then
    export ANDROID_HOME="$HOME/Android/Sdk"
fi
exec bash "$(dirname "$0")/Install-on-Mac.command" "$@"
