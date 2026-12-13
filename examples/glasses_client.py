"""Local camera SDK adapter example. Run with --help or import Adapter."""
import argparse
import base64
import getpass
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import warnings


class Adapter:
    """Use one instance per pairing. No proxies, redirects, credential files or LAN."""

    def __init__(self, token, port=18933):
        if not re.fullmatch(r"[a-zA-Z0-9_-]{32}", token):
            raise ValueError("Paste the current glasses token from the dashboard.")
        self._headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
        self._port = port

    def _post(self, path, payload):
        connection = http.client.HTTPConnection("127.0.0.1", self._port, timeout=10)
        try:
            connection.request("POST", path, json.dumps(payload, ensure_ascii=False).encode(), self._headers)
            response = connection.getresponse()
            if response.status not in (200, 201):
                message = {401: "Pair again on the dashboard.",
                           404: "The receipt expired or was replaced.",
                           409: "Review the pending capture first.",
                           413: "Reduce the capture size."}
                raise ValueError(message.get(response.status, "Check the capture format and pairing."))
            result = json.loads(response.read(600_001).decode("utf-8"))
            if not isinstance(result, dict):
                raise ValueError("Unexpected adapter response.")
            return result
        finally:
            connection.close()

    def capture(self, *, title="Glasses capture", text=None, jpeg=None):
        """Submit one user-approved still or locally transcribed question for desktop review."""
        if (text is None) == (jpeg is None):
            raise ValueError("Choose one JPEG or one transcript.")
        data = {"title": title}
        if jpeg is not None:
            if len(jpeg) > 1_500_000:
                raise ValueError("Resize the JPEG to 1,500,000 bytes or less.")
            data["image"] = "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii")
        else:
            data["text"] = text
        receipt = self._post("/v1/capture", data).get("id")
        if not isinstance(receipt, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{32}", receipt):
            raise ValueError("Invalid capture receipt.")
        return receipt

    def answer(self, receipt):
        """Returns None while waiting. Each shared answer can be collected once."""
        result = self._post("/v1/answer", {"id": receipt})
        if result == {"status": "waiting"}:
            return None
        text = result.get("text")
        if (result.get("status") != "ready" or not isinstance(text, str) or not 0 < len(text) <= 100_000
                or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff]", text)):
            raise ValueError("Invalid answer.")
        return text.replace("\r\n", "\n").replace("\r", "\n")

    def wait(self, receipt, timeout=1800):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            text = self.answer(receipt)
            if text is not None:
                return text
            time.sleep(2)
        raise TimeoutError("No answer was shared in time.")


def speak(text):
    """Read plain text through the computer's default audio output."""
    if sys.platform == "win32":
        shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        script = (
            "$ErrorActionPreference='Stop'; [Console]::InputEncoding=[Text.Encoding]::UTF8; "
            "Add-Type -AssemblyName System.Speech; "
            "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "try {$s.Speak([Console]::In.ReadToEnd())} finally {$s.Dispose()}"
        )
        command = [str(shell), "-NoProfile", "-NonInteractive", "-Command", script]
    elif sys.platform == "darwin":
        command = ["/usr/bin/say"]
    else:
        engine = next((p for p in ("/usr/bin/espeak-ng", "/usr/bin/espeak") if Path(p).is_file()), None)
        if not engine:
            raise ValueError("Install espeak-ng for local audio or omit --speak.")
        command = [engine, "--stdin"]
    # Keep model output out of shell commands, arguments and speech markup.
    subprocess.run(command, input=text.replace("[[", "[ [").encode("utf-8"), check=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Send one local capture to SolveAloud for review.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--image", type=Path, help="A JPEG no larger than 1,500,000 bytes")
    source.add_argument("--text-file", type=Path, help="A short UTF-8 passage or transcript")
    parser.add_argument("--wait", action="store_true", help="Wait for an explicitly shared answer")
    parser.add_argument("--speak", action="store_true", help="Wait and speak on the default audio device")
    args = parser.parse_args(argv)
    path = args.image or args.text_file
    if not path.is_file():
        raise ValueError("Select an existing file.")
    with path.open("rb") as stream:
        raw = stream.read(1_500_001)
    data = {"jpeg": raw} if args.image else {"text": raw.decode("utf-8-sig")}
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        token = getpass.getpass("Glasses token from SolveAloud (hidden): ").strip()
    client = Adapter(token)
    receipt = client.capture(**data)
    print("Sent for review. Open the pending capture on the SolveAloud dashboard.")
    if args.wait or args.speak:
        print("Waiting for you to share an answer from the dashboard. Ctrl+C stops waiting.")
        text = client.wait(receipt)
        print(text)
        if args.speak:
            speak(text)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("Stopped.")
    except (EOFError, getpass.GetPassWarning):
        sys.exit("Use an interactive terminal so the pairing token can be hidden.")
    except (OSError, ValueError, http.client.HTTPException, subprocess.CalledProcessError) as error:
        sys.exit(f"Glasses adapter stopped. {error}")
