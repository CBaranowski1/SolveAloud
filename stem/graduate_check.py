"""Run Lumen on fixed exam questions. Keep visible work for independent grading."""
import argparse
import concurrent.futures
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
import context_budget
import harness
import start_tutor as tutor
import tutor_plan

BANK = HERE / "graduate_questions.json"
STYLE = (" Give one concise exam solution with the essential steps. Aim for 100 words. "
         "You may cite standard theorems. Avoid repeating the question.")


def bank():
    rows = json.loads(BANK.read_text(encoding="utf-8"))
    if len(rows) != 8 or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Unexpected graduate question set")
    if any(set(r) != {"id","batch","source","question"} or r["batch"] not in ("a","b")
           or not re.fullmatch("[HMX][1-6]", r["id"]) for r in rows):
        raise ValueError("Invalid question metadata")
    return rows


def prepare(row, key):
    # Withhold all labels, source names and grading criteria. No reading ID or history.
    turn = {"lumen": {"task": "ask"}, "messages": [
        {"role": "user", "content": row["question"] + STYLE}]}
    data, plan = harness.prepare_turn(turn)
    messages, limit = context_budget.fit(data["messages"], data["max_tokens"],
                                         tutor.PORT, key, window=tutor_plan.CONTEXT)
    if messages != data["messages"] or limit != plan["limit"]:
        raise ValueError("Benchmark must preserve the full question and response budget")
    data.update(temperature=0, seed=7413)
    return data, plan


def read_stream(lines, start):
    visible, first, finish, done, timings = [], None, None, False, {}
    for line in lines:
        if not line.startswith(b"data:"):
            continue
        chunk = line[5:].strip()
        if chunk == b"[DONE]":
            done = True
            break
        event = json.loads(chunk)
        if "error" in event:
            raise ValueError("Engine reported a failed generation")
        if isinstance(event.get("timings"), dict):
            for name in ("prompt_n","predicted_n","predicted_per_second"):
                n = event["timings"].get(name)
                if type(n) in (float, int) and 0 <= n < 1000000:
                    timings[name] = round(n, 3)
        for choice in event.get("choices", []):
            finish = choice.get("finish_reason") or finish
            text = (choice.get("delta") or {}).get("content")
            if text:
                if first is None and text.strip():
                    first = round(time.monotonic() - start, 3)
                visible.append(text)
    answer = "".join(visible).strip()
    if re.search(r"<\s*/?\s*(?:think|analysis|reasoning)\b|<\|(?:channel|im_start)", answer, re.I):
        return {"finish":"non_display_content", "answer":""}
    return {"finish":finish if done and finish else "interrupted", "first_s":first,
            "answer":answer, "timings":timings}


def measure(row, key):
    data, plan = prepare(row, key)
    meta = {"id":row["id"], "limit":plan["limit"], "topics":plan["topics"],
            "reasoning_enabled":data["chat_template_kwargs"]["enable_thinking"],
            "payload_sha256":hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()}
    conn = http.client.HTTPConnection(tutor.HOST, tutor.PORT, timeout=1200)
    start = time.monotonic()
    try:
        conn.request("POST", harness.ROUTE, json.dumps(data),
                     {"Authorization":"Bearer " + key, "Content-Type":"application/json"})
        with conn.getresponse() as reply:
            if reply.status != 200:
                raise ValueError("Bad model response")
            result = read_stream(reply, start)
    except (OSError, ValueError, http.client.HTTPException) as error:
        result = {"finish":"error", "error":type(error).__name__, "answer":""}
    finally:
        conn.close()
    return dict(meta, **result, elapsed_s=round(time.monotonic()-start,3))


def emit(result):
    # JSON-escaped ASCII only. Keep one line short, never interpret model text
    # as a workflow command, and never write model text to GITHUB_OUTPUT.
    safe = dict(result)
    answer = safe.pop("answer")
    print("LUMEN_RESULT", json.dumps(safe), flush=True)
    for index in range(0,len(answer),600):
        part = [result["id"], index, answer[index:index+600]]
        line = json.dumps(part, ensure_ascii=True).replace(":", r"\u003a").replace("#", r"\u0023")
        print("LUMEN_WORK", line, flush=True)


def run(args):
    rows = [r for r in bank() if args.batch in ("all",r["batch"])]
    if args.items:
        rows = [r for r in rows if r["id"] in args.items]
        if len(rows) != len(set(args.items)):
            raise ValueError("Requested item is outside this batch")
    slots = min(args.parallel,len(rows))
    model = Path(args.model).expanduser().resolve()
    server = tutor.executable("llama-server.exe" if os.name == "nt" else "llama-server",
                              args.server, [ROOT / "llama.cpp"], tutor.SERVER_HELP)
    env = {k:v for k,v in os.environ.items() if not k.upper().startswith(("LLAMA_","HF_TOKEN"))}
    help_text = tutor.inspect_server(server,env)
    hw = tutor.hardware.detect()
    backend = tutor.hardware.choose(hw,tutor.command([server,"--list-devices"],env),args.backend)
    with socket.socket() as check:
        check.bind((tutor.HOST,tutor.PORT))
        tutor.verify(model)
    cmd = tutor.server_command(server,model,help_text,hw,adaptive=True)
    for option,value in [("--parallel",slots),("--ctx-size",slots*tutor_plan.CONTEXT),("--cache-ram",0)]:
        if option in cmd:
            cmd[cmd.index(option)+1] = str(value)
    cmd.extend(["--no-warmup","--ctx-checkpoints","0","--reasoning-format","deepseek"])
    if args.low_memory:
        # Keep the GGUF file mapped and avoid a second copy of repacked weights.
        # Reduce the prompt microbatch, preserving the context and answer limits.
        cmd.extend(["--load-mode","mmap","--lazy-mode","on","--no-repack",
                    "--batch-size","512","--ubatch-size","128"])
    out = Path(args.output).expanduser()
    out.parent.mkdir(exist_ok=True,parents=True)
    report = {"model":tutor.MODEL,"sha256":tutor.DIGEST,"backend":backend,
              "bank_sha256":hashlib.sha256(BANK.read_bytes()).hexdigest(),
              "parallel":slots,"low_memory":args.low_memory,"items":[r["id"] for r in rows],"results":[]}
    print("Verified weights.", report["items"], flush=True)
    proc,key = tutor.start_engine(cmd,env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        tutor.ready(proc,key)
        start = time.monotonic()
        print("Lumen ready for graduate regression questions.",flush=True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=slots) as pool:
            jobs = [pool.submit(measure,row,key) for row in rows]
            for future in concurrent.futures.as_completed(jobs):
                result = future.result()
                report["results"].append(result)
                report["batch_s"] = round(time.monotonic()-start,3)
                tmp = out.with_suffix(".json.tmp")
                tmp.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
                tmp.replace(out)
                if args.log_visible:
                    emit(result)
                print("Recorded",result["id"],result["finish"],"batch seconds",report["batch_s"],flush=True)
        if any(r["finish"] != "stop" or not r["answer"] for r in report["results"]):
            raise ValueError("One or more responses incomplete. Review recorded results.")
        print("Generation completed. Mathematical correctness requires separate grading.")
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=12)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model",default=os.getenv("LUMEN_MODEL") or str(Path.home()/"Lumen"/"models"/tutor.FILE))
    parser.add_argument("--server",default=os.getenv("LUMEN_SERVER"))
    parser.add_argument("--batch",choices=["a","b","all"],default="all")
    parser.add_argument("--items",nargs="+",choices=[r["id"] for r in bank()])
    parser.add_argument("--parallel",type=int,choices=[1,2,4],default=1)
    parser.add_argument("--backend",choices=["auto","cpu","vulkan","cuda","metal"],default="auto")
    parser.add_argument("--output",default=str(Path.home()/"Lumen"/"graduate-report.json"))
    parser.add_argument("--low-memory",action="store_true",help="Use mapped weights, no repacking and a smaller prompt microbatch.")
    parser.add_argument("--log-visible",action="store_true",help="Log public test responses in addition to the local report.")
    try:
        run(parser.parse_args())
    except (tutor.Problem,ValueError,OSError) as e:
        sys.exit(f"Graduate test stopped. {e}")
