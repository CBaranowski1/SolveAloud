"""USB photo bridge checks with simulated files and transport only."""
from pathlib import Path
from base64 import b64decode
import io
import subprocess
import sys
import tempfile
from unittest import TestCase
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import send_photo as bridge
import photo_clean as cleaner


# Tiny valid solid-color files generated with Pillow. No camera photos are used.
JPEG = b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/4QA+RXhpZgAATU0AKgAAAAgAAgEOAAIAAAAPAAAAJgESAAMAAAABAAYA"
    "AAAAAABQcml2YXRlRXhhbXBsZQAA/+EALWh0dHA6Ly9ucy5hZG9iZS5jb20veGFwLzEuMC8AUHJpdmF0ZUV4"
    "YW1wbGX/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0"
    "Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgNDRgyIRwhMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIy"
    "MjIyMjIyMjIyMjIyMjIyMjL/wAARCAAEAAUDASIAAhEBAxEB/8QAFQABAQAAAAAAAAAAAAAAAAAAAAT/xAAU"
    "EAEAAAAAAAAAAAAAAAAAAAAA/8QAFQEBAQAAAAAAAAAAAAAAAAAAAwb/xAAUEQEAAAAAAAAAAAAAAAAAAAAA"
    "/9oADAMBAAIRAxEAPwCcAacf/9k="
)
PNG = b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAUAAAAECAIAAADJUWIXAAAAE3RFWHR1c2VyAFByaXZhdGVFeGFtcGxlPQqO"
    "LgAAADZlWElmTU0AKgAAAAgAAgEOAAIAAAAPAAAAJgESAAMAAAABAAYAAAAAAABQcml2YXRlRXhhbXBsZQAA"
    "6Ej9rAAAABRJREFUeNpjdJxWwIAEmBhQASE+AFBDAU965At+AAAAAElFTkSuQmCC"
)
WEBP = b64decode(
    "UklGRpgAAABXRUJQVlA4WAoAAAAMAAAABAAAAwAAVlA4ICYAAABwAQCdASoFAAQAAUAmJaACdAF1AAD+3ExY"
    "t/8pX/xu/3ZcwgAAAEVYSUY2AAAATU0AKgAAAAgAAgEOAAIAAAAPAAAAJgESAAMAAAABAAYAAAAAAABQcml2"
    "YXRlRXhhbXBsZQAAWE1QIA4AAABQcml2YXRlRXhhbXBsZQ=="
)


class PhotoBridge(TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "lecture & notes.jpeg"
        self.path.write_bytes(JPEG)
        self.command = self.mock("send_photo.tutor.command")
        self.adb = self.mock("send_photo.find_adb", return_value="adb")
        self.printed = self.mock("builtins.print")
        self.answer = self.mock("builtins.input", return_value="yes")

    def mock(self, name, **kwargs):
        p = patch(name, **kwargs)
        self.addCleanup(p.stop)
        return p.start()

    def test_pin_authorized_usb_and_randomize_name(self):
        def run(args):
            if "push" in args:
                copy = Path(args[-2])
                self.assertNotEqual(copy, self.path)
                self.assertEqual(copy.read_bytes(), cleaner.jpeg(JPEG))
                self.assertNotIn(b"PrivateExample", copy.read_bytes())
                return "ok"
            return next(replies)
        replies = iter(["USB123", "device", "Quest 3"])
        self.command.side_effect = run
        bridge.main([str(self.path)])
        calls = [m.args[0] for m in self.command.call_args_list]
        self.assertEqual(calls[0], ["adb", "-d", "get-serialno"])
        self.assertEqual(calls[2], ["adb", "-s", "USB123", "shell", "getprop", "ro.product.model"])
        self.assertEqual(calls[3][:-2], ["adb", "-s", "USB123", "push"])
        self.assertFalse(Path(calls[3][-2]).exists())
        self.assertEqual(self.path.read_bytes(), JPEG)
        self.assertRegex(calls[3][-1], r"^/sdcard/Download/SolveAloud-[a-f0-9]{24}\.jpg$")
        self.assertIn("metadata", self.answer.call_args.args[0])
        self.assertTrue(self.path.exists())

    def test_decline_without_contacting_adb(self):
        for value in ("", "n", "unknown"):
            self.answer.return_value = value
            bridge.main([str(self.path)])
        self.adb.assert_not_called()
        self.command.assert_not_called()

    def test_picker_cancelled(self):
        self.mock("send_photo.pick_photo", return_value="")
        bridge.main([""])
        self.answer.assert_not_called()
        self.command.assert_not_called()

    def test_windows_picker_preserves_unicode(self):
        name = "C:/Pictures/Énergie (Δ).jpg"
        with patch.object(sys, "platform", "win32"), patch.dict(
                bridge.os.environ, {"SystemRoot": "C:/Windows"}), patch.object(
                subprocess, "run", return_value=subprocess.CompletedProcess(
                    [], 0, stdout=name.encode("utf-8"))) as run:
            self.assertEqual(bridge.pick_photo(), name)
            self.assertIn("-STA", run.call_args.args[0])
            self.assertIn("OpenFileDialog", run.call_args.args[0][-1])

    def test_reject_nonquest_offline_or_ambiguous_usb(self):
        for replies in (["unknown"], ["USB", "unauthorized"], ["USB", "device", "Phone", "other"]):
            self.command.side_effect = replies
            with self.assertRaises(bridge.tutor.Problem):
                bridge.main([str(self.path)])
        self.assertFalse(any("push" in m.args[0] for m in self.command.call_args_list))

    def test_matching_headers_only(self):
        for ext, header in [(".JPEG", b"\xff\xd8\xff"), (".png", b"\x89PNG\r\n\x1a\n"),
                            (".WEBP", b"RIFF1234WEBPVP8L")]:
            path = self.path.with_suffix(ext)
            path.write_bytes(header)
            self.assertEqual(bridge.photo_type(path), ".jpg" if ext == ".JPEG" else ext.lower())
        for data in (b"", b"%PDF-1.1", b"RIFF1234WEBPVP8L"):
            self.path.write_bytes(data)
            with self.assertRaises(bridge.tutor.Problem):
                bridge.main([str(self.path)])
        with self.path.open("wb") as out:
            out.truncate(bridge.MAX_BYTES + 1)
        for args in ([str(self.path)], ["one", "two"], [str(self.path.parent)]):
            with self.assertRaises(bridge.tutor.Problem):
                bridge.main(args)
        self.answer.assert_not_called()
        self.command.assert_not_called()

    def test_changed_selection_is_rejected(self):
        def replace(_):
            self.path.write_bytes(b"\xff\xd8\xffother")
            return "y"
        self.answer.side_effect = replace
        self.command.side_effect = ["USB", "device", "Quest 3"]
        with self.assertRaisesRegex(bridge.tutor.Problem, "changed"):
            bridge.main([str(self.path)])
        self.assertFalse(any("push" in m.args[0] for m in self.command.call_args_list))

    def test_transfer_error_does_not_log_source_path(self):
        self.command.side_effect = ["USB", "device", "Quest 3", bridge.tutor.Problem(str(self.path))]
        with self.assertRaisesRegex(bridge.tutor.Problem, "interrupted") as caught:
            bridge.main([str(self.path)])
        self.assertNotIn(str(self.path), str(caught.exception))
        self.assertFalse(Path(self.command.call_args.args[0][-2]).exists())

    def test_image_fixtures_strip_metadata_and_keep_valid_containers(self):
        for clean, data in ((cleaner.jpeg, JPEG), (cleaner.png, PNG), (cleaner.webp, WEBP)):
            with self.subTest(kind=clean.__name__):
                self.assertIn(b"PrivateExample", data)
                result = clean(data)
                self.assertNotIn(b"PrivateExample", result)
                self.assertEqual(clean(result), result)
                if clean is cleaner.webp:
                    self.assertEqual(int.from_bytes(result[4:8], "little"), len(result) - 8)
                    self.assertEqual(result[20], 0)
                for malformed in (data[:-1], data + b"tail", data[:14]):
                    with self.assertRaises(ValueError):
                        clean(malformed)

    def test_invalid_containers_stop_before_approval(self):
        for ext, data in ((".jpg", JPEG[:4] + b"\xff\xff" + JPEG[6:]),
                          (".png", PNG[:-1] + b"x"),
                          (".webp", WEBP[:16] + b"\xff" * 4 + WEBP[20:])):
            path = self.path.with_suffix(ext)
            path.write_bytes(data)
            with self.assertRaises(bridge.tutor.Problem):
                bridge.main([str(path)])
        self.answer.assert_not_called()
        self.command.assert_not_called()

    def test_decode_pixels_and_progressive_images_when_pillow_available(self):
        try:
            from PIL import Image, features
        except ImportError:
            self.skipTest("Install Pillow to test decoded image equality.")
        for kind in ("jpeg", "png", "webp"):
            if kind == "webp" and not features.check("webp"):
                continue
            for option in (True, False):
                source = io.BytesIO()
                image = Image.new("RGB" if kind == "jpeg" else "RGBA", (32, 16), "#4080a060")
                tags = image.getexif()
                tags[270] = "PrivateExample"
                tags[274] = 6
                image.save(source, format=kind, progressive=option, lossless=option,
                           exif=tags.tobytes(), xmp=b"PrivateExample")
                cleaned = getattr(cleaner, kind)(source.getvalue())
                self.assertNotIn(b"PrivateExample", cleaned)
                with Image.open(source) as original, Image.open(io.BytesIO(cleaned)) as result:
                    self.assertFalse(result.getexif())
                    self.assertEqual(original.convert("RGBA").tobytes(), result.convert("RGBA").tobytes())
