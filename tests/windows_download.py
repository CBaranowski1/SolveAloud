"""Run the standalone Windows download from a clean folder. Requires network access."""
from collections import deque
from contextlib import closing
import http.client
import json
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading


ROOT = Path(__file__).resolve().parents[1]
BAT = "SolveAloud.bat"
LINK = re.compile(rb"http://127\.0\.0\.1:(\d{1,5})/#([a-f0-9]{64})")


def diagnostics(output):
    """Keep short error messages, never the private URL, credentials or local paths."""
    lines = deque(maxlen=16)
    for raw in output:
        text = raw.decode("ascii", "replace").strip()
        if not text or re.search(r"(?i)://|127\.0\.0\.1|/#|[a-z]:[\\/]|\\\\|bearer|authorization|"
                                 r"token|password|credential|secret|cookie|api[_ -]?key|private link", text):
            continue
        text = re.sub(r"[a-zA-Z0-9_+/=-]{24,}", "[redacted]", text)
        lines.append("  launcher | " + ascii(text[:200]))
    return "\n".join(lines)


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def exercise_dashboard(port, token):
    # Never forward a session credential through a proxy or follow a redirect.
    def request(path, payload=None, *, auth=True, expected=200):
        headers = {"Authorization": "Bearer " + token} if auth else {}
        if payload is not None:
            headers.update({"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{port}"})
            payload = json.dumps(payload).encode()
        with closing(http.client.HTTPConnection("127.0.0.1", port, timeout=10)) as conn:
            conn.request("GET" if payload is None else "POST", path, payload, headers)
            with conn.getresponse() as response:
                require(response.status == expected, f"Dashboard returned HTTP {response.status}, expected {expected}")
                require(response.getheader("Cache-Control") == "no-store", "Private response was cacheable")
                data = response.read()
                require(token.encode() not in data, "Dashboard disclosed the session key")
                return data if path == "/" else json.loads(data)

    require(b'id="demo-note"' in request("/", auth=False), "Missing temporary demo notice")
    denial = request("/api/overview", auth=False, expected=401)
    require("error" in denial and "books" not in denial, "Unauthenticated request exposed readings")
    overview = request("/api/overview")
    books = overview["books"]
    require(len(books) == 5 and all("demo" in book["tags"] for book in books), "Expected five demo readings")
    require(not overview["tutor"], "Demo unexpectedly connected to an AI server")

    key = books[0]["id"]
    book = request("/api/book/" + key)
    excerpt = book["pages"][0].splitlines()[0] + " [p. 1]"
    require(request("/api/extract", {"id": key, "revision": book["revision"], "text": excerpt})["ok"],
            "Could not save an extract")
    require(request("/api/quiz", {"id": key, "correct": 2, "total": 3})["ok"], "Could not save practice")
    saved = request("/api/book/" + key)
    require(saved["summaryCount"] == book["summaryCount"] + 1 and saved["summaries"][0]["text"] == excerpt,
            "Saved extract did not survive reloading the reading")
    score = request("/api/overview")["events"][0]
    require((score["book"], score["task"], score["correct"], score["total"]) == (key, "score", 2, 3),
            "Saved practice score did not appear on the dashboard")


def launch(command, folder, env, *, demo=False, expected=0, marker=None):
    # A pipe reader keeps the Windows installer moving while we wait for the
    # private URL. Only sanitized diagnostics may reach the CI log.
    ready = queue.Queue()
    output = deque(maxlen=128)
    process = subprocess.Popen(command, cwd=folder, env=env, stdin=subprocess.PIPE if demo else subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    def read_output():
        try:
            for line in process.stdout:
                match = LINK.fullmatch(line.strip())
                if match:
                    ready.put((int(match[1]), match[2].decode("ascii")))
                else:
                    output.append(line)
        finally:
            ready.put(None)

    reader = threading.Thread(target=read_output, daemon=True)
    reader.start()
    try:
        if demo:
            try:
                endpoint = ready.get(timeout=480)
            except queue.Empty:
                raise AssertionError("Timed out installing the standalone demo") from None
            require(endpoint is not None, "Launcher exited before the demo opened")
            try:
                exercise_dashboard(*endpoint)
            finally:
                process.stdin.write(b"\r\n")
                process.stdin.flush()
                code = process.wait(timeout=30)
        else:
            code = process.wait(timeout=90)
        reader.join(timeout=5)
        require(not reader.is_alive(), "Launcher left a child process behind")
        require(code == expected, f"Launcher exited with {code}, expected {expected}")
        if marker:
            log = b"".join(output)
            require(marker in log, "Did not reach the expected verification step")
            # Setup also prints advice about a future optional model download.
            require(not re.search(rb"(?im)^\s*downloading\s", log), "Cached check attempted another download")
    except Exception:
        print(diagnostics(tuple(output)), file=sys.stderr, flush=True)
        raise
    finally:
        if process.poll() is None:
            # Terminating cmd alone would orphan PowerShell, Python or a download.
            kill = Path(os.environ["SystemRoot"]) / "System32" / "taskkill.exe"
            subprocess.run([str(kill), "/f", "/t", "/pid", str(process.pid)], timeout=15,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            process.wait(timeout=10)
        reader.join(timeout=5)
        if process.stdin:
            process.stdin.close()
        if not reader.is_alive():
            process.stdout.close()


def identity(path):
    info = path.stat()
    return info.st_ino, info.st_size, info.st_mtime_ns


def main():
    if os.name != "nt":
        raise SystemExit("This end-to-end test requires Windows and cmd.exe.")
    with tempfile.TemporaryDirectory(prefix="SA (test) ") as tmp:
        root = Path(tmp)
        downloads, local, personal, scratch = (root / name for name in ("Downloads", "Local App", "Vault", "Temp"))
        for directory in (downloads, local, personal, scratch):
            directory.mkdir()
        shutil.copyfile(ROOT / BAT, downloads / BAT)
        vault = personal / "readings.sqlite3"
        sentinel = b"Personal vault placeholder. Never open or replace."
        vault.write_bytes(sentinel)
        original = identity(vault)
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("SOLVEALOUD_", "LUMEN_"))}
        env.update(LOCALAPPDATA=str(local), SOLVEALOUD_HOME=str(personal), TMP=str(scratch), TEMP=str(scratch))
        cmd = [str(Path(os.environ["SystemRoot"]) / "System32" / "cmd.exe"), "/d", "/v:off", "/c", BAT]

        print("Installing from the standalone BAT and testing the temporary dashboard.", flush=True)
        launch([*cmd, "--demo-test"], downloads, env, demo=True)
        require(not list(scratch.glob("SolveAloud-demo-*")), "Demo vault was left behind")
        apps = [p for p in (local / "SolveAloud").glob("app-*") if p.is_dir()]
        require(len(apps) == 1, "Expected one isolated application installation")
        app = apps[0]
        menu = app / "scripts" / "desktop-menu.cmd"
        files = (menu, app / "python-embed/python.exe", app / "llama.cpp/llama-server.exe")
        installed = [identity(path) for path in files]

        print("Checking the cached desktop, tutor runtime and Quest package.", flush=True)
        launch([*cmd, "--check"], downloads, env,
               marker=b"SolveAloud desktop, tutor runtime and Quest package checks passed.")
        require(installed == [identity(path) for path in files], "The check replaced installed files")

        # Only exercise the real Desktop on a disposable GitHub-hosted machine.
        # Local test runs must never create files on a developer's desktop.
        if env.get("GITHUB_ACTIONS") == "true" and env.get("RUNNER_ENVIRONMENT") == "github-hosted":
            shell = Path(os.environ["SystemRoot"]) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
            desktop = subprocess.check_output([str(shell), "-NoProfile", "-NonInteractive", "-Command",
                                              "[Environment]::GetFolderPath('DesktopDirectory')"], text=True).strip()
            target = Path(desktop) / BAT
            require(target.is_absolute() and target.parent.is_dir() and not target.exists(), "Expected an empty test destination")
            print("Checking the default menu and desktop copy on the temporary Windows runner.")
            result = subprocess.run(cmd, input=b"Q", capture_output=True, timeout=45, cwd=downloads, env=env)
            require(result.returncode == 0 and b"Try a sample study session" in result.stdout, "Default menu failed")
            require(target.read_bytes() == (downloads / BAT).read_bytes(), "Desktop copy did not match the launcher")
            before = identity(target)
            result = subprocess.run(cmd, input=b"Q", capture_output=True, timeout=45, cwd=downloads, env=env)
            require(result.returncode == 0 and identity(target) == before, "Second launch overwrote the desktop file")

        # A launcher that actually executes the substituted menu will return 0.
        replacement = b"@echo off\r\nexit /b 0\r\n"
        menu.write_bytes(replacement)
        launch([*cmd, "--check"], downloads, env, expected=1, marker=b"SolveAloud integrity check failed")
        require(menu.read_bytes() == replacement, "Tampered installation was silently replaced")
        require(list(personal.iterdir()) == [vault] and identity(vault) == original and vault.read_bytes() == sentinel,
                "The standalone demo or verification altered the personal vault")
        print("Standalone demo, private study actions, cache reuse and tamper refusal passed.")


if __name__ == "__main__":
    main()
