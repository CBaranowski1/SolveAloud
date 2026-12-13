#!/bin/bash
# Also works with Bash on Linux when Android platform-tools are installed.
set -u
here="$(cd "$(dirname "$0")" && pwd -P)" || exit 1
apk="$here/SolveAloud-Quest.apk"
setup="https://developers.meta.com/vr/documentation/native/android/mobile-device-setup/"
download="https://developer.android.com/tools/releases/platform-tools/"
if [[ -t 0 && "${1:-}" != --check ]]; then trap 'read -r -p "Press Return to close. " unused || true' EXIT; fi
fail() { printf '%s\n' "$1" >&2; exit 1; }
connection_help() {
    printf '\n%s\n' 'Connect just one Quest 3 by USB with a data cable. Disconnect other Android USB devices.'
    printf '%s\n' 'In the Meta Horizon phone app, select your headset, then Headset Settings > Developer Mode.'
    printf '%s\n' 'Put on the headset and approve USB debugging for your own computer, then run this installer again.'
    printf 'Setup guide: %s\n' "$setup"
    exit 1
}
echo 'SolveAloud for Quest 3 | USB installation'
[[ -f "$apk" && -f "$here/SHA256SUMS.txt" ]] || fail "Extract the whole ZIP. Keep SolveAloud-Quest.apk and SHA256SUMS.txt next to this installer."
# Read only the named APK. Do not follow paths supplied by a checksum file.
if command -v sha256sum >/dev/null; then
    digest="$(sha256sum < "$apk")" || fail 'Could not calculate APK checksum.'
elif command -v shasum >/dev/null; then
    digest="$(shasum -a 256 < "$apk")" || fail 'Could not calculate APK checksum.'
else
    fail 'Install sha256sum or shasum to verify the Quest package.'
fi
IFS= read -r line < "$here/SHA256SUMS.txt" || [[ -n "$line" ]] || fail 'Missing APK checksum.'
[[ "${line%$'\r'}" == "${digest%% *}  SolveAloud-Quest.apk" ]] || fail 'The Quest package could not be verified. Get a fresh copy of the whole project.'
echo 'Quest package checksum matches.'
if [[ "${1:-}" == --check ]]; then exit 0; fi
adb="${SOLVEALOUD_ADB:-${LUMEN_ADB:-}}"
if [[ -z "$adb" ]]; then
    for candidate in "${ANDROID_HOME:-$HOME/Library/Android/sdk}/platform-tools/adb" \
                      "${ANDROID_SDK_ROOT:-$HOME/Library/Android/sdk}/platform-tools/adb" \
                      "$HOME/Library/Android/sdk/platform-tools/adb" "$here/platform-tools/adb" \
                      /opt/homebrew/bin/adb /usr/local/bin/adb "$(command -v adb || true)"; do
        if [[ -x "$candidate" && -f "$candidate" ]]; then adb="$candidate"; break; fi
    done
fi
if [[ -z "$adb" ]]; then
    printf 'Get Android SDK Platform-Tools from Google here:\n%s\n' "$download"
    echo 'Review the terms. Extract the download and move the platform-tools folder next to this installer.'
    if [[ -t 0 && "$(uname -s)" == Darwin ]]; then
        read -r -p 'Open the official download page? [y/N] ' answer
        case "${answer:-}" in y|Y) open "$download" ;; esac
        read -r -p 'Press Return when the folder is in place. ' unused
    fi
    adb="$here/platform-tools/adb"
fi
[[ -f "$adb" && -x "$adb" ]] || fail "Could not find adb. Place the extracted platform-tools folder next to this installer and try again."
echo 'Checking for one authorized USB headset...'
serial="$("$adb" -d get-serialno)" || connection_help
serial="${serial%$'\r'}"
[[ "$serial" =~ ^[a-zA-Z0-9]+$ && "$serial" != unknown ]] || connection_help
state="$("$adb" -s "$serial" get-state)" || connection_help
[[ "${state%$'\r'}" == device ]] || connection_help
model="$("$adb" -s "$serial" shell getprop ro.product.model)" || connection_help
product="$("$adb" -s "$serial" shell getprop ro.product.device)" || connection_help
case "${model%$'\r'}" in
    "Quest 3"|"Meta Quest 3"|"Oculus Quest 3"|"Quest_3") ;;
    *) [[ "${product%$'\r'}" == eureka ]] || fail 'The USB device was not identified as a Quest 3. Nothing installed.' ;;
esac
echo 'Installing SolveAloud on Quest 3. Your existing Lumen app and its data stay separate.'
result="$("$adb" -s "$serial" install -r "$apk")" && [[ "$result" == *Success* ]] || {
    printf '%s\n' "$result" >&2
    fail 'Installation failed. Check available space and the USB connection. If signatures differ, export your reading data before changing builds.'
}
echo 'SolveAloud installed. Opening it now...'
launch="$("$adb" -s "$serial" shell am start -W -n study.solvealoud.quest/.MainActivity)" && [[ "$launch" == *"Status: ok"* ]] || {
    printf '%s\n' "$launch" >&2
    fail 'SolveAloud is installed. Open it from Unknown Sources in the headset if the window did not appear.'
}
echo 'SolveAloud launched. Keep USB connected for computer tutoring.'
