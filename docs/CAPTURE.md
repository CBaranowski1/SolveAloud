# Bring a reading into the desktop vault

Open the dashboard on the computer that runs SolveAloud and start a new reading. You can import and correct pages without starting the tutor model.

## Pick an input

| Input | What to do |
| --- | --- |
| Camera or video glasses | Connect a camera that appears in the operating system’s camera list. Choose **Use camera**, grant browser permission and select the device. Frame the page and choose **Take photo**. |
| Glasses with a companion app | Export a still photo from the app to your computer. Drop it on the preview or choose **Import file**. JPEG, PNG and WebP work. Convert HEIC first. |
| A custom glasses adapter | Use the dashboard’s device port to send a JPEG, text or both. Check the received draft before saving it. A text transcript takes precedence when supplied. |
| Documents and data | Import PDF, TXT, Markdown, CSV or TSV. PDF pages keep their order. Scanned PDFs use the same English recognition engine as photos. Table imports show column names and quoted rows. |
| Text only | Type or paste into the page editor. Use **+ Page** to start another page. |

The camera selector lists devices the browser can use. Glasses that expose only audio through Bluetooth need a separate way to transfer photos. Choose the headset or glasses in the computer’s audio output settings for spoken replies. The camera preview never requests microphone access.

## Review and save

1. Enter a title and, optionally, a subject. Use the page arrows to review a multi-page import. To photograph another page, add a page before opening the camera again. **Retake** replaces the current camera page.
2. Hold the camera square to the page in even light. Rotate a sideways scan. Choose **Paper** for shaded pages or **Ink** to make lettering stand out, then **Read again**. A new scan can replace the current text, so finish these steps before editing.
3. Use the magnifier to view the photo at actual size and scroll through small print. Compare the text with the page. Check fractions, exponents, signs, units, table alignment and handwritten symbols carefully. OCR confidence estimates character recognition. It cannot tell whether a formula is mathematically correct. Describe diagrams in the text if you want the tutor to discuss them.
4. **Save to vault** saves the reviewed text. The option to keep photos in the vault is off by default and covers all photos in this reading. Saved copies are rotated, resized JPEGs without the original camera metadata. Contrast filters affect recognition only. PDF attachments and original document files are never included.

## Privacy and troubleshooting

- The desktop performs English text recognition with its bundled scanner. The camera starts on request. Taking a photo, stopping the preview or closing the editor releases the camera. If permission is denied, allow access in the system and browser settings or import a file instead.
- Closing the editor discards the unsaved draft. If a save fails, the draft stays open so you can correct it. A photo can still contain visible personal details after its metadata is removed.
- A photo can be up to 20 MiB before conversion. SolveAloud scales it to at most 2,400 pixels on its longer edge and about 3.8 million pixels. Vault attachments are limited to 1.5 MB each and 8 MB combined. Uncheck the photo option or split a large reading.
- Each reading can hold up to 4,000 pages and 2 million characters. For PDF import, use at most 40 MiB, 600 pages and 60 scanned pages per file. Split larger documents before import.
- If the scanner or PDF tools fail to start, restore the matching SolveAloud-Quest.apk from the same release. The desktop loads the local scanner and PDF assets from that file.

## Check the capture workflow

Run the following command from the repository with Python, Playwright, its Chromium browser and reportlab installed.

~~~sh
python3 tests/capture_test.py
~~~

Set CHROMIUM_EXECUTABLE to an existing Chromium executable to override the Playwright default. The test uses generated pages and a synthetic video track. It checks the local scanner, document decoders, permission handling and draft controls. For hardware acceptance, try a printed page on each target device, confirm the camera indicator turns off after capture, and inspect the saved text and optional photo in the vault.
