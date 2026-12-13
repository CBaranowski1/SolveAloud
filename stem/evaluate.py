#!/usr/bin/env python3
"""Local paired STEM checks for Lumen. No Quest, training framework or internet needed."""
import argparse
from collections import Counter
from decimal import Decimal
import hashlib
import http.client
import json
import math
import os
from pathlib import Path
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
import answer_review
import hardware
import start_tutor as tutor

TRAINED = Path.home() / "Lumen" / "stem"
STORE = Path(os.getenv("LUMEN_HOME") or Path.home() / "Lumen") / "stem"
REPORT = STORE / "report.json"
APPROVAL = STORE / "approval.json"
DATA = HERE / "heldout.jsonl"
SEED = 1729
RETRY_MAX_TOKENS = 1024
PROMPT = ("Solve the question with one or two brief calculation steps. "
          "Give the number in the requested units. Use a plain decimal or scientific notation. "
          "Your last line must be FINAL: followed by the signed number alone. "
          "Do not add units, commas, percent signs, markdown or trailing punctuation on that line.")
FINAL = re.compile(r"FINAL:[ \t]*([+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,3})?)")
DOMAINS = ("code","engineering","math","reasoning","science")
Problem = tutor.Problem


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(tutor.CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json(path, value):
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / path.name
        staged.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
        staged.replace(path)


def load_questions():
    raw = DATA.read_bytes().replace(b"\r\n",b"\n")
    if hashlib.sha256(raw).hexdigest() != "b97afeeaf70f7b94c37ffd4707abe887fccc8ce6d0e076a4c9d7f10fed55af72":
        raise Problem("Question set checksum mismatch. Restore the supplied heldout.jsonl.")
    rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    if Counter(x["domain"] for x in rows) != Counter({domain:9 for domain in DOMAINS}):
        raise Problem("Restore the original heldout.jsonl. Expected 9 questions in each of five domains.")
    if len({x["question"].strip().casefold() for x in rows}) != len(rows):
        raise Problem("The held-out questions must be unique.")
    for x in rows:
        if not x["question"].strip() or type(x["expected"]) not in (float,int) or not math.isfinite(x["expected"]):
            raise Problem("Invalid held-out question or reference answer.")
    return rows,hashlib.sha256(raw).hexdigest()


def parse(text):
    """Ignore intermediate quantities. Never evaluate expressions, code or LaTeX."""
    if not isinstance(text,str) or not text.strip():
        return None
    if text.count("FINAL:") != 1:
        return None
    line = text.strip().splitlines()[-1].strip().replace("−","-")
    match = FINAL.fullmatch(line) if len(line) <= 96 else None
    if not match:
        return None
    return match.group(1)


def payload(question):
    return {"model":tutor.MODEL, "stream":False, "max_tokens":256, "temperature":0, "seed":SEED,
            "chat_template_kwargs":{"enable_thinking":False},
            "messages":[{"role":"system","content":PROMPT},{"role":"user","content":question}]}


def ask(code, question, *, retry=False):
    """Only an unambiguous, finished visible answer can enter the comparison."""
    request = payload(question)
    if retry:
        request["max_tokens"] = RETRY_MAX_TOKENS
    try:
        status, raw = tutor.request("/v1/chat/completions", code, request, timeout=1200 if retry else 300)
    except (OSError, http.client.HTTPException):
        return None
    if status in (408,429) or status >= 500:
        return None
    if status != 200:
        raise Problem("Local chat request failed (HTTP {}). No comparison approved.".format(status))
    try:
        response = json.loads(raw)
        if (not isinstance(response, dict) or response.get("error") is not None
                or response.get("truncated")):
            return None
        choices = response.get("choices")
        if not isinstance(choices, list) or len(choices) != 1:
            return None
        choice = choices[0]
        if not isinstance(choice, dict) or choice.get("finish_reason") != "stop":
            return None
        message = choice.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            return None
        return parse(answer_review.visible(message["content"]))
    except (ValueError, RecursionError, OverflowError):
        return None


def verify_lora(code,adapter):
    status, body = tutor.request("/lora-adapters",code,timeout=20)
    if status != 200:
        raise Problem("Could not verify the active adapter. Use the supplied llama.cpp runtime.")
    entries = json.loads(body)
    if adapter is None:
        if entries != []:
            raise Problem("The baseline server has an unexpected adapter.")
    elif (len(entries)!=1 or entries[0].get("scale")!=1 or
          Path(entries[0].get("path","")).resolve()!=adapter.resolve()):
        raise Problem("The requested LoRA was not active at full scale.")


def measure(questions,server,model,help_text,hw,env,adapter=None,*,retry_ids=None):
    label = "Candidate" if adapter else "Baseline"
    print("\n{} pass. Loading a fresh server on this computer...".format(label),flush=True)
    args = tutor.server_command(server,model,help_text,hw,adapter)
    proc, key = tutor.start_engine(args,env)
    values = []
    try:
        tutor.ready(proc,key)
        verify_lora(key,adapter)
        for i,row in enumerate(questions,1):
            if proc.poll() is not None:
                raise Problem("Server exited during the comparison.")
            value = ask(key,row["question"])
            # Apply the same policy to both servers without consulting the answer key.
            # A valid wrong number is final, even when a later attempt might improve it.
            if value is None:
                if retry_ids is not None:
                    retry_ids.append(i)
                print(f"{label} question {i} had no scorable answer. Retrying once.", flush=True)
                value = ask(key,row["question"],retry=True)
            values.append(value)
            print("{} {}/{}".format(label,i,len(questions)),flush=True)
        return values
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def score(rows,answers):
    if not isinstance(answers,list) or len(rows)!=len(answers):
        raise Problem("Incomplete comparison.")
    domains = {}
    correct = 0
    for i,(row,predicted) in enumerate(zip(rows,answers),1):
        if predicted is not None and (not isinstance(predicted,str) or
                                      parse("FINAL: "+predicted) != predicted):
            raise Problem("Invalid prediction in comparison report.")
        bucket = domains.setdefault(row["domain"],{"total":0,"correct":0,"errors":[]})
        bucket["total"] += 1
        if predicted is not None and Decimal(predicted)==Decimal(str(row["expected"])):
            bucket["correct"] += 1
            correct += 1
        else:
            bucket["errors"].append({"id":i,"question":row["question"],"expected":row["expected"],
                                     "predicted":predicted,"reason":"wrong number" if predicted is not None
                                     else "missing, invalid or truncated FINAL line"})
    return {"total":len(rows),"correct":correct,"domains":domains,"predictions":answers}


def compare(rows,baseline,candidate):
    a,b = score(rows,baseline),score(rows,candidate)
    gain = b["correct"] - a["correct"]
    changes = {d:b["domains"][d]["correct"]-x["correct"] for d,x in a["domains"].items()}
    def misses(result):
        return {error["id"] for bucket in result["domains"].values() for error in bucket["errors"]}
    prior, current = misses(a), misses(b)
    # A win on another question in the same domain must not hide a regression.
    lost = sorted(current - prior)
    return {"baseline":a,"candidate":b,"delta_correct":gain,"domain_deltas":changes,
            "gained_ids":sorted(prior - current),"lost_ids":lost,
            "passed":None not in baseline and None not in candidate and gain>=2 and not lost}


def validate_attempts(report):
    """Verify that every retried slot was originally missing, in either pass."""
    fields = {"retry_ids","first_predictions","retry_max_tokens"}
    if fields.isdisjoint(report):
        return  # Earlier reports have a single attempt per question.
    if (not fields.issubset(report) or type(report["retry_max_tokens"]) is not int
            or report["retry_max_tokens"] != RETRY_MAX_TOKENS):
        raise Problem("Inconsistent comparison retry settings.")
    for field in ("first_predictions","retry_ids"):
        if not isinstance(report[field],dict) or set(report[field]) != {"baseline","candidate"}:
            raise Problem("Missing or unexpected comparison attempt records.")
    for name in ("baseline","candidate"):
        first = report["first_predictions"][name]
        retried = report["retry_ids"][name]
        final = report["results"][name]["predictions"]
        if (not isinstance(first,list) or not isinstance(retried,list)
                or not isinstance(final,list) or len(first) != len(final)
                or any(type(i) is not int for i in retried)
                or retried != [i for i,n in enumerate(first,1) if n is None]
                or any(a is not None and a != b for a,b in zip(first,final))):
            raise Problem("Inconsistent comparison attempts.")


def approval_for(identity):
    return dict(identity,report_sha256=digest(REPORT))


def check_approval(identity,questions):
    if not APPROVAL.is_file() or not REPORT.is_file():
        raise Problem("No approved comparison. Run Compare-STEM before starting this adapter.")
    raw = REPORT.read_bytes()
    expected = dict(identity,report_sha256=hashlib.sha256(raw).hexdigest())
    if json.loads(APPROVAL.read_text(encoding="utf-8"))!=expected:
        raise Problem("Adapter, model, questions or report changed. Run Compare-STEM again.")
    report = json.loads(raw)
    validate_attempts(report)
    if report["identity"] != identity:
        raise Problem("The evaluation record does not match the selected candidate.")
    result = report["results"]
    checked = compare(questions,result["baseline"]["predictions"],result["candidate"]["predictions"])
    if not checked["passed"] or checked != result:
        raise Problem("The candidate did not pass the comparison. Start the regular tutor instead.")


def model_path(selected):
    choices = [ROOT/tutor.FILE,ROOT/"models"/tutor.FILE,Path.home()/"Lumen/models"/tutor.FILE]
    path = Path(selected).expanduser() if selected else next((f for f in choices if f.is_file()),choices[-1])
    if path.is_dir():
        path = path/tutor.FILE
    if not path.is_file():
        raise Problem("First obtain the exact Q4_K_M weights via the standard launcher, or pass --model PATH.")
    return path.resolve()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--launch",action="store_true",help="Launch a previously approved candidate on Quest")
    parser.add_argument("--adapter",type=Path,default=TRAINED/"reader-head.gguf")
    parser.add_argument("--model",default=os.getenv("LUMEN_MODEL"))
    parser.add_argument("--server",default=os.getenv("LUMEN_SERVER"))
    parser.add_argument("--backend",choices=["auto","cpu","vulkan","metal","cuda"],default="auto")
    opt = parser.parse_args()
    adapter = opt.adapter.expanduser().resolve()
    if not adapter.is_file() or adapter.suffix.lower()!=".gguf" or "," in str(adapter):
        raise Problem("Train a candidate first or supply --adapter PATH to a trusted GGUF LoRA.")
    with adapter.open("rb") as f:
        if f.read(4)!=b"GGUF":
            raise Problem("The adapter does not have a valid GGUF header.")
    questions,questions_sha = load_questions()
    model = model_path(opt.model)
    identity = {"model_sha256":tutor.DIGEST,"adapter_sha256":digest(adapter),"heldout_sha256":questions_sha,
                "prompt_sha256":hashlib.sha256(json.dumps(payload(""),sort_keys=True).encode()).hexdigest(),
                "template_sha256":digest(tutor.CHAT_TEMPLATE)}
    if opt.launch:
        check_approval(identity,questions)
        if model.stat().st_size!=tutor.SIZE:
            raise Problem("Incorrect model size. Supply the Q4_K_M file used during evaluation.")
        # The standard launcher verifies the full pinned 35.52 GB model digest before loading it.
        args = [sys.executable,str(ROOT/"start_tutor.py"),"--model",str(model),"--adapter",str(adapter),
                "--backend",opt.backend]
        if opt.server:
            args.extend(["--server",opt.server])
        return subprocess.call(args)
    STORE.mkdir(parents=True,exist_ok=True)
    server = tutor.executable("llama-server"+(".exe" if os.name=="nt" else ""),opt.server,
                              [ROOT/"llama.cpp",ROOT,Path("/opt/homebrew/bin"),Path("/usr/local/bin")],tutor.SERVER_HELP)
    env = {k:v for k,v in os.environ.items() if not k.upper().startswith(("LLAMA_","HF_TOKEN"))}
    help_text = tutor.inspect_server(server,env)
    if "--lora " not in help_text:
        raise Problem("This server does not support LoRA. Use the supplied llama.cpp build.")
    hw = hardware.detect()
    devices = tutor.command([server,"--list-devices"],env)
    backend = hardware.choose(hw,devices,opt.backend)
    print("\n".join(hardware.report(hw,backend)))
    with socket.socket() as guard:
        if hasattr(socket,"SO_EXCLUSIVEADDRUSE"):
            guard.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        else:
            guard.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        try:
            guard.bind((tutor.HOST,tutor.PORT))
            guard.listen(1)
        except OSError as e:
            raise Problem("Stop the tutor before running this comparison.") from e
        tutor.verify(model)
    if APPROVAL.exists():
        APPROVAL.unlink()
    snapshot = model.stat()
    started = time.monotonic()
    retried = {"baseline":[],"candidate":[]}
    base = measure(questions,server,model,help_text,hw,env,retry_ids=retried["baseline"])
    candidate = measure(questions,server,model,help_text,hw,env,adapter,retry_ids=retried["candidate"])
    after = model.stat()
    if ((snapshot.st_ino,snapshot.st_mtime_ns,snapshot.st_size)!=(after.st_ino,after.st_mtime_ns,after.st_size)
            or digest(adapter)!=identity["adapter_sha256"] or load_questions()[1]!=questions_sha):
        raise Problem("Inputs changed during the comparison. Rerun with unchanged files.")
    result = compare(questions,base,candidate)
    first = {name: [None if i in ids else value
                    for i,value in enumerate(result[name]["predictions"],1)]
             for name,ids in retried.items()}
    report = {"identity":identity,"model":tutor.MODEL,"backend":backend,"seed":SEED,"temperature":0,
              "seconds":round(time.monotonic()-started,2),"system_prompt":PROMPT,
              "scope":"A small local numeric check. It cannot establish general tutoring skill, proof quality or safety.",
              "rule":"Both passes must return every final number. Gain at least two exact answers and lose no previously correct answer.",
              "retry_ids":retried,"retry_max_tokens":RETRY_MAX_TOKENS,"first_predictions":first,
              "results":result}
    validate_attempts(report)
    write_json(REPORT,report)
    for d in DOMAINS:
        print("{}: {}/9 -> {}/9".format(d,result["baseline"]["domains"][d]["correct"],
                                          result["candidate"]["domains"][d]["correct"]))
    print("Total: {}/{} -> {}/{}.".format(result["baseline"]["correct"],len(questions),
                                          result["candidate"]["correct"],len(questions)))
    if result["lost_ids"]:
        print("Previously correct questions missed:", result["lost_ids"])
    print(report["scope"],"Report:",REPORT)
    if None in base or None in candidate:
        for name in retried:
            missing = [i for i,n in enumerate(result[name]["predictions"],1) if n is None]
            if missing:
                print(name.capitalize(), "still needs answers for questions", missing)
        print("Incomplete comparison. No adapter approved. Repeat Compare-STEM to retest.")
        return 2
    if result["passed"]:
        write_json(APPROVAL,approval_for(identity))
        print("This candidate passed. Start-Tested-STEM will use the verified candidate.")
    else:
        print("The candidate did not meet the threshold. Use the standard tutor.")
    from dashboard_benchmarks import record_completed
    record_completed(REPORT)
    return 0


if __name__ == "__main__":
    for sig in (signal.SIGTERM,getattr(signal,"SIGHUP",None),getattr(signal,"SIGBREAK",None)):
        if sig is not None:
            signal.signal(sig,tutor.stop_signal)
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit("Stopped.")
    except (Problem,OSError,ValueError,KeyError,TypeError,IndexError,ArithmeticError,AttributeError,
            http.client.HTTPException,subprocess.TimeoutExpired) as e:
        sys.exit("STEM comparison could not continue. " + str(e))
