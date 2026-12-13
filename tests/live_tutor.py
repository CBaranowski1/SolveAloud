"""Live SolveAloud smoke tests with a real llama.cpp server.

Run python3 tests/live_tutor.py --http [--server PATH] [--model PATH] for an
authenticated desktop science question using only Python's standard library.
For Quest CSV import (default) or --dashboard, install Playwright and Chromium
and restore app assets first. The normal
model must pass the production SHA-256 check. For development use an *explicit*
--test-model PATH to a different trusted local GGUF. No downloads, Quest,
personal readings or saved pairing codes are used. The Android adapter is simulated.
"""
import argparse
from contextlib import ExitStack, closing
from functools import partial
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import harness
import solvealoud_paths as paths
import start_tutor as tutor


CSV = (b"Vehicle,Distance (meters),Time (seconds)\r\n"
       b"Bicycle,36,9\r\n"
       b"Walk,12,6\r\n")
QUESTION = ("Using the bicycle row, calculate its average speed in meters per second. "
            "Give only the numerical speed and units in m/s, followed by the page number.")


def weights(opts):
    path = (Path(opts.test_model).expanduser() if opts.test_model else
            paths.model_path(ROOT, tutor.FILE, opts.model or paths.env("MODEL")))
    if not path.is_file():
        raise tutor.Problem("Missing local GGUF. Choose an existing --model file. No downloads were started.")
    if opts.test_model:
        if path.suffix.lower() != ".gguf":
            raise tutor.Problem("The test model must be a trusted local GGUF file.")
        with path.open("rb") as stream:
            if stream.read(4) != b"GGUF":
                raise tutor.Problem("Invalid test model header.")
        print("DEVELOPMENT TEST MODEL:", path.name, path.stat().st_size,
              "bytes. The configured Qwen4 model is not being validated.", flush=True)
    else:
        tutor.verify(path)
        print("Verified configured model:", tutor.MODEL, flush=True)
    return path.resolve()


def stop(proc):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def launch(stack, opts, path, *, desktop_key=None):
    exe = tutor.executable("llama-server.exe" if os.name == "nt" else "llama-server",
                           opts.server, [ROOT / "llama.cpp", ROOT], tutor.SERVER_HELP)
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("LLAMA_", "HF_TOKEN"))}
    if sys.platform.startswith("linux"):
        env["LD_LIBRARY_PATH"] = str(Path(exe).parent)
    help_text = tutor.inspect_server(exe, env)
    hw = tutor.hardware.detect()
    devices = tutor.command([exe, "--list-devices"], env) if "--list-devices" in help_text else ""
    tutor.hardware.choose(hw, devices, opts.backend)
    # The test uses separate ports from any normal SolveAloud session.
    with socket.socket() as probe:
        probe.bind((tutor.HOST, 0))
        port = probe.getsockname()[1]
    stack.enter_context(patch.object(tutor, "PORT", port))
    args = tutor.server_command(exe, path, help_text, hw, adaptive=True)
    if opts.http:
        # Single CPU slot, memory-mapped weights and no extra prompt cache.
        if "--cache-ram" in args:
            args[args.index("--cache-ram") + 1] = "0"
        if "--no-warmup" in help_text:
            args.append("--no-warmup")
    proc, engine_key = tutor.start_engine(args, env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    stack.callback(stop, proc)
    tutor.ready(proc, engine_key)
    code = str(10**11 + secrets.randbelow(9 * 10**11))
    bridge = harness.start_bridge(code, port=0, engine=port, engine_key=engine_key, desktop_key=desktop_key)
    stack.callback(bridge.shutdown)
    return code, bridge.server_port


def dashboard_api(server, endpoint, data=None, *, authenticated=True):
    headers = {"Origin": server.origin, "Content-Type": "application/json"}
    if authenticated:
        headers["Authorization"] = server.auth.decode("ascii")
    body = json.dumps(data).encode() if data is not None else None
    with closing(http.client.HTTPConnection(*server.server_address, timeout=420)) as client:
        client.request("GET" if body is None else "POST", "/api/" + endpoint, body, headers)
        with client.getresponse() as response:
            raw = response.read(1024 * 1024)
            if response.status != (200 if authenticated else 401):
                raise tutor.Problem(f"Unexpected dashboard HTTP status {response.status}.")
            if response.getheader("Cache-Control") != "no-store" or server.auth[7:] in raw:
                raise tutor.Problem("Dashboard response failed the privacy check.")
            return json.loads(raw)


def check_force(reply):
    """Grade the tutor's answer itself, never a number from the later audit."""
    header, _, text = reply["text"].partition("\n\n")
    draft, _, detail = text.rpartition("\n\nCross-check: ")
    if (reply.get("partial") is not False or header != "Qwen’s second pass agreed. No formal check."
            or not draft.strip() or not detail.strip()):
        raise tutor.Problem("Missing complete, reviewed answer.")
    plain = re.sub(r"\\(?:times|cdot)|[×·]", "*", draft.lower())
    plain = re.sub(r"\\(?:text|mathrm|mathbf|boxed|,|;|!|quad)|[{}$]", "", plain)
    forces = re.findall(r"(?<![\w.])([+\-−]?\d+(?:\.\d+)?)\s*(?:n|newtons?)\b", plain)
    if not forces or not all(re.fullmatch(r"\+?12(?:\.0+)?", value) for value in forces):
        raise tutor.Problem("The generated net force did not match 12 N.")
    if not re.search(r"(?:second|2nd) law|f\s*=\s*m\s*\*?\s*a|3\s*\*\s*4|mass.{0,60}acceleration", plain):
        raise tutor.Problem("The answer lacked a recognizable physical law or calculation.")


def run_http(opts):
    """Go through the authenticated dashboard and actual bridge with no local solver shortcut."""
    import dashboard_server
    path = weights(opts)
    with ExitStack() as stack:
        folder = stack.enter_context(TemporaryDirectory())
        stack.enter_context(patch.dict(os.environ, {"SOLVEALOUD_HOME": folder}))
        if harness.db_path().parent != Path(folder):
            raise tutor.Problem("Temporary archive isolation failed.")
        key = secrets.token_hex(24)
        _, bridge = launch(stack, opts, path, desktop_key=key)
        server = dashboard_server.Dashboard(bridge=bridge, key=key)
        Thread(target=server.serve_forever, daemon=True).start()
        stack.callback(server.shutdown)
        dashboard_api(server, "overview", authenticated=False)
        pages = ["The cart has a mass of 3 kg. Its measured acceleration is 4 meters per second squared."]
        book = dashboard_api(server, "create", {"title": "Physics lab", "source": "text", "pages": pages})
        print("Temporary archive and dashboard authentication checked. Asking the local tutor.", flush=True)
        start = time.monotonic()
        reply = dashboard_api(server, "chat", {
            "id": book["id"], "revision": book["revision"], "task": "ask",
            "question": ("Using only the cart measurements on this page, calculate the net force. "
                         "Answer briefly in one plain sentence with the numerical result in N "
                         "and the name of the law you used.")})
        check_force(reply)
        print("Generated and reviewed the expected 12 N answer in %.1f seconds." % (time.monotonic() - start))
        # Read back on a fresh SQLite connection. Only the source and event
        # metadata should persist for a question, never the private chat.
        with harness.database() as db:
            rows = db.execute("SELECT book,revision,origin,task,outcome,summary FROM study_event").fetchall()
        if (rows != [(book["id"], book["revision"], "desktop", "ask", "agreed", None)]
                or dashboard_api(server, "book/" + book["id"])["pages"] != pages):
            raise tutor.Problem("Wrong number, provenance or contents of stored study records.")
        dashboard_api(server, "delete", {"id": book["id"]})
        state = dashboard_api(server, "overview")
        if state["books"] or state["eventCount"]:
            raise tutor.Problem("Deleting the temporary reading left study records.")
        print("Passed live dashboard, bridge, model review, SQLite round trip and deletion.")


def run_dashboard(opts):
    """Verify one real generated summary survives refresh and remains rateable."""
    import dashboard_server
    import dashboard_store
    from playwright.sync_api import expect, sync_playwright
    path = weights(opts)
    with ExitStack() as stack:
        folder = stack.enter_context(TemporaryDirectory())
        stack.enter_context(patch.dict(os.environ, {"SOLVEALOUD_HOME": folder}))
        key = secrets.token_hex(24)
        _, bridge = launch(stack, opts, path, desktop_key=key)
        server = dashboard_server.Dashboard(bridge=bridge, key=key)
        Thread(target=server.serve_forever, daemon=True).start()
        stack.callback(server.shutdown)
        pw = stack.enter_context(sync_playwright())
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE"))
        stack.callback(browser.close)
        page = browser.new_page(viewport={"width": 1200, "height": 800})
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto(server.url)
        page.locator('#bar [data-action="capture"]').click()
        editor = page.locator("#captureModal")
        editor.locator('[data-lc="title"]').fill("Conservation of energy")
        editor.locator("textarea").fill("Energy can be transferred but cannot be created or destroyed.")
        editor.locator('[data-lc="add"]').click()
        editor.locator("textarea").fill("When a ball falls, gravitational potential energy becomes kinetic energy.")
        editor.locator('[data-lc="save"]').click()
        page.locator('[data-action="summarize"]').click()
        result = page.locator("#answerText")
        expect(result).to_be_visible(timeout=600000)
        summary = result.text_content()
        assert summary and "<think>" not in summary
        page.locator('[data-action="rate"][data-value="4"]').click()
        expect(page.locator(".stars .lit")).to_have_count(4)
        page.reload()
        expect(page.locator(".summaryCard")).to_contain_text("4/5")
        page.locator(".summaryCard").click()
        expect(result).to_have_text(summary, use_inner_text=False)
        overview = dashboard_store.overview()
        assert overview["eventCount"] == 1
        row = overview["events"][0]
        assert (row["origin"], row["task"], row["rating"]) == ("desktop", "summary", 4)
        saved = dashboard_store.book(row["book"])["summaries"][0]["text"]
        assert saved and overview['books'][0]['latestSummary'] == saved[:240]
        assert not errors, errors
        print("Desktop capture, model summary, rating and SQLite round trip passed.")


def run(opts):
    from integration_test import ADAPTER, Assets, Quest, serving
    from playwright.sync_api import sync_playwright
    path = weights(opts)
    with ExitStack() as stack:
        folder = stack.enter_context(TemporaryDirectory())
        stack.enter_context(patch.dict(os.environ, {"SOLVEALOUD_HOME": folder}))
        code, port = launch(stack, opts, path)
        assets = stack.enter_context(serving(partial(Assets, directory=ROOT / "app/src/main/assets")))
        quest = Quest(port, timeout=300)
        stack.callback(quest.close)
        pw = stack.enter_context(sync_playwright())
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE"))
        stack.callback(browser.close)
        page = browser.new_page(viewport={"width": 1200, "height": 800})
        page.set_default_timeout(10000)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.expose_function("beginRequest", quest.start)
        page.expose_function("nextDelta", quest.delta)
        page.add_init_script(ADAPTER)
        page.goto("http://127.0.0.1:%d/" % assets.server_port)
        page.wait_for_selector("#text h1")

        def until(expression, timeout=10):
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                if errors or any(status != 200 for status in quest.statuses):
                    raise AssertionError(("UI or HTTP error", errors, quest.statuses))
                if page.evaluate(expression):
                    return
                page.wait_for_timeout(50)
            raise AssertionError(("Timed out", expression, errors, quest.statuses))

        page.click("#add")
        with page.expect_file_chooser() as picker:
            page.click("#pick")
        picker.value.set_files({"name": "motion.csv", "mimeType": "text/csv", "buffer": CSV})
        until("doc.source === 'CSV' && doc.title === 'motion'")
        book = page.evaluate("({id:doc.id,pages:doc.pages})")
        assert len(book["pages"]) == 1
        lines = book["pages"][0].splitlines()
        assert json.loads(lines[2].split(" ", 2)[2]) == ["Bicycle", "36", "9"]
        assert json.loads(lines[3].split(" ", 2)[2]) == ["Walk", "12", "6"]
        page.click("#mode")
        page.fill("#pair", code)
        page.click("#apply")
        until("syncState === 'online'")
        assert harness.load(book["id"]) == book["pages"]
        print("Imported CSV in the reader and verified both rows in temporary SQLite.", flush=True)

        page.fill("#question", QUESTION)
        started = time.monotonic()
        page.click("#send")
        until("events.some(e => e.type === 'done')", timeout=360)
        elapsed = time.monotonic() - started
        assert quest.tasks == [("ask", book["id"], 1)] and not quest.open_streams
        chunks = page.evaluate("events.filter(e => e.type==='delta').map(e => e.text)")
        answer = page.evaluate("doc.chat.at(-1).a")
        assert chunks and "".join(chunks) == answer
        assert page.locator("#thread .reply").last.inner_text().strip()
        print("Received %d content chunks and [DONE] in %.2f s." % (len(chunks), elapsed))
        print("Model response:", ascii(answer[:360]))

        page.click("#library")
        page.fill("#find", "motion")
        page.get_by_label("Delete reading").click()
        page.click("#yes")
        until("events.some(e => e.type === 'synced' && e.text === 'Computer copy removed.')")
        assert not harness.load(book["id"])
        assert not errors, errors
        print("Verified deletion of the PC copy.")
        # Match the expected speed, not a page number or the tail of another quantity.
        normalized = re.sub(r"\\(?:text|mathrm|,|;|!|quad)|[{}$*]", "", answer.lower())
        if not re.search(r"(?<![\w.\-−])4(?:\.0+)?\s*(?:m\s*/\s*s|met(?:er|re)s? per second)\b", normalized):
            raise AssertionError("Model did not give the expected speed with units.")
        print("Passed the synthetic bicycle example with the expected answer of 4 m/s.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", default=paths.env("SERVER"), help="Local llama-server binary")
    parser.add_argument("--backend", choices=["auto", "cpu", "vulkan", "cuda", "metal"], default="auto")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--http", action="store_true", help="Ask and verify a live physics question through dashboard HTTP")
    mode.add_argument("--dashboard", action="store_true", help="Exercise the desktop UI instead of the Quest reader")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--model", help="Existing pinned Q4_K_M GGUF")
    group.add_argument("--test-model", help="Explicitly use a different trusted local GGUF for a smoke test")
    try:
        options = parser.parse_args()
        (run_http if options.http else run_dashboard if options.dashboard else run)(options)
    except (tutor.Problem, OSError, ValueError) as exc:
        sys.exit(str(exc))
