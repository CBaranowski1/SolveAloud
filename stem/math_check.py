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


def measure(index, row, key, tokens, direct=False, adaptive=False):
    conn = http.client.HTTPConnection(tutor.HOST, tutor.PORT, timeout=1200 if direct or adaptive else 420)
    start = time.monotonic()
    first, finish, answer = None, None, ""
    separated = False
    try:
        if adaptive:
            request, plan = adaptive_payload(row["question"],key)
        else:
            request, plan = payload(row["question"], tokens, direct), {}
        conn.request("POST", ROUTE, json.dumps(request),
                     {"Content-Type":"application/json", "Authorization":"Bearer " + key})
        r = conn.getresponse()
        if r.status != 200:
            raise RuntimeError("Model HTTP status " + str(r.status))
        for line in r:
            if not line.startswith(b"data:"):
                continue
            data = line[5:].strip()
            if data == b"[DONE]":
                break
            choices = json.loads(data).get("choices", [])
            if not choices:
                continue
            part = choices[0]
            finish = part.get("finish_reason") or finish
            delta = part.get("delta",{})
            separated = separated or bool(delta.get("reasoning_content"))
            answer += delta.get("content") or ""
            if first is None and answer.strip():
                first = round(time.monotonic()-start, 3)
    finally:
        conn.close()
    seconds = round(time.monotonic()-start, 3)
    thinking = request["chat_template_kwargs"]["enable_thinking"]
    try:
        answer = answer_review.visible(answer,thinking,separated)
    except ValueError:
        answer = ""
    if thinking and not separated:
        first = None  # Timing of a hidden prefix is not a visible response time.
    if direct:
        value = parse_direct(answer) if finish == "stop" else None
    else:
        value = parse(answer) if finish == "stop" else None
    return {"id":index+1, "topic":row["topic"], "got":value, "expected":row["expected"],
            "correct":value == row["expected"], "finish":finish, "first_text_s":first,
            "limit":request["max_tokens"], "topics_loaded":plan.get("topics",[]),
            "thinking":request["chat_template_kwargs"]["enable_thinking"],
            "total_s":seconds, "response":answer}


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


def run(args):
    rows = questions()
    direct = getattr(args,"direct",False)
    adaptive = not direct and args.tokens is None
    slots = args.parallel
    if adaptive and slots > 2:
        raise ValueError("Use one or two slots for the full adaptive context.")
    indices = getattr(args,"items",None) or list(range(1,len(rows)+1))
    if len(indices)!=len(set(indices)):
        raise ValueError("Each item can be requested only once.")
    picked = [(i-1,rows[i-1]) for i in indices]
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
    hw = tutor.hardware.detect()
    backend = tutor.hardware.choose(hw, tutor.command([server,"--list-devices"],env), args.backend)
    with socket.socket() as check:
        check.bind((tutor.HOST,tutor.PORT))
        tutor.get_model(model)
    cmd = tutor.server_command(server, model, help_text, hw, adaptive=adaptive)
    cmd[cmd.index("--parallel")+1] = str(args.parallel)
    cmd[cmd.index("--ctx-size")+1] = str((tutor_plan.CONTEXT if adaptive else (512 if direct else 1536)) * args.parallel)
    if "--cache-ram" in cmd:
        cmd[cmd.index("--cache-ram")+1] = "0"
    cmd += ["--no-warmup"]
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    report = {"model":tutor.MODEL, "sha256":tutor.DIGEST, "quantization":"Q4_K_M",
              "question_sha256":hashlib.sha256(BANK.read_bytes()).hexdigest(),
              "parallel":args.parallel, "max_tokens":16 if direct else args.tokens, "backend":backend,
              "format":"adaptive tutor" if adaptive else ("integer only" if direct else "short explanation"),
              "items":indices, "complete":False, "results":[]}
    print("Verified model. Loading for the math screen.", flush=True)
    proc, key = tutor.start_engine(cmd, env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        tutor.ready(proc,key)
        print("Warm-up complete. Scoring integer answers.", flush=True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.parallel) as pool:
            jobs = [pool.submit(measure,i,r,key,args.tokens,direct,adaptive) for i,r in picked]
            try:
                for future in concurrent.futures.as_completed(jobs):
                    result = future.result()
                    report["results"].append(result)
                    report["topics"] = summary(report["results"])
                    report["complete"] = len(report["results"]) == len(picked)
                    tmp = out.with_suffix(out.suffix + ".tmp")
                    tmp.write_text(json.dumps(report, ensure_ascii=False, indent=2),encoding="utf-8")
                    tmp.replace(out)
                    # Never emit free-form model output to a runner command channel.
                    print("SCORE",json.dumps({k:v for k,v in result.items() if k != "response"}),flush=True)
            finally:
                for j in jobs:
                    j.cancel()
        for topic, s in report["topics"].items():
            print(f"{topic}  {s['correct']} correct, {s['incorrect']} wrong, "
                  f"{s['truncated']} cut off, {s['invalid']} unscored")
        total = sum(int(r["correct"]) for r in report["results"])
        print(f"Verified final answers {total}/{len(picked)}. Check invalid and truncated responses separately.")
        print("Median request duration in seconds", statistics.median(r["total_s"] for r in report["results"]))
        print("This is an integer-only test. No proof scores are inferred." if direct else "Read the full report for derivations. No proof scores are inferred.")
        print("Report saved to", out)
        if out == REPORT:
            from dashboard_benchmarks import record_completed
            record_completed(out)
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
    parser.add_argument("--model",default=os.getenv("LUMEN_MODEL"))
    parser.add_argument("--server",default=os.getenv("LUMEN_SERVER"))
    parser.add_argument("--output",default=str(REPORT))
    parser.add_argument("--backend",choices=["auto","cpu","vulkan","cuda","metal"],default="auto")
    parser.add_argument("--parallel",type=int,choices=[1,2,4],default=1)
    parser.add_argument("--items",type=int,nargs="+",choices=range(1,33),help="Selected IDs from the interleaved screen")
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--direct",action="store_true",help="Test immediate integer responses without any explanation or reasoning tokens. Uses a JSON schema and a 16-token cap.")
    mode.add_argument("--tokens",type=int,choices=[192,384,768,1024],help="Force the legacy short-answer screen. Default uses adaptive tutoring.")
    try:
        run(parser.parse_args())
    except (OSError, RuntimeError, ValueError, tutor.Problem, http.client.HTTPException) as e:
        sys.exit(f"Math screen stopped. {e}")
