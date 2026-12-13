# SolveAloud Glasses for Android phones

This optional developer app takes a single still photo from compatible Meta smart glasses. It runs on the **paired Android phone**. The Quest reader and Windows tutor run independently. The phone app never connects to the tutor server. You decide which photo to export and transfer.

For desktop capture, copy the exported JPEG to your computer and open it on the dashboard. The [camera and audio glasses guide](../docs/GLASSES-PORT.md) also covers other glasses, local speech and the optional SDK adapter.

## Prerequisites

- An Android 12 or newer phone, the Meta AI app, a compatible pair of glasses, Bluetooth and an internet connection for registration. Pair the glasses with Meta AI first. Enable **Developer Mode for glasses in Meta AI**. Quest Developer Mode is a separate setting.
- A computer with JDK 17, Gradle 8.14.1, Android SDK platform 36 and the Android build tools. Set `ANDROID_HOME` to the SDK folder. Use [Meta’s Android sample](https://github.com/meta/meta-wearables-dat-android/tree/main/samples/CameraAccess) as a reference for supported devices and build tools.
- Review the [Meta Wearables Developer Terms](https://wearables.developer.meta.com/terms) and [Acceptable Use Policy](https://wearables.developer.meta.com/acceptable-use-policy/) before using the SDK. The SDK is governed by Meta’s terms and fetched from Maven Central during a local build. No Meta SDK binaries, login details or production credentials are distributed here.

## Build a developer APK

Run from the `glasses` folder using [Gradle 8.14.1](https://gradle.org/releases/). This standalone project has no binary wrapper.

```sh
gradle --no-daemon testDebugUnitTest assembleDebug
```

Install the resulting debug APK under `build/outputs/apk/debug/` on the paired phone using Android Studio or the Android package installer. Verify the device before installing. Disconnect the phone from USB before using SolveAloud’s Quest installer or PC launcher.

The project pins Android Gradle Plugin 8.11.1, Kotlin 2.2.21 and Meta DAT 1.1.1. The manifest uses Meta’s zero placeholders for developer mode, a dedicated callback scheme and analytics opt-out. Release variants are disabled. A production integration needs its own Wearables Developer Center registration, app credentials, disclosure and review. See [Meta’s FAQ](https://developers.meta.com/wearables/faq/) and [Android SDK documentation](https://github.com/meta/meta-wearables-dat-android).

## Take a page photo

1. Tap **Connect with Meta AI**, grant Nearby Devices access, then tap Connect again if prompted. Complete the connection in Meta AI. A redirect alone cannot authorize a shot.
2. Tap **Allow glasses camera in Meta AI**. Return to the companion, look at a page you can photograph, and keep people and private information out of view.
3. Tap **Capture one page**. The app waits for the glasses and a live video frame, then requests a single still. **Stop camera** cancels the operation. Capture times out after 30 seconds. Leaving the foreground requests immediate cancellation. The app closes the camera session before preparing the still preview.
4. Inspect the preview. Choose **Discard preview** or **Save JPEG**. Use a local folder such as Downloads. A cloud-backed provider can upload the image. Save before rotating or closing the app because the preview is held in memory.
5. Copy the JPEG by USB file transfer to Windows. Disconnect the phone, connect one authorized Quest 3, then run [Send-Photo-to-Quest.cmd](../Send-Photo-to-Quest.cmd). In SolveAloud, open **Add reading → Open file → Downloads**, review the OCR and save the text.

## Privacy and limitations

The app redraws the image, corrects available HEIC orientation information, limits the long edge to 3,200 pixels and encodes a fresh JPEG. It does not carry over original EXIF or GPS tags. Visible content, filenames and file timestamps can still identify a person or place. Delete unwanted copies on the phone, PC and Quest. The Quest transfer uses shared Downloads.

There is no background recording, microphone request, phone camera request, automatic photo export or custom network listener. The SDK and Meta AI handle registration and device communications. The SDK analytics and crash-reporting opt-out does not make those services offline. Avoid saving images to a synced folder when local storage is required.

If registration fails, check Meta AI, the glasses firmware, the selected account, Bluetooth and glasses Developer Mode. If capture times out, stop other camera sessions and retry with the glasses powered on. The SDK automatically selects an eligible pair. If you own multiple pairs, keep only the intended pair connected.

## Verification

The source was checked with the Kotlin compiler against Meta DAT’s actual Android libraries. Local unit tests cover image bounds and downsampling. A [hosted Android build](https://github.com/CBaranowski1/SolveAloud/actions/runs/48992815565) passed its unit tests and assembled the debug APK with Gradle 8.14.1. Meta AI registration, Bluetooth, real image capture, orientation and provider-specific export require device validation. This build is for development and has no Meta production approval.
