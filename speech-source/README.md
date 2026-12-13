# SolveAloud offline speech fallback

The headset normally uses Android speech output. The included English US voice works without an Android voice pack or network service. It sounds synthetic. Math symbols, unusual names and formulas can be mispronounced.

## Build and test

From this directory, run the following commands on a computer with Node.js, npm and a POSIX shell. The browser bundle uses esbuild 0.28.2. The first command retrieves that build tool through npm. Run `python3 ../fetch_assets.py` here first to restore the matching upstream speech inputs.

```sh
npx --yes --package=esbuild@0.28.2 sh build.sh
python3 -m pip install playwright
python3 -m playwright install chromium
python3 test_speech.py
```

To use an installed toolchain offline, set `ESBUILD` to the absolute path of the esbuild executable and run `sh build.sh`. If needed, set `CHROMIUM_EXECUTABLE` to the path of a compatible existing Chromium binary for the test.

The build writes `../app/src/main/assets/fallback.js`. Load it as a classic script in a same-origin WebView with permission for same-origin workers. The script is its own worker, so it must have a URL. It synthesizes one short passage ahead and plays decoded PCM with Web Audio. After 40 passages the app starts a fresh worker to avoid a file-system failure observed in longer reading sessions. Stop cancels playback without running either callback. The app releases idle audio resources after 30 seconds.

```js
window.Fallback.speak("The result is true.", 1, onEnd, onError);
window.Fallback.stop();
```

The rate ranges from 0.75 to 1.5. Errors are reported as plain strings. Stop any previous utterance before opening the microphone.

## Source and notices

The speech component is distributed under GNU General Public License version 3, without warranty. See COPYING.txt. Keep these sources and notices with the component.

- `fallback-entry.js` is the SolveAloud Web Audio adapter and worker code, December 2026.
- `mespeak-2.0.2-source.tar.gz` holds the matching upstream meSpeak files for the prebuilt APK. To unpack these offline, run `tar xzf mespeak-2.0.2-source.tar.gz` from this folder. The dependency fetcher also restores the same files.
- `mespeak/` contains the original JavaScript inputs, configuration and English US voice used by the build. The [meSpeak npm release 2.0.2](https://www.npmjs.com/package/mespeak/v/2.0.2) packages meSpeak 1.9.6 by Norbert Landsteiner (2011–2014) with a CommonJS wrapper by Mikola Lysenko. Only the voice used by the app is included. These source files are unchanged. See the included upstream README.md and source headers.
- `speak-js-1.45.04-source.tar.gz` contains the [speak.js upstream source](https://github.com/kripken/speak.js), including eSpeak 1.45.04 by Jonathan Duddington, the JavaScript port by Alon Zakai (Mozilla Foundation), dictionary sources, upstream authors, license and build information. It is provided for reference and modification of the underlying engine. To reproduce this app's browser bundle, use the specific JavaScript engine in `mespeak/src/ESpeak.js` and the build command above.
- The upstream source archive has SHA-256 `1b63b6ad84dec8bfed55bdd44f1f5b8652d8a2ce80a9f4cdba710773390bc358`.
