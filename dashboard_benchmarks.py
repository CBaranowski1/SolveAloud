"""Read-only benchmark import and a bounded, aggregate-only local score history.

These are model measurements. No reading archive, training, adapter approval,
network requests or model inference are involved.
"""
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import statistics
import sys
import tempfile
import threading

from stem import evaluate, math_check

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / "docs"
REPO = "https://github.com/CBaranowski1/Lumen-Technologies/blob/"
MAIN = REPO + "b50e75dbbe8c1e8c46d6653ce46fefcb494a1aab/docs/"
GRAD = REPO + "87dbd50179ff4ea82a80eb11c3c101576de91a2d/docs/"
PINNED = {
    "rerun-results.json": "8e26a30ce0f6d244a1ed5f1b2a651c07641e4665a43f4d6948642eea45cb83d7",
    "math-results.json": "cb2c820719bdb1361422b617565652da156efc7b67c566bf4a39f4e7dcb7f1eb",
    "paired-numeric.json": "0401fe441338d68608037351cfbcc89c4de9c289dfad68e85b4817b81fcc6bd4",
}
MODES = {"adaptive tutor": "Adaptive math", "integer only": "Integer-only math",
         "short explanation": "Short math", "worked STEM": "Paired STEM"}
BACKENDS = ("cpu", "cuda", "vulkan", "metal")
HISTORY = "benchmark-history-v1.json"
MAX_POINTS = 96
LOCK = threading.Lock()
BAD_REPORT = (OSError, ValueError, ArithmeticError, TypeError, LookupError, AttributeError,
              RecursionError, evaluate.Problem)


def _require(condition):
    if not condition:
        raise ValueError("Inconsistent benchmark")


def _digest(value):
    # Also distinguishes false from 0 when checking claimed statistics.
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def _unique(pairs):
    data = dict(pairs)
    _require(len(data) == len(pairs))
    return data


def _read(path, limit):
    _require(not path.is_symlink() and not path.parent.is_symlink())
    info = path.stat()
    _require(stat.S_ISREG(info.st_mode) and info.st_size <= limit)
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
        info = os.fstat(stream.fileno())
    _require(len(data) == info.st_size <= limit)
    if path.name in PINNED:
        _require(hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest() == PINNED[path.name])
    return json.loads(data.decode("utf-8"), object_pairs_hook=_unique), info.st_mtime


def _time(value):
    _require(type(value) in (int, float) and 0 <= value <= 31 * 86400)
    return value


def _run(key, title, mode, source, note, url=None):
    return dict(id=key, title=title, format=mode, source=source, at=None,
                date="2026-12-12" if url else None, complete=True, partial=0, truncated=0,
                invalid=0, candidate=None, median_s=None, seconds=None, note=note, url=url)


def _graduate():
    # Pinned grades and elapsed_s from validation/graduate-math. Exclude all answers.
    run = _run("graduate-math", "Graduate mathematics", "Rubric review", "Lumen 1.1",
               "Three full, four partial and one ungradeable response. Two of the seven "
               "university problems received full credit. The eighth was a modified problem.",
               GRAD + "GRADUATE-RESULTS.md")
    run.update(complete=False, attempted=8, answered=7, unresolved=["M3"],
               total=8, correct=3, partial=4, invalid=1,
               median_s=statistics.median([272.953, 473.119, 533.466, 429.125, 358.779,
                                           221.002, 1271.677, 525.465]),
               domains=[dict(name="Harvard", total=4, correct=2, partial=2),
                        dict(name="MIT", total=3, correct=0, partial=2, invalid=1),
                        dict(name="Modified problem", total=1, correct=1)])
    return run


def _math_score(run, ids, rows, local=False, checkpoint=False):
    bank = math_check.questions()
    _require(isinstance(ids, list) and 1 <= len(ids) <= len(bank)
             and all(type(i) is int and 1 <= i <= len(bank) for i in ids)
             and len(set(ids)) == len(ids))
    _require(isinstance(rows, list) and (rows or checkpoint) and len(rows) <= len(ids))
    domains = {}
    for i in ids:
        topic = bank[i - 1]["topic"]
        domains.setdefault(topic, dict(name=topic, total=0, attempted=0, correct=0))["total"] += 1
    pending = set(ids)
    parse = math_check.parse_direct if run["format"] == "integer only" else math_check.parse
    for row in rows:
        i = row["id"]
        _require(type(i) is int and i in pending)
        pending.remove(i)
        item = bank[i - 1]
        _require(row["topic"] == item["topic"] and type(row["expected"]) is int
                 and row["expected"] == item["expected"])
        finish, value = row["finish"], row["got"]
        _require(finish in ("length", "stop", None))
        _require(value is None or (type(value) is int and finish == "stop"))
        if local:
            _require(isinstance(row["response"], str))
            _require(value == (parse(row["response"]) if finish == "stop" else None))
            if row["first_text_s"] is not None:
                _require(_time(row["first_text_s"]) <= _time(row["total_s"]))
        _require(row["correct"] is (value == item["expected"]))
        bucket = domains[item["topic"]]
        bucket["attempted"] += 1
        bucket["correct"] += int(row["correct"])
        if value is None:
            run["truncated" if finish == "length" else "invalid"] += 1
    pending.update(row["id"] for row in rows if row["got"] is None)
    run.update(attempted=len(rows), answered=len(ids)-len(pending), total=len(ids),
               unresolved=[i for i in ids if i in pending], complete=not pending,
               correct=sum(x["correct"] for x in domains.values()), domains=list(domains.values()),
               median_s=round(statistics.median(_time(row["total_s"]) for row in rows), 3) if rows else None)
    return run


def _paired(run, report, rows, results):
    def scores(entry):
        missing = [i for i, pred in enumerate(entry["predictions"], 1) if pred is None]
        return dict(total=entry["total"], correct=entry["correct"], invalid=len(missing),
                    answered=entry["total"]-len(missing), unresolved=missing,
                    domains=[dict(name=name.capitalize(), total=d["total"], correct=d["correct"])
                             for name, d in entry["domains"].items()])

    base, candidate = results["baseline"]["predictions"], results["candidate"]["predictions"]
    _require(isinstance(base, list) and isinstance(candidate, list))
    checked = evaluate.compare(rows, base, candidate)
    if not run["url"]:
        _require(_digest(results) == _digest(checked))
    run.update(scores(checked["baseline"]), attempted=len(rows), seconds=_time(report["seconds"]))
    run["candidate"] = dict(scores(checked["candidate"]), gained=len(checked["gained_ids"]),
                            lost=len(checked["lost_ids"]), passed=checked["passed"])
    run["complete"] = not (run["invalid"] or run["candidate"]["invalid"])
    return run


RERUNS = {
    "worked": ("Worked math", "Concise steps", "A separate final integer and visible work were required. "
               "Four correct integers came with incorrect steps. See the review for the details."),
    "numeric": ("Direct math", "Integer only", "The same 32 problems were asked without formula notes or "
                "explanations. Compare the modes in the report."),
    "stem": ("STEM repeat", "Constrained numbers", "Original model on 45 questions. "
             "Programming items ask for numeric results and do not execute code."),
    "graduate": ("Proof review", "Exam solutions", "Only full credit enters the score. Partial credit "
                 "indicates a substantive correct step with a gap in the argument.")
}


def _rerun(mode, data):
    """Re-score frozen public responses. Never serialize answer text into the UI."""
    if mode == "graduate":
        bank = json.loads((ROOT / "stem/graduate_questions.json").read_text(encoding="utf-8"))
        groups = {"H":"Harvard", "M":"MIT", "X":"Modified problem"}
        questions = {q["id"]:(groups[q["id"][0]], q) for q in bank}
    elif mode == "stem":
        questions = {i:(q["domain"].capitalize(), q) for i, q in enumerate(evaluate.load_questions()[0], 1)}
    else:
        questions = {i:(q["topic"], q) for i, q in enumerate(math_check.questions(), 1)}
    _require(data["model_sha256"] == evaluate.tutor.DIGEST and data["model"] == evaluate.tutor.MODEL
             and data["suite"] == mode and data["count"] == len(questions) == len(data["items"])
             and data["questions_sha256"] == _digest([q["question"] for _, q in questions.values()])
             and data["seed"] == evaluate.SEED and data["slots"] == 8)
    title, style, note = RERUNS[mode]
    run = _run("rerun-"+mode, title, style, "Linux CPU", note,
               REPO + "main/docs/RERUN.md#" + mode)
    run.update(total=len(questions), attempted=len(questions), retried=0, correct=0,
               first_pass_correct=0, unresolved=[])
    times, domains = [], {}
    first, second = {"numeric":(24,48), "stem":(24,48),
                     "worked":(1024,2048), "graduate":(1536,2048)}[mode]
    for item in data["items"]:
        _require(item["suite"] == mode and type(item["id"]) is (str if mode == "graduate" else int))
        group, q = questions.pop(item["id"])
        domain = domains.setdefault(group, dict(name=group, total=0, correct=0, partial=0))
        domain["total"] += 1
        attempts = item["attempts"]
        _require(isinstance(attempts, list) and 1 <= len(attempts) <= 2)
        run["retried"] += int(len(attempts)>1)
        for attempt, limit in zip(attempts, (first, second)):
            _require(attempt["limit"] == limit)
            if attempt["status"] != "returned":
                _require(attempt["status"] in ("cutoff", "invalid", "http_error", "interrupted",
                                               "unscorable", "unavailable")
                         and "got" not in attempt and "answer" not in attempt and len(attempts)==2)
            else:
                _require(attempt is attempts[-1])
        times.append(sum(_time(a["seconds"]) for a in attempts))
        last = attempts[-1]
        returned = last["status"] == "returned"
        if not returned:
            run["unresolved"].append(item["id"])
            run["truncated" if last["status"] == "cutoff" else "invalid"] += 1
        if mode == "graduate":
            grade = item["grade"]
            _require(grade in ("full", "partial", "incorrect") if returned else grade == "unanswered")
            _require(not returned or bool(last["answer"].strip()))
            correct = grade == "full"
            run["partial"] += int(grade == "partial")
            domain["partial"] += int(grade == "partial")
        else:
            if returned:
                got = last["got"]
                if mode == "stem":
                    _require(isinstance(got, str) and re.fullmatch(r"-?[0-9]{1,10}(?:\.[0-9]{1,6})?", got))
                else:
                    _require(type(got) is int)
                    if mode == "worked":
                        _require(len(last["answer"].splitlines()) > 1 and math_check.parse(last["answer"]) == got)
            correct = returned and Decimal(str(last["got"])) == Decimal(str(q["expected"]))
            _require(item["correct"] is correct)
        run["correct"] += int(correct)
        run["first_pass_correct"] += int(correct and len(attempts) == 1)
        domain["correct"] += int(correct)
    _require(not questions)
    run.update(answered=run["total"]-len(run["unresolved"]), complete=not run["unresolved"],
               domains=list(domains.values()), median_s=round(statistics.median(times), 3))
    _require(data["summary"] == {"suite":mode, "returned":run["answered"], "total":run["total"],
                                 "correct":None if mode=="graduate" else run["correct"]})
    return run


def _published(warnings):
    runs = []
    try:
        data, _ = _read(DOCS / "rerun-results.json", 512 * 1024)
        _require(set(data["suites"]) == set(RERUNS) and data["workflow"] == 49054964187)
        verified = [_rerun(mode, data["suites"][mode]) for mode in RERUNS]
        runs.extend(verified)
    except BAD_REPORT:
        warnings.append("Published rerun data could not be verified.")
    try:
        data, _ = _read(DOCS / "paired-numeric.json", 128 * 1024)
        rows, checksum = evaluate.load_questions()
        _require(checksum == data["heldout_sha256"])
        run = _run("paired-numeric", "Paired STEM", "Constrained numbers", "Linux CPU",
                   "The adapter gained two answers and lost one. The original remains the default. "
                   "Elapsed time includes verification and startup for both passes.", MAIN + "STEM-RESULTS.md")
        runs.append(_paired(run, data, rows, data))
    except BAD_REPORT:
        warnings.append("Published STEM data could not be verified.")
    runs.append(_graduate())
    try:
        data, _ = _read(DOCS / "math-results.json", 128 * 1024)
        _require(data["questions_sha256"] == evaluate.digest(math_check.BANK))
        retry = _run("adaptive-pilot", "Adaptive retry", "adaptive tutor", "Linux CPU",
                     "Two selected problems from the unfinished screen. The prompt, budget and "
                     "parallelism changed together.", MAIN + "MATH-CHECK.md#retry-with-adaptive-budgets")
        short = _run("short-run", "Math screen", "short explanation", "Linux CPU",
                     "The 192-token cap cut off 21 answers. Eight more had no result when the job ended.",
                     MAIN + "MATH-CHECK.md#first-run-with-short-answers")
        runs.extend([_math_score(retry, [3, 7], data["adaptive_pilot"]["items"]),
                     _math_score(short, list(range(1, 33)), data["short_run"]["items"])])
    except BAD_REPORT:
        warnings.append("Published math data could not be verified.")
    return runs


def _local_math(data):
    mode, tokens, parallel = data["format"], data["max_tokens"], data["parallel"]
    _require(data["sha256"] == evaluate.tutor.DIGEST and data["quantization"] == "Q4_K_M"
             and data["question_sha256"] == evaluate.digest(math_check.BANK))
    _require(type(parallel) is int and parallel in (1, 2, 4))
    if mode == "adaptive tutor":
        _require(tokens is None and parallel <= 2)
    else:
        _require(type(tokens) is int and
                 ((mode == "integer only" and tokens == 16)
                  or (mode == "short explanation" and tokens in (192, 384, 768, 1024))))
    run = _run("math", MODES[mode], mode, "Test-Math",
               "Only the final integer is scored. Times include all attempts for each problem.")
    results = data["results"]
    checkpoint = "protocol" in data
    if checkpoint:
        math_check.validate_report(data)
    _math_score(run, data["items"], results, local=True, checkpoint=checkpoint)
    _require(_digest(data["topics"]) == _digest(math_check.summary(results)))
    if checkpoint:
        _require(data["complete"] is run["complete"])
        run.update(first_pass_correct=data["first_pass_correct"],
                   retried=sum(len(row["attempts"]) > 1 for row in results))
        return run, data["settings_sha256"]
    # Old reports used complete to mean that every slot was attempted.
    _require(data["complete"] is (len(results) == len(data["items"])))
    settings = []
    for row in sorted(results, key=lambda r: r["id"]):
        _require(type(row["thinking"]) is bool and type(row["limit"]) is int
                 and 0 < row["limit"] <= 16384 and isinstance(row["topics_loaded"], list)
                 and all(isinstance(topic, str) for topic in row["topics_loaded"]))
        if tokens:
            _require(row["limit"] == tokens and not row["thinking"])
        settings.append([row[k] for k in ("id", "limit", "thinking", "topics_loaded")])
    return run, [data["sha256"], data["question_sha256"], data["items"], parallel, tokens, settings]


def _local_stem(data):
    rows, checksum = evaluate.load_questions()
    identity = data["identity"]
    _require(identity["model_sha256"] == evaluate.tutor.DIGEST
             and identity["heldout_sha256"] == checksum
             and identity["prompt_sha256"] == _digest(evaluate.payload(""))
             and identity["template_sha256"] == evaluate.digest(evaluate.tutor.CHAT_TEMPLATE)
             and re.fullmatch("[a-f0-9]{64}", identity["adapter_sha256"])
             and data["system_prompt"] == evaluate.PROMPT and data["seed"] == evaluate.SEED
             and type(data["temperature"]) in (int, float) and data["temperature"] == 0)
    evaluate.validate_attempts(data)
    run = _run("stem", "Paired STEM", "worked STEM", "Compare-STEM",
               "The original and candidate received the same 45 questions. Only final numbers "
               "are scored. Adapter approval stays with the comparison tool.")
    _paired(run, data, rows, data["results"])
    if "retry_ids" in data:
        for variant, score in (("baseline", run), ("candidate", run["candidate"])):
            score["retried"] = len(data["retry_ids"][variant])
            first = data["first_predictions"][variant]
            score["first_pass_correct"] = evaluate.score(rows, first)["correct"]
        return run, [identity, data["retry_max_tokens"]]
    return run, identity


def _points(run, data, settings):
    if not run["complete"]:
        return []
    points = []
    for variant in (["original", "candidate"] if run["candidate"] else ["original"]):
        score = run["candidate"] if variant == "candidate" else run
        cohort = _digest([run["format"], variant, data["backend"], settings])
        points.append(dict(at=run["at"], mode=run["format"], backend=data["backend"], variant=variant,
                           correct=score["correct"], total=score["total"], cohort=cohort,
                           fingerprint=_digest([cohort, data["results"], data.get("seconds")])))
    return points


def _valid(point):
    return (set(point) == {"at", "mode", "backend", "variant", "correct", "total", "cohort", "fingerprint"}
            and type(point["at"]) in (int, float) and 0 < point["at"] < 1e11
            and point["mode"] in MODES and point["backend"] in BACKENDS
            and type(point["correct"]) is int and type(point["total"]) is int
            and 0 <= point["correct"] <= point["total"]
            and (point["total"] == 45 if point["mode"] == "worked STEM" else 1 <= point["total"] <= 32)
            and point["variant"] in ("original", "candidate")
            and all(re.fullmatch("[a-f0-9]{64}", point[k]) for k in ("cohort", "fingerprint")))


def _history(path, current, warnings):
    previous = []
    try:
        cache, _ = _read(path, 128 * 1024)
        saved = cache["points"]
        _require(isinstance(saved, list) and len(saved) <= MAX_POINTS
                 and all(_valid(point) for point in saved) and cache["checksum"] == _digest(saved))
        previous = saved
    except FileNotFoundError:
        pass
    except BAD_REPORT:
        warnings.append("Local benchmark history could not be verified. The file was left untouched.")
        return []
    unique = {}
    for point in previous + current:
        unique.setdefault(point["fingerprint"], point)
    points = sorted(unique.values(), key=lambda p: p["at"])[-MAX_POINTS:]
    if points != previous:
        try:
            with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
                staged = Path(tmp) / path.name
                with staged.open("xb") as stream:
                    if os.name != "nt":
                        os.fchmod(stream.fileno(), 0o600)
                    stream.write(json.dumps(dict(points=points, checksum=_digest(points))).encode())
                staged.replace(path)
        except OSError:
            warnings.append("Could not save local benchmark history.")
    groups = {}
    for p in points:
        key = (p["cohort"], p["mode"], p["backend"], p["total"], p["variant"])
        groups.setdefault(key, []).append(dict(at=p["at"], correct=p["correct"], total=p["total"],
                                               percent=round(100 * p["correct"] / p["total"], 2)))
    trends = []
    for (cohort, mode, backend, total, variant), series in groups.items():
        if len(series) > 1 and series[0]["at"] < series[-1]["at"]:
            trends.append(dict(label=f"{MODES[mode]} · {backend.upper()} · {total} items · {cohort[:6]}",
                               variant=variant, points=series,
                               delta_pp=round(100 * (series[-1]["correct"] - series[0]["correct"]) / total, 2)))
    return trends


def _import(home, warnings, selected=None):
    local, current = [], []
    with LOCK:
        for path, load in [(home / "math-report.json", _local_math), (home / "stem/report.json", _local_stem)]:
            if selected is not None and path != selected:
                continue
            try:
                data, at = _read(path, 4 * 1024 * 1024)
            except FileNotFoundError:
                continue
            except BAD_REPORT:
                warnings.append(f"Could not read {path.name}.")
                continue
            try:
                _require(data["model"] == evaluate.tutor.MODEL and data["backend"] in BACKENDS and 0 < at < 1e11)
                run, settings = load(data)
                run.update(at=at, date=datetime.fromtimestamp(at, timezone.utc).date().isoformat(),
                           backend=data["backend"])
                current.extend(_points(run, data, settings))
                local.append(run)
            except BAD_REPORT:
                warnings.append(f"Could not verify {path.name}.")
        trends = _history(home / HISTORY, current, warnings)
    return local, trends


def record_completed(path):
    """Capture the default report before another run can replace it, even with the UI closed."""
    warnings = []
    _import(Path(os.getenv("LUMEN_HOME") or Path.home() / "Lumen"), warnings, selected=path)
    for warning in warnings:
        print(warning, file=sys.stderr)


def snapshot(home=None):
    """Only a complete local run can create an aggregate history point."""
    warnings = []
    published = _published(warnings)
    local, trends = _import(Path(home or os.getenv("LUMEN_HOME") or Path.home() / "Lumen"), warnings)
    for run in published + local:
        if run["id"] in ("graduate-math", "rerun-graduate"):
            subject = "GRADUATE"
        elif run["id"] in ("stem", "paired-numeric", "rerun-stem"):
            subject = "STEM"
        else:
            subject = "MATH"
        run["guide"] = REPO + "main/docs/" + subject + "-SOLUTIONS.md"
    return dict(published=published, local=local, trends=trends, warnings=warnings)
