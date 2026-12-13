"""Run an eight-topic numerical screen on the verified, unmodified Lumen model."""
import argparse
from collections import Counter
import concurrent.futures
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import socket
import statistics
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
import start_tutor as tutor
import harness
import answer_review
import context_budget
import tutor_plan

BANK = HERE / "math_levels.json"
REPORT = Path(os.getenv("LUMEN_HOME") or Path.home() / "Lumen") / "math-report.json"
SYSTEM = ("You are a careful mathematics tutor. Solve this one problem independently. "
          "Use up to three short calculation steps, under 80 words. "
          "The answer is an integer. End with a separate line FINAL: followed by "
          "only the signed integer. Do not round, use LaTeX on the last line, or give units.")
ROUTE = "/v1/chat/completions"
PROTOCOL = "math-v2"
FINISH = {"returned":"stop", "unscorable":"stop", "cutoff":"length", "invalid":None,
          "interrupted":None, "unavailable":None}
RETRY = (" Write only the essential calculation. End with FINAL: followed by one signed integer "
         "on its own line. Do not include punctuation, units or LaTeX on that line.")


def questions():
    rows = json.loads(BANK.read_text(encoding="utf-8"))
    topics = list(dict.fromkeys(r["topic"] for r in rows))
    if (len(topics) != 8 or Counter(x["topic"] for x in rows) != Counter({t:4 for t in topics})
            or len({x["question"] for x in rows}) != 32
            or not all(type(x["expected"]) is int and x["solution"].strip() for x in rows)):
        raise ValueError("Invalid math screen")
    # Interleave topics so that a partial run gives broad coverage.
    return [r for group in zip(*[[x for x in rows if x["topic"] == t] for t in topics])
            for r in group]


def parse(answer):
    if not answer or not answer.strip():
        return None
    m = re.fullmatch(r"FINAL:\s*([+-]?\d{1,12})", answer.strip().splitlines()[-1].replace("−","-"))
    return int(m[1]) if m else None


def parse_direct(answer):
    m = re.fullmatch(r'\s*\{\s*"answer"\s*:\s*(-?(?:0|[1-9][0-9]{0,11}))\s*\}\s*', answer)
    return int(m[1]) if m else None


def payload(question, tokens, direct=False):
    if direct:
        return {"model": tutor.MODEL, "temperature": 0, "seed": 7413, "max_tokens": 16,
                "stream": True, "chat_template_kwargs":{"enable_thinking": False},
                "json_schema":{"type":"object", "properties":{"answer":{"type":"integer"}},
                               "required":["answer"], "additionalProperties":False},
                "messages":[{"role":"system","content":"Solve this problem. Return only a JSON object with one integer field named answer."},
                            {"role":"user","content":question}]}
    return {"model": tutor.MODEL, "temperature": 0, "seed": 7413, "max_tokens": tokens,
            "stream": True, "chat_template_kwargs":{"enable_thinking": False},
            "messages":[{"role":"system","content":SYSTEM},{"role":"user","content":question}]}


def adaptive_payload(question, key):
    data, plan = harness.prepare_turn({'lumen':{'task':'ask'},'messages':[{'role':'user','content':question}]})
    data['messages'][0]['content'] += (
        ' For this numerical check, give a concise worked solution, then finish with a separate '
        'line FINAL: followed only by the signed integer. No punctuation, units or LaTeX on that line.')
    data['messages'],data['max_tokens'] = context_budget.fit(
        data['messages'],data['max_tokens'],tutor.PORT,key,window=tutor_plan.CONTEXT)
    data.update(temperature=0,seed=7413)
    return data,plan


def _request(question, key, tokens, direct, adaptive, retry):
    if adaptive:
        request, plan = adaptive_payload(question, key)
    else:
        request, plan = payload(question, tokens, direct), {}
    if retry:
        # Never feed an earlier answer, a reference value, or grading feedback
        # into this fresh request. Only a missing submission triggers a retry.
        request["chat_template_kwargs"]["enable_thinking"] = False
        limit = request["max_tokens"]
        if direct:
            limit = 64
            hint = " Return just the JSON object, without other text."
        elif adaptive:
            limit = min(tutor_plan.BUDGETS[-1], max(4096, limit * 2))
            hint = RETRY
        else:
            limit = min(2048, max(768, limit * 2))
            hint = RETRY
        request["messages"][0]["content"] += hint
        messages, limit = context_budget.fit(request["messages"], limit, tutor.PORT, key,
                                             window=_window(adaptive, direct))
        if messages != request["messages"]:
            raise ValueError("The full question must fit the screen.")
        request["max_tokens"] = limit
    return request, plan


def _window(adaptive, direct):
    return tutor_plan.CONTEXT if adaptive else (1024 if direct else 4096)


def measure(question, key, tokens, direct, adaptive, retry):
    """One ungraded request. No answer keys, previous drafts or topic labels."""
    start = time.monotonic()
    try:
        request, plan = _request(question, key, tokens, direct, adaptive, retry)
    except (OSError, ValueError, http.client.HTTPException, tutor.Problem):
        # Keep the remaining items runnable even if a context cannot be fitted.
        plan = tutor_plan.plan("ask", question) if adaptive else {}
        return {"got":None, "finish":None, "status":"unavailable", "first_text_s":None,
                "limit":plan.get("limit", 16 if direct else tokens), "topics_loaded":plan.get("topics", []),
                "thinking":False, "total_s":round(time.monotonic() - start, 3), "response":""}
    thinking = request["chat_template_kwargs"]["enable_thinking"]
    first = finish = value = None
    answer = ""
    status = "unavailable"

    def first_token():
        nonlocal first
        if first is None and not thinking:
            first = round(time.monotonic() - start, 3)

    conn = http.client.HTTPConnection(tutor.HOST, tutor.PORT, timeout=1200 if direct or adaptive else 420)
    try:
        conn.request("POST", ROUTE, json.dumps(request),
                     {"Content-Type":"application/json", "Authorization":"Bearer " + key})
        with conn.getresponse() as response:
            if response.status == 200:
                # collect requires [DONE] and a valid finish, rejects multiple
                # answers and removes hidden reasoning before any text is stored.
                answer, partial = answer_review.collect(response, lambda: None, thinking=thinking,
                                                        on_text=first_token)
                finish = "length" if partial else "stop"
                if not partial:
                    value = (parse_direct if direct else parse)(answer)
                status = "cutoff" if partial else ("returned" if value is not None else "unscorable")
    except (OSError, http.client.HTTPException):
        status = "interrupted"
    except (ValueError, OverflowError, RecursionError):
        status = "invalid"
    finally:
        conn.close()
    return {"got":value, "finish":finish, "status":status,
            "first_text_s":first if value is not None else None,
            "limit":request["max_tokens"], "topics_loaded":plan.get("topics",[]),
            "thinking":thinking, "total_s":round(time.monotonic() - start, 3),
            "response":answer if value is not None else ""}


def summary(results):
    topics = {}
    for row in results:
        item = topics.setdefault(row["topic"], {"correct":0,"count":0,"incorrect":0,"truncated":0,"invalid":0})
        item["count"] += 1
        if row["got"] is None:
            bucket = "truncated" if row.get("finish") == "length" else "invalid"
        else:
            bucket = "correct" if row["correct"] else "incorrect"
        item[bucket] += 1
    return topics


def _digest(data):
    content = json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(content.encode()).hexdigest()


def _settings(args, indices, backend, cmd, version):
    # Hash generation code and template as well as fixed inference parameters.
    # Keep local paths, model requests, and bearer credentials out of the hash.
    files = [Path(__file__), tutor.CHAT_TEMPLATE, ROOT / "math_reference.py"]
    files.extend(Path(m.__file__) for m in (harness, tutor, tutor_plan, answer_review, context_budget))
    paths = {"--model", "--chat-template-file"}
    options = [option for i, option in enumerate(cmd) if i and cmd[i-1] not in paths]
    direct = getattr(args, "direct", False)
    mode = "integer only" if direct else ("adaptive tutor" if args.tokens is None else "short explanation")
    return {"protocol":PROTOCOL, "model":tutor.MODEL, "sha256":tutor.DIGEST, "quantization":"Q4_K_M",
            "question_sha256":hashlib.sha256(BANK.read_bytes()).hexdigest(),
            "runner_sha256":_digest([hashlib.sha256(p.read_bytes()).hexdigest() for p in files]),
            "runtime_sha256":_digest([version, options]),
            "parallel":args.parallel, "max_tokens":16 if direct else args.tokens,
            "backend":backend, "format":mode, "items":indices}


def _progress(indices, results):
    answered = {r["id"] for r in results if r["got"] is not None}
    pending = [i for i in indices if i not in answered]
    return {"topics":summary(results), "attempted":len(results), "answered":len(answered),
            "first_pass_correct":sum(1 for r in results if len(r["attempts"]) == 1 and r["correct"]),
            "unresolved":pending, "complete":not pending}


def _check(condition):
    if not condition:
        raise ValueError("Invalid math checkpoint. Keep the original file and start a new screen.")


def validate_report(data):
    """Recompute v2 score, coverage, identity and integrity before resuming or displaying.

    Checksums detect corruption or setting drift, not deliberately rewritten reports.
    Older formats have no retry log or stable identity and cannot be resumed.
    """
    try:
        _validate_report(data)
    except (KeyError, TypeError, AttributeError, IndexError, OverflowError, RecursionError) as exc:
        raise ValueError("Malformed math checkpoint.") from exc


def _validate_report(data):
    _check(data["protocol"] == PROTOCOL)
    _check(all(re.fullmatch("[0-9a-f]{64}", data[k]) for k in ("runtime_sha256", "runner_sha256")))
    _check(data["report_sha256"] == _digest({k:v for k,v in data.items() if k != "report_sha256"}))
    fields = ("model", "sha256", "quantization", "question_sha256", "runner_sha256", "runtime_sha256",
              "format", "parallel", "max_tokens", "items", "backend", "protocol")
    _check(data["settings_sha256"] == _digest({k:data[k] for k in fields}))
    _check(data["model"] == tutor.MODEL and data["sha256"] == tutor.DIGEST
           and data["quantization"] == "Q4_K_M"
           and data["question_sha256"] == hashlib.sha256(BANK.read_bytes()).hexdigest())
    bank, indices, results = questions(), data["items"], data["results"]
    _check(isinstance(indices, list) and indices and len(indices) == len(set(indices))
           and all(type(i) is int and 1 <= i <= len(bank) for i in indices))
    _check(isinstance(results, list) and len(results) <= len(indices))
    seen = set()
    mode, tokens = data["format"], data["max_tokens"]
    _check(data["backend"] in ("cpu", "cuda", "vulkan", "metal"))
    _check(type(data["parallel"]) is int and data["parallel"] in (1, 2, 4))
    if mode == "adaptive tutor":
        _check(tokens is None and data["parallel"] <= 2)
    else:
        _check(type(tokens) is int and ((mode == "integer only" and tokens == 16) or
                (mode == "short explanation" and tokens in (192, 384, 768, 1024))))
    parser = parse_direct if mode == "integer only" else parse
    for r in results:
        i = r["id"]
        _check(type(i) is int and i in indices and i not in seen)
        seen.add(i)
        desired = bank[i-1]
        _check(r["topic"] == desired["topic"] and type(r["expected"]) is int
               and r["expected"] == desired["expected"])
        value = r["got"]
        response = r["response"]
        _check(isinstance(response, str) and (
            (value is None and not response) or
            (type(value) is int and answer_review.visible(response) == response and parser(response) == value)))
        _check(type(r["limit"]) is int and (not tokens or (r["limit"] == tokens and not r["thinking"])))
        _check(isinstance(r["topics_loaded"], list) and all(isinstance(t, str) for t in r["topics_loaded"]))
        _check(type(r["total_s"]) in (int, float) and (r["first_text_s"] is None or
               (type(r["first_text_s"]) in (int, float) and 0 <= r["first_text_s"] <= r["total_s"])))
        _check(r["correct"] is (desired["expected"] == value))
        attempts = r["attempts"]
        _check(isinstance(attempts, list) and attempts)
        for entry in attempts:
            _check(type(entry["thinking"]) is bool and type(entry["limit"]) is int
                   and 0 < entry["limit"] <= tutor_plan.CONTEXT
                   and type(entry["total_s"]) in (int, float) and entry["total_s"] >= 0
                   and FINISH[entry["status"]] == entry["finish"])
        _check(all(a["status"] != "returned" for a in attempts[:-1]))
        _check(attempts[0]["limit"] == r["limit"] and attempts[0]["thinking"] is r["thinking"])
        _check(attempts[-1]["status"] == r["status"] and attempts[-1]["finish"] == r["finish"])
        _check((r["status"] == "returned") == (value is not None))
        _check(r["total_s"] == round(sum(a["total_s"] for a in attempts), 3))
    progress = _progress(indices, results)
    _check(_digest(progress) == _digest({k:data[k] for k in progress}))


def _resume(out, settings):
    if out.is_symlink() or not out.is_file() or out.stat().st_size > 4 * 1024 * 1024:
        raise ValueError("Choose an existing local v2 math checkpoint for --resume.")
    try:
        data = json.loads(out.read_text(encoding="utf-8"))
    except (ValueError, RecursionError) as exc:
        raise ValueError("Unreadable math checkpoint.") from exc
    if not isinstance(data, dict) or data.get("protocol") != PROTOCOL:
        raise ValueError("This older or unknown report cannot be resumed. Start a new run.")
    validate_report(data)
    if data["settings_sha256"] != _digest(settings):
        raise ValueError("Checkpoint identity changed. Use the same model, runtime and screen settings.")
    return {r["id"]:r for r in data["results"]}


def _save(out, settings, by_id):
    results = [by_id[i] for i in settings["items"] if i in by_id]
    report = dict(settings, results=results, settings_sha256=_digest(settings),
                  **_progress(settings["items"], results))
    report["report_sha256"] = _digest(report)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".lumen-math-") as tmp:
        staged = Path(tmp) / "checkpoint.json"
        with staged.open("x", encoding="utf-8") as handle:
            if os.name != "nt":
                os.fchmod(handle.fileno(), 0o600)
            json.dump(report, handle, allow_nan=False, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        staged.replace(out)
    return report


def _merge(i, row, result, previous):
    if "status" not in result:
        result["status"] = "returned" if result["got"] is not None else {
            "stop":"unscorable", "length":"cutoff", None:"invalid"}[result["finish"]]
    attempts = list(previous["attempts"]) if previous else []
    attempts.append({k:result[k] for k in ("status","finish","limit","thinking","total_s")})
    if previous:
        for field in ("limit","thinking","topics_loaded"):
            result[field] = previous[field]
        if result["first_text_s"] is not None:
            result["first_text_s"] = round(previous["total_s"] + result["first_text_s"], 3)
    result.update(id=i, topic=row["topic"], expected=row["expected"],
                  correct=result["got"] == row["expected"], attempts=attempts,
                  total_s=round(sum(a["total_s"] for a in attempts), 3))
    return result


def _screen(args, bank, settings, key, by_id, out):
    # Prioritize untouched items. An explicit resume adds a fresh bounded try
    # for previously unresolved items. A submitted integer is always final.
    adaptive = settings["format"] == "adaptive tutor"
    todo = [i for i in settings["items"] if i not in by_id]
    retries = [i for i in settings["items"] if i in by_id and by_id[i]["got"] is None]
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=args.parallel)
    jobs = {}
    try:
        direct = settings["format"] == "integer only"
        for batch, retry in ((todo, False), (retries, True)):
            jobs = {}
            for i in batch:
                future = pool.submit(measure, bank[i-1]["question"], key, args.tokens, direct, adaptive, retry)
                jobs[future] = i
            for future in concurrent.futures.as_completed(jobs):
                i = jobs[future]
                result = _merge(i, bank[i-1], future.result(), by_id.get(i))
                by_id[i] = result
                report = _save(out, settings, by_id)
                print("SCORE",json.dumps({k:v for k,v in result.items() if k != "response"}),flush=True)
                if not retry and result["got"] is None:
                    retries.append(i)
        return report
    finally:
        # The caller stops the server before waiting on outstanding HTTP reads.
        for job in jobs:
            job.cancel()
        pool.shutdown(wait=False)


def run(args):
    bank = questions()
    direct = getattr(args, "direct", False)
    adaptive = not direct and args.tokens is None
    if adaptive and args.parallel > 2:
        raise ValueError("Use one or two slots for the full adaptive context.")
    indices = getattr(args,"items",None) or list(range(1,len(bank)+1))
    if not all(type(i) is int and 1 <= i <= len(bank) for i in indices):
        raise ValueError("Unknown question ID.")
    if len(indices)!=len(set(indices)):
        raise ValueError("Each item can be requested only once.")
    out = Path(args.output)
    if out.is_symlink() or (out.exists() and not out.is_file()):
        raise ValueError("Select a regular local report file.")
    out.parent.mkdir(parents=True, exist_ok=True)
    model = Path(args.model or Path.home() / "Lumen" / "models" / tutor.FILE).expanduser()
    if model.is_dir():
        model = model / tutor.FILE
    if not args.model and not model.is_file():
        for d in (ROOT, ROOT / "models"):
            if (d / tutor.FILE).is_file():
                model = d / tutor.FILE
                break
    server = tutor.executable("llama-server.exe" if os.name == "nt" else "llama-server",
                              args.server, [ROOT / "llama.cpp"], tutor.SERVER_HELP)
    env = {k:v for k,v in os.environ.items() if not k.upper().startswith(("LLAMA_", "HF_TOKEN"))}
    help_text = tutor.inspect_server(server, env)
    version = tutor.command([server, "--version"], env)
    version = [s for s in version.splitlines() if "version:" in s.lower()]
    if Path(server).is_file():
        version.append(hashlib.sha256(Path(server).read_bytes()).hexdigest())
    hw = tutor.hardware.detect()
    backend = tutor.hardware.choose(hw, tutor.command([server,"--list-devices"],env), args.backend)
    cmd = tutor.server_command(server, model, help_text, hw, adaptive=adaptive)
    cmd[cmd.index("--parallel")+1] = str(args.parallel)
    cmd[cmd.index("--ctx-size")+1] = str(_window(adaptive,direct) * args.parallel)
    if "--cache-ram" in cmd:
        cmd[cmd.index("--cache-ram")+1] = "0"
    cmd += ["--no-warmup"]
    settings = _settings(args, indices, backend, cmd, version)
    by_id = _resume(out, settings) if getattr(args, "resume", False) else {}
    if len(by_id) == len(indices) and all(r["got"] is not None for r in by_id.values()):
        print("This checkpoint already has every answer. Omit --resume to start a new run.")
        return 0
    with socket.socket() as check:
        check.bind((tutor.HOST,tutor.PORT))
        tutor.get_model(model)
    print("Verified model. Loading for the math screen.", flush=True)
    proc, key = tutor.start_engine(cmd, env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        tutor.ready(proc,key)
        if not by_id:
            _save(out, settings, by_id)
        print("Warm-up complete. Scoring integer answers.", flush=True)
        report = _screen(args, bank, settings, key, by_id, out)
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
    for topic, s in report["topics"].items():
        print(f"{topic}  {s['correct']} correct, {s['incorrect']} wrong, "
              f"{s['truncated']} cut off, {s['invalid']} unscored")
    total = sum(int(r["correct"]) for r in report["results"])
    count = len(indices)
    print(f"Scorable answers {report['answered']}/{count}. Correct integers {total}/{count}.")
    print(f"Correct on first attempt {report['first_pass_correct']}/{count}.")
    print("Median total request time in seconds", statistics.median(r["total_s"] for r in report["results"]))
    print("Only final integers are graded. No proof scores are inferred.")
    print("Report saved to", out)
    if not report["complete"]:
        print("Unanswered IDs", report["unresolved"])
        print("Repeat the same command with --resume to retry only unanswered items.")
        return 2
    if out == REPORT:
        from dashboard_benchmarks import record_completed
        record_completed(out)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model",default=os.getenv("LUMEN_MODEL"))
    parser.add_argument("--server",default=os.getenv("LUMEN_SERVER"))
    parser.add_argument("--output",default=str(REPORT))
    parser.add_argument("--resume", action="store_true", help="Continue the same v2 screen with matching settings. Retains correct and wrong submissions.")
    parser.add_argument("--backend",choices=["auto","cpu","vulkan","cuda","metal"],default="auto")
    parser.add_argument("--parallel",type=int,choices=[1,2,4],default=1)
    parser.add_argument("--items",type=int,nargs="+",choices=range(1,33),help="Selected IDs from the interleaved screen")
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--direct",action="store_true",help="Test immediate integer responses without any explanation or reasoning tokens. Uses a JSON schema and a 16-token first attempt.")
    mode.add_argument("--tokens",type=int,choices=[192,384,768,1024],help="Set the first short-answer attempt budget. Default uses adaptive tutoring.")
    try:
        sys.exit(run(parser.parse_args()))
    except KeyboardInterrupt:
        print("\nStopped. If a checkpoint exists, use --resume with the same settings.")
        sys.exit(130)
    except (OSError, RuntimeError, ValueError, tutor.Problem, http.client.HTTPException,
            subprocess.TimeoutExpired) as e:
        sys.exit(f"Math screen stopped. {e}")
