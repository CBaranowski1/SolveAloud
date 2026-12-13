# Camera and audio glasses on the desktop

Pick the connection your glasses actually provide.

| What the computer sees | How to use SolveAloud |
| --- | --- |
| A camera in the browser's device list | Open desktop capture, select that camera, and take a still. No adapter needed. |
| Bluetooth or USB headphones | Select the glasses as the computer's sound output. Use the desktop reader or the adapter's optional speech. |
| A JPEG exported by the companion app | Transfer it locally and open it in desktop capture. The [Meta phone app](../glasses/README.md) follows this route. |
| A camera or transcription API in a vendor SDK | Connect your SDK callback to the [reference adapter](../examples/glasses_client.py) below. |

An audio connection alone does not expose the camera. When the vendor restricts camera access, use its approved SDK or export feature. The adapter does not install drivers, unlock hardware, or run the Quest app. It lets another device send a page for review and receive a spoken explanation through the same desktop tutor. Keep the computer awake during a session.

## Try it with a file

1. Open the desktop dashboard. Enable the glasses port and copy the temporary token. Use a trusted computer and close any other pairing session first.
2. From the project folder, run **one** of the examples below. Substitute your local file. Paste the token into the hidden prompt. It belongs in the prompt only, never in a command, URL, screenshot or commit.
3. Open the pending capture on the dashboard within five minutes. Review the photo and check recognized symbols, units and exponents. Edit the text before saving it. You can discard the draft instead.
4. Ask for an explanation with the local tutor running. Review the answer and choose to share it with the adapter. The adapter has no permission to trigger a lesson, save a reading or browse the vault.
5. Disable the port when done. This clears pending data and revokes the token. Closing the browser tab alone may leave the desktop server running. Stopping the server also closes the port.

**Windows** with the project Python launcher

~~~bat
.\scripts\run-python.cmd examples\glasses_client.py --image "page.jpg" --speak
~~~

**macOS or Linux** with Python 3.9 or newer

~~~sh
python3 examples/glasses_client.py --text-file "question.txt" --wait
~~~

The same options work on all three systems. Use a JPEG or a UTF-8 text file. With neither flag, the adapter sends the file and exits. Add `--wait` to print the answer, or `--speak` to print and read it aloud. The adapter waits up to 30 minutes. Ctrl+C stops the adapter. Disable the port separately to clear its queue.

Speech uses Windows `System.Speech`, macOS `say`, or Linux `espeak-ng` or `espeak` installed under `/usr/bin`. Choose your output device before invoking speech. Audio may play through speakers if the glasses disconnect. The terminal can retain printed replies. A native companion can use its own display and speech engine instead.

## Connect a vendor SDK

Get permission and preview the still before sending it. Orient the pixels upright and resize on the device if necessary. The bridge removes JPEG metadata, including orientation. It does not redact visible information or erase the source file. The vendor's own capture and transcription services may have different privacy settings.

The Python adapter accepts bytes directly. Run the waiting step on a worker thread in a GUI app.

~~~python
from getpass import getpass
from examples.glasses_client import Adapter

adapter = Adapter(getpass("Temporary glasses token: ").strip())

def send_approved_page(jpeg_bytes, speak):
    receipt = adapter.capture(title="Physics", jpeg=jpeg_bytes)
    answer = adapter.wait(receipt)
    speak(answer)  # Use your SDK's plain-text speech callback.
~~~

For a transcript use `adapter.capture(text=transcript)`. The port does not accept microphone streams. An adapter using its own timer can poll `adapter.answer(receipt)` every two seconds, receiving `None` until an answer is shared.

### Native HTTP protocol

The dashboard enables an IPv4 listener at `http://127.0.0.1:18933`. Keep it on loopback. Use a native HTTP client without proxies or redirects. Send a single fixed-length, uncompressed UTF-8 JSON body, a `Host` header matching `127.0.0.1:18933`, `Content-Type` `application/json`, and an `Authorization` header containing `Bearer` followed by a space and the temporary token. Browser-originated requests with `Origin` or `Sec-Fetch-Site` are rejected.

| POST path | Request | Successful response |
| --- | --- | --- |
| `/v1/capture` | `{"title":"Mechanics","text":"Why is acceleration negative?"}` | HTTP 201 and `{"id":"…"}` |
| `/v1/capture` | `{"image":"data:image/jpeg;base64,…"}` | HTTP 201 and `{"id":"…"}` |
| `/v1/answer` | `{"id":"…"}` | HTTP 200 and `{"status":"waiting"}` or `{"status":"ready","text":"…"}` |

- Send exactly one `text` or `image` field. A title is optional and limited to 120 characters on one line. The text limit is 50,000 characters. An 8-bit grayscale or RGB JPEG may contain up to 32 million pixels, 16,384 per side and 1,500,000 bytes before base64 encoding. The entire capture request must fit in 2,002,048 bytes.
- Keep the random 32-character receipt private alongside the token. Only the submitting adapter receives this receipt over HTTP. A new upload cannot overwrite a pending capture. HTTP 409 means the desktop user must first open the pending item or let it expire.
- Opening the next capture cancels the previous receipt. A reply expires 30 minutes after review begins. Delivery is single-use, including when the connection drops after collection. A missing, replaced, expired or spent receipt returns HTTP 404. Never automatically resend private content.
- HTTP 401 means the pairing is invalid. HTTP 403 means the request failed the local client checks. For HTTP 400, 413 or 415 check fields, lengths, encoding and image format. Keep the JSON receipt request within 256 bytes.

### Optional Android USB connection

A separate native Android companion can use a USB reverse tunnel with an authorized debugging device. Connect only the intended device, verify it in `adb devices`, and run the following from the computer. The `--no-rebind` flag protects another app's existing mapping.

~~~sh
adb -d reverse --no-rebind tcp:18933 tcp:18933
~~~

The adapter on that device calls the same loopback URL. Limit any required Android cleartext permission to the debug companion's loopback connection. Keep the token private from other apps on the device. Do not forward the dashboard, tutor or model ports. Disable pairing and remove only this mapping when finished.

~~~sh
adb -d reverse --remove tcp:18933
~~~

The included Meta phone app exports JPEG files. It does not implement this optional protocol. Use the reference Python adapter on the host or implement the native requests in a permitted companion.

## Verification

Run `python3 -m unittest discover -s tests -p 'test_glasses_port.py' -v` from the project root. These tests make real loopback requests with a synthetic JPEG and simulated camera, tutor and audio callbacks. They cover metadata removal, manual review, response isolation, expiry, revocation, malformed input and speech command handling. Actual camera SDK permissions, USB routing, OCR accuracy and audio playback require a check on the target hardware.
