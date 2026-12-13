#!/usr/bin/env bash
# Linux developer build. Read BUILD.md for the required dependencies.
set -euo pipefail
cd "$(dirname "$0")"
build="$PWD/build"
s="$PWD/app/src/main"
sdk="${ANDROID_HOME:-$HOME/Android/Sdk}"
bt="${BUILD_TOOLS:-$sdk/build-tools/35.0.0}"
android="${PLATFORM_JAR:-$sdk/platforms/android-35/android.jar}"
mkdir -p "$build"
for input in vendor/ocr/eng.traineddata.gz vendor/pdf.min.mjs vendor/katex.min.js vendor/icons.js fallback.js; do
 if [[ ! -s "$s/assets/$input" ]]; then echo "Missing $input. Run python3 fetch_assets.py before building." >&2; exit 1; fi
done
if [[ ! -f "$android" || ! -f "$bt/aapt2" ]];then echo 'Check your Android SDK settings.' >&2; exit 1;fi
work=$(mktemp -d "$build/assemble.XXXXXX")
trap 'rm -rf "$work"' EXIT
cd "$work"
mkdir -p classes
"$bt/aapt2" compile --dir "$s/res" -o resources.zip
"$bt/aapt2" link -o unsigned.apk -I "$android" --manifest "$s/AndroidManifest.xml" -A "$s/assets" resources.zip
mapfile -t files < <(find "$s/java" -name '*.java')
if [[ -n "${ECJ_JAR:-}" ]];then
 java -jar "$ECJ_JAR" -8 -proc:none -classpath "$android" -d classes "${files[@]}"
else
 javac -encoding UTF-8 -source 8 -target 8 -proc:none -classpath "$android" -d classes "${files[@]}"
fi
(cd classes; zip -qr ../java.jar .)
"$bt/d8" --min-api 29 --release --lib "$android" --output . java.jar
zip -q unsigned.apk classes.dex
"$bt/zipalign" -f -P 16 4 unsigned.apk aligned.apk
key="${SOLVEALOUD_KEYSTORE:-$build/signing.p12}"
if [[ -z "${SOLVEALOUD_PASSWORD:-}" ]];then
 if [[ ! -e "$build/password" && ! -e "$key" ]];then
  (umask 077; openssl rand -hex 24 > "$build/password")
 fi
 export SOLVEALOUD_PASSWORD="$(cat "$build/password")"
fi
if [[ ! -e "$key" ]];then
 (umask 077; keytool -genkeypair -keystore "$key" -storetype PKCS12 -storepass:env SOLVEALOUD_PASSWORD \
 -alias solvealoud -dname "CN=SolveAloud Personal Build" -validity 9125 -keyalg RSA -keysize 3072)
fi
"$bt/apksigner" sign --ks "$key" --ks-pass env:SOLVEALOUD_PASSWORD --out "$build/SolveAloud-Quest.apk" aligned.apk
"$bt/apksigner" verify --verbose --print-certs "$build/SolveAloud-Quest.apk"
"$bt/zipalign" -c -P 16 4 "$build/SolveAloud-Quest.apk"
"$bt/aapt" dump badging "$build/SolveAloud-Quest.apk" | grep -E '^(package|sdkVersion|targetSdkVersion|native-code|launchable-activity)'
echo "Built $build/SolveAloud-Quest.apk"
