#!/usr/bin/env python3
"""Local Qwen launcher for desktop or Quest 3 over USB. Use Python 3.9+ for desktop."""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request

ROOT = Path(__file__).resolve().parent
# Embedded Windows Python may have an isolated module search path.
sys.path.insert(0,str(ROOT))
import hardware
CHAT_TEMPLATE = ROOT / "model" / "lumen-chat.jinja"
MODEL = "OBLITERATUS/Qwen4-35B-A3B-OBLITERATED"
FILE = "Qwen4-35B-A3B-OBLITERATED-Q4_K_M.gguf"
COMMIT = "f0e908ccd78b6138c1282bf95c45c3750c72a148"
URL = "https://huggingface.co/{}/resolve/{}/gguf/{}".format(MODEL, COMMIT, FILE)
SIZE = 35521091808
DIGEST = "e5af2a09952a692de0b534f4bbc9569f5a60efb4cf0928aa0d745f43c01081fa"
HOST, PORT = "127.0.0.1", 18932
TUNNEL = "tcp:18931"
CHUNK = 4 * 1024 * 1024
SERVER_HELP = ("Get current llama.cpp with qwen4exp support from "
               "https://github.com/ggml-org/llama.cpp/releases/latest\n"
               "Keep llama-server and its libraries together in the llama.cpp folder "
               "beside this script, on PATH or supply --server PATH.")
USB_HELP = ("Connect just one Quest 3 by USB, enable Developer Mode and approve USB debugging. "
            "Run the Lumen installer first.\n"
            "https://developers.meta.com/vr/documentation/native/android/mobile-device-setup/")


class Problem(Exception):
    pass


def executable(name, selected, locations, hint):
    if selected:
        path = Path(selected).expanduser()
        options = [path / name if path.is_dir() else path]
    else:
        options = [directory / name for directory in locations]
        found = shutil.which(name)
        if found:
            options.append(Path(found))
    for option in options:
        if option.is_file() and os.access(str(option), os.X_OK):
            return str(option.resolve())
    raise Problem("Could not find {}. {}".format(name, hint))


def command(args, env=None):
    adb_mode = env is None
    if adb_mode:
        env = {k:v for k,v in os.environ.items() if not k.upper().startswith(
            ("ADB_SERVER_", "ANDROID_ADB_SERVER_", "ANDROID_SERIAL"))}
    result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, errors="replace", env=env, timeout=20)
    combined = (result.stdout + "\n" + result.stderr).strip()
    if result.returncode:
        raise Problem(combined[-700:] or "Command failed: " + args[0])
    # ADB may start its daemon on demand and print status to stderr.
    return result.stdout.strip() if adb_mode else combined


def inspect_server(server, env):
    try:
        version = command([server, "--version"], env)
        help_text = command([server, "--help"], env)
    except (Problem, OSError, subprocess.TimeoutExpired) as e:
        raise Problem("{}\n{}".format(e, SERVER_HELP)) from e
    if not all(flag in help_text for flag in ("--api-key", "--alias", "--n-gpu-layers", "--parallel")):
        raise Problem(SERVER_HELP)
    if not re.search(r"\bLLAMA_API_KEY\b", help_text):
        raise Problem("Server lacks LLAMA_API_KEY environment support. Use the pinned llama.cpp runtime.")
    print("Using", server, next((s for s in version.splitlines() if "version:" in s.lower()), ""))
    return help_text


def quest(adb):
    # -d fails when the USB target is ambiguous. Pin subsequent work to its serial.
    try:
        serial = command([adb, "-d", "get-serialno"])
        if not re.fullmatch(r"[A-Za-z0-9]+", serial) or serial.lower() == "unknown":
            raise Problem("No single USB headset found.")
        target = [adb, "-s", serial]
        if command(target + ["get-state"]) != "device":
            raise Problem("Headset offline or unauthorized.")
        model = command(target + ["shell", "getprop", "ro.product.model"])
        if model not in ("Quest 3", "Quest_3", "Meta Quest 3", "Oculus Quest 3"):
            if command(target + ["shell", "getprop", "ro.product.device"]) != "eureka":
                raise Problem("USB device is not a Quest 3.")
        return target
    except (Problem, subprocess.TimeoutExpired) as e:
        raise Problem("{}\n{}".format(e, USB_HELP)) from e


def progress(label, count):
    print("\r{}  {:5.1f}%   {:.2f}/{:.2f} GB".format(
        label, count * 100 / SIZE, count / 1e9, SIZE / 1e9), end="\n" if count == SIZE else "", flush=True)


def verify(path):
    if path.stat().st_size != SIZE:
        raise Problem("Wrong file size for {}. Select the exact Q4_K_M GGUF with --model.".format(path))
    digest = hashlib.sha256()
    update = 0
    with path.open("rb") as f:
        for block in iter(lambda: f.read(CHUNK), b""):
            digest.update(block)
            if time.monotonic() >= update or f.tell() == SIZE:
                progress("Checking SHA-256", f.tell())
                update = time.monotonic() + 1
    if digest.hexdigest() != DIGEST:
        raise Problem("Checksum mismatch. Lumen will not load {}. Move it aside and retry.".format(path))


def transfer(part):
    """Strict byte ranges prevent a reused partial download from corrupting the file."""
    offset = part.stat().st_size if part.exists() else 0
    req = urllib.request.Request(URL, headers={"Accept-Encoding": "identity", "User-Agent": "LumenTutor/1"})
    if offset:
        req.add_header("Range", "bytes={}-".format(offset))
    with urllib.request.urlopen(req, timeout=90) as response:
        if not response.geturl().lower().startswith("https://"):
            raise Problem("Download did not use HTTPS.")
        if response.status == 206:
            expected = "bytes {}-{}/{}".format(offset, SIZE - 1, SIZE)
            if response.headers.get("Content-Range") != expected:
                raise Problem("Unexpected download range. Keeping the partial file unchanged.")
        elif response.status != 200 or offset:
            raise Problem("Resume unavailable. Move the .part file aside before retrying from scratch.")
        length = response.headers.get("Content-Length")
        if length is not None and length != str(SIZE - offset):
            raise Problem("Unexpected download length. Keeping the partial file unchanged.")
        update = 0
        with part.open("ab" if part.exists() else "xb") as out:
            if out.tell() != offset:
                raise Problem("Partial file changed during download. Close other launchers and try again.")
            while offset < SIZE:
                data = response.read(min(CHUNK, SIZE - offset))
                if not data:
                    raise ConnectionError("The download stopped early.")
                out.write(data)
                offset += len(data)
                if time.monotonic() >= update or offset == SIZE:
                    progress("Downloading", offset)
                    update = time.monotonic() + 1


def get_model(path):
    if path.is_file():
        verify(path)
        return
    if path.exists() or path.is_symlink():
        raise Problem("Choose a writable file path for --model.")
    part = path.with_name(path.name + ".part")
    if part.is_symlink() or (part.exists() and not part.is_file()):
        raise Problem("Choose a new location for the partial model download.")
    count = part.stat().st_size if part.exists() else 0
    if count > SIZE:
        raise Problem("Unexpected partial file size. Move {} aside and retry.".format(part))
    if count < SIZE:
        print("Model source:", URL)
        print("Destination:", path)
        print("Remaining download: {:.2f} GB. Press Ctrl+C to pause. Run again to resume.".format((SIZE-count)/1e9))
        if input("Download the model from Hugging Face? [y/N] ").strip().lower() not in ("y", "yes"):
            raise Problem("Download canceled. Supply the exact GGUF with --model PATH to use an existing copy.")
        path.parent.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(path.parent).free < SIZE - count + 1024**3:
            raise Problem("Insufficient space. Free the remaining download size plus 1 GiB, or select another drive.")
        for attempt in range(4):
            try:
                transfer(part)
                break
            except (OSError, http.client.HTTPException) as e:
                if attempt == 3 or isinstance(e, PermissionError) or getattr(e, "errno", None) == 28:
                    raise Problem("Download interrupted. Check internet and disk space, then run again to resume. "
                                  "Details: {}".format(e)) from e
                print("\nNetwork interrupted. Retrying from the saved position...")
                time.sleep(2 ** (attempt + 1))
    verify(part)
    if path.exists():
        raise Problem("The target appeared during download. Keeping the verified .part file.")
    part.rename(path)


def request(path, key=None, data=None, timeout=4):
    # Direct loopback connections avoid corporate HTTP proxies.
    connection = http.client.HTTPConnection(HOST, PORT, timeout=timeout)
    try:
        headers = {"Content-Type": "application/json"}
        if key:
            headers["Authorization"] = "Bearer " + key
        connection.request("POST" if data else "GET", path, body=json.dumps(data) if data else None, headers=headers)
        res = connection.getresponse()
        return res.status, res.read(1024 * 1024)
    finally:
        connection.close()


def ready(proc, engine_key):
    deadline = time.monotonic() + 900
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise Problem("llama-server stopped. Check available memory and qwen4exp support.\n" + SERVER_HELP)
        try:
            status, _ = request("/health")
            if status == 200:
                break
        except (OSError, http.client.HTTPException):
            pass
        time.sleep(1)
    else:
        raise Problem("The model did not become ready within 15 minutes. Check memory and llama.cpp version.")
    route = "/v1/chat/completions"
    probe = {"model": MODEL, "messages": [{"role": "user", "content": "Say OK."}],
             "max_tokens": 1, "stream": False, "chat_template_kwargs": {"enable_thinking": False}}
    if request(route, data=probe)[0] not in (401, 403):
        raise Problem("Server authentication could not be verified. No USB connection opened.")
    status, body = request(route, engine_key, probe, timeout=180)
    if status != 200 or not json.loads(body).get("choices"):
        raise Problem("The local chat endpoint failed its test (HTTP {}). Update llama.cpp.".format(status))


def server_command(server, model, help_text, hw=None, adapter=None, deep=False, *, adaptive=False):
    args = [server, "--model", str(model), "--host", HOST, "--port", str(PORT),
            "--alias", MODEL, "--ctx-size", "16384", "--parallel", "1",
            "--n-gpu-layers", "auto"]
    if hw:
        args.extend(["--threads",str(hw["threads"]), "--threads-batch",str(min(16,hw["logical"]))])
        if hw.get("device"):
            args.extend(["--device",hw["device"]])
            if "--fit-target" in help_text:
                args.extend(["--fit","on","--fit-target","2048"])
        else:
            args[args.index("--n-gpu-layers")+1] = "0"
            if "--device " in help_text:
                args.extend(["--device","none"])
    if "--cache-ram " in help_text:
        args.extend(["--cache-ram", "2048"])
    if adapter:
        args.extend(["--lora",str(adapter)])
    if "--no-webui" in help_text:
        args.append("--no-webui")
    elif "--no-ui" in help_text:
        args.append("--no-ui")
    # The upstream template always opens a reasoning block. Lumen only
    # sends text roles and needs the request's enable_thinking flag to apply.
    if "--chat-template-file" in help_text and "--jinja" in help_text:
        if not CHAT_TEMPLATE.is_file():
            raise Problem("Restore model/lumen-chat.jinja from the Lumen project.")
        args.extend(["--jinja","--chat-template-file",str(CHAT_TEMPLATE)])
    if "--reasoning " in help_text:
        # The regular tutor selects thinking per request. Evaluation stays explicit.
        mode = "auto" if adaptive and "on|off|auto" in help_text else ("on" if deep else "off")
        args.extend(["--reasoning", mode])
        if (deep or adaptive) and "--reasoning-budget " in help_text:
            args.extend(["--reasoning-budget","1536" if adaptive else "768"])
    return args


def start_engine(args, env, **streams):
    """Launch a server checked by inspect_server. Never export credentials to ADB."""
    engine_key = secrets.token_hex(24)
    child_env = {k: v for k, v in env.items() if not k.upper().startswith("LLAMA_")}
    child_env["LLAMA_API_KEY"] = engine_key
    proc = subprocess.Popen(args, env=child_env, stdin=subprocess.DEVNULL, **streams)
    return proc, engine_key


def enter_to_stop(event):
    try:
        input()
        event.set()
    except (EOFError, OSError):
        pass


def run_session(adb, target, args, env, code, *, dashboard=False, open_browser=True):
    from harness import start_bridge
    bridge = view = None
    desktop = target is None
    connected = False
    print("Loading Qwen on this computer. The first warm-up can take several minutes.", flush=True)
    proc, engine_key = start_engine(args, env)
    try:
        ready(proc, engine_key)
        if dashboard or desktop:
            from dashboard_server import Dashboard
            desktop_key = secrets.token_hex(24)
            bridge = start_bridge(code, port=0 if desktop else 18931,
                                  engine_key=engine_key, desktop_key=desktop_key)
            view = Dashboard(bridge=bridge.server_port, key=desktop_key)
        else:
            bridge = start_bridge(code, engine_key=engine_key)
        if not desktop:
            if quest(adb) != target:
                raise Problem("The connected headset changed. Reconnect the original Quest 3 and restart.")
            try:
                command(target + ["reverse", "--no-rebind", TUNNEL, TUNNEL])
            except Problem as e:
                raise Problem("{}\nUSB port 18931 could not be reserved. Close other sessions and reconnect USB.".format(e)) from e
            connected = True
            print("\nQwen is ready. Keep this window open and the USB cable connected.")
            print("On Quest, open Lumen > Tutor settings > Computer via USB.")
            print("Enter this temporary code: " + code)
        if view:
            view.start(open_browser)
        print("Press Enter or Ctrl+C here to stop.", flush=True)
        stop = threading.Event()
        if sys.stdin.isatty():
            threading.Thread(target=enter_to_stop, args=(stop,), daemon=True).start()
        ticks = 0
        while not stop.wait(1):
            if proc.poll() is not None:
                raise Problem("The local model server stopped. Check available memory.")
            ticks += 1
            if not desktop and ticks % 10 == 0:
                try:
                    state = command(target + ["get-state"])
                except (Problem, OSError, subprocess.TimeoutExpired):
                    state = "disconnected"
                if state != "device":
                    raise Problem("USB disconnected. Reconnect your Quest and restart this launcher.")
    finally:
        if connected:
            try:
                command(target + ["reverse", "--remove", TUNNEL])
            except (Problem, OSError, subprocess.TimeoutExpired):
                print("Could not confirm USB cleanup. Disconnect and reconnect the USB cable.")
        if view is not None:
            if not desktop and not connected:
                view.server_close()
            else:
                view.shutdown()
        if bridge is not None:
            try:
                bridge.shutdown()
            except Exception:
                print("The local bridge did not close cleanly.")
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=12)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=os.getenv("LUMEN_MODEL"), help="Exact Q4_K_M GGUF file path or download destination")
    parser.add_argument("--server", default=os.getenv("LUMEN_SERVER"), help="Path to llama-server")
    parser.add_argument("--adb", default=os.getenv("LUMEN_ADB"), help="Path to Android platform-tools adb")
    parser.add_argument("--adapter", help="Path to a trusted GGUF LoRA adapter for this exact model")
    parser.add_argument("--backend", choices=["auto","vulkan","cuda","metal","cpu"], default="auto")
    parser.add_argument("--deep",action="store_true",help="Enable bounded reasoning on supported models")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--download-only", action="store_true", help="Fetch or verify the pinned model without a headset or inference runtime")
    modes.add_argument("--diagnose",action="store_true",help="Save local system and USB status without loading or downloading a model")
    modes.add_argument("--desktop", action="store_true", help="Use Qwen from this computer without a headset")
    parser.add_argument("--dashboard", action="store_true", help="Open the study dashboard alongside Quest USB")
    parser.add_argument("--no-open", action="store_true", help="Print a private dashboard link instead of opening it")
    opt = parser.parse_args()
    print(("Lumen | Qwen desktop\n" if opt.desktop else "Lumen | Qwen on your computer over USB\n") + MODEL)
    print("The model file is 35.52 GB (33.08 GiB). Allow extra memory for context, the OS and other apps.")
    print("Speed depends on hardware and GPU support. Use a private computer. A new code is generated each session.")
    suffix = ".exe" if os.name == "nt" else ""
    home = Path.home()
    candidates = [ROOT / FILE, ROOT / "models" / FILE, home / "Lumen" / "models" / FILE]
    path = Path(opt.model).expanduser() if opt.model else next((p for p in candidates if p.is_file()), candidates[-1])
    if path.is_dir():
        path = path / FILE
    if opt.download_only:
        get_model(path)
        print("Verified", path)
        return
    hw = hardware.detect()
    env = {k:v for k,v in os.environ.items() if not k.upper().startswith(("LLAMA_", "HF_TOKEN", "ADB_SERVER_",
                                                                          "ANDROID_ADB_SERVER_", "ANDROID_SERIAL"))}
    status = ["Lumen desktop diagnostics", "Python: {}.{}.{}".format(*sys.version_info[:3])]
    try:
        server = executable("llama-server" + suffix, opt.server, [
            ROOT / "llama.cpp", ROOT, Path("/opt/homebrew/bin"), Path("/usr/local/bin")], SERVER_HELP)
        help_text = inspect_server(server, env)
        status.append("llama-server: responds to version and help checks")
        devices = command([server,"--list-devices"],env) if "--list-devices" in help_text else ""
    except (Problem,OSError,subprocess.TimeoutExpired):
        if not opt.diagnose:
            raise
        status.append("llama-server: missing, incompatible or unable to enumerate devices")
        devices = ""
    try:
        backend = hardware.choose(hw,devices,opt.backend)
    except ValueError:
        if not opt.diagnose:
            raise
        status.append("Requested backend unavailable")
        backend = "cpu"
    status.extend(hardware.report(hw,backend))
    android = [ROOT / "platform-tools", home / "Library/Android/sdk/platform-tools",
               home / "AppData/Local/Android/Sdk/platform-tools", Path("/opt/homebrew/bin"), Path("/usr/local/bin")]
    android.extend(Path(os.environ[key]) / "platform-tools" for key in ("ANDROID_HOME", "ANDROID_SDK_ROOT") if os.getenv(key))
    android.append(home / "Android/Sdk/platform-tools")
    adb = target = None
    if not opt.desktop:
        try:
            adb = executable("adb" + suffix, opt.adb, android, "Install Google SDK Platform-Tools. "
                             "https://developer.android.com/tools/releases/platform-tools/")
            status.append("Android platform-tools: found")
            target = quest(adb)
            status.append("USB: one authorized Quest 3 detected")
        except (Problem,OSError,subprocess.TimeoutExpired):
            if not opt.diagnose:
                raise
            status.append("USB: check ADB, data cable, Developer Mode and debugging authorization")
    if opt.diagnose:
        folder = home / "Lumen"
        folder.mkdir(exist_ok=True)
        status.append("Model: " + ("expected size, checksum pending" if path.is_file() and path.stat().st_size==SIZE else "missing or unexpected size"))
        disk = next((d for d in path.parents if d.is_dir()),folder)
        status.append("Disk space on model drive: {:.1f} GiB available".format(shutil.disk_usage(disk).free/2**30))
        report = folder / "Lumen-hardware.txt"
        output = "\n".join(status)+"\n"
        print(output)
        report.write_text(output,encoding="utf-8")
        print("Local report saved to",report)
        return
    print("\n".join(status[1:]))
    adapter = None
    if opt.adapter:
        adapter = Path(opt.adapter).expanduser().resolve()
        if not adapter.is_file() or adapter.suffix.lower()!=".gguf" or "," in str(adapter):
            raise Problem("Select a single trusted .gguf adapter file.")
        with adapter.open("rb") as f:
            if f.read(4) != b"GGUF":
                raise Problem("Unrecognized adapter format.")
    # Reserve the loopback port throughout verification and download. No data is served.
    with socket.socket() as guard:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            guard.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            guard.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            guard.bind((HOST, PORT))
            guard.listen(1)
        except OSError as e:
            raise Problem("Local port 18932 is busy. Stop any earlier Lumen session first.") from e
        get_model(path)
    code = str(10**11 + secrets.randbelow(9 * 10**11))
    args = server_command(server, path.absolute(), help_text, hw, adapter, opt.deep, adaptive=True)
    run_session(adb, target, args, env, code, dashboard=opt.dashboard, open_browser=not opt.no_open)


def stop_signal(*_):
    raise KeyboardInterrupt


if __name__ == "__main__":
    for sig in (signal.SIGTERM, getattr(signal, "SIGHUP", None), getattr(signal, "SIGBREAK", None)):
        if sig is not None:
            signal.signal(sig, stop_signal)
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
    except (Problem, OSError, ValueError, EOFError, http.client.HTTPException, subprocess.TimeoutExpired) as e:
        sys.exit("\nLumen could not continue. " + str(e))
