"""Repeatable CPU regression for the frozen math, STEM and graduate banks.

Only finished visible answers enter the report. A missing answer gets one
independent retry. The scorer runs after generation and cannot trigger retries
on wrong answers. This screen never approves an adapter or reads the vault.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from decimal import Decimal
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
sys.path.insert(0, str(HERE))
import evaluate
import math_check
import quick_compare
import answer_review
import start_tutor as tutor
import tutor_plan

SLOTS = 8
SEED = evaluate.SEED
STYLE = ("Solve independently. Give a concise calculation in plain text. "
         "Use at most three short lines of working and aim for under 60 words. "
         "End on a separate line FINAL: followed only by the signed integer. "
         "No units, equations, rounding, or punctuation on that final line.")
EXAM = ("Give a short, rigorous exam solution. Establish every requested claim and "
        "check the hypotheses of any theorems you use. Aim for 100 words. "
        "Use standard notation, without restating the question.")


def bank(mode):
    if mode == 'graduate':
        rows = json.loads((HERE/'graduate_questions.json').read_text(encoding='utf-8'))
        if {r['id'] for r in rows} != {'H1','H3','H4','H6','M1','M2','M3','X1'} or len(rows) != 8:
            raise ValueError('Unexpected graduate set')
        return rows
    if mode == 'stem':
        rows = evaluate.load_questions()[0]
    else:
        rows = math_check.questions()
    return [dict(r, id=i) for i, r in enumerate(rows, 1)]


def payload(question, mode, retry=False):
    """No topic labels, answer keys, stored solutions, or previous generations."""
    if mode in ('stem', 'numeric'):
        system = quick_compare.INSTRUCTION
        if retry:
            system = "Compute the requested value. Respond with only the number."
        tokens = 48 if retry else 24
    else:
        references = tutor_plan.guidance(tutor_plan.plan('ask', question))
        system = (EXAM if mode == 'graduate' else STYLE) + references
        if retry:
            system += "\nWrite only the essential steps. Finish the solution."
            if mode == 'worked':
                system += " The last line must be FINAL: followed only by the signed integer."
        tokens = 2048 if retry else (1536 if mode == 'graduate' else 1024)
    prompt = (f'<|im_start|>system\n{system}<|im_end|>\n'
              f'<|im_start|>user\n{question}<|im_end|>\n'
              '<|im_start|>assistant\n<think>\n\n</think>\n\n')
    data = dict(prompt=prompt, temperature=0, seed=SEED, stream=False,
                n_predict=tokens, cache_prompt=False)
    if mode in ('stem','numeric'):
        data['grammar'] = quick_compare.GRAMMAR if mode == 'stem' else 'root ::= "-"? [0-9]{1,10}'
    return data


def prediction(mode, visible):
    if mode == 'graduate':
        return None
    if mode == 'worked':
        return math_check.parse(visible) if len(visible.splitlines()) > 1 else None
    if mode == 'numeric':
        return int(visible) if re.fullmatch(r'-?[0-9]{1,10}', visible) else None
    return visible if re.fullmatch(r'-?[0-9]{1,10}(?:\.[0-9]{1,6})?', visible) else None


def attempt(key, mode, question, retry):
    request = payload(question, mode, retry)
    record = dict(status='interrupted', limit=request['n_predict'])
    start = time.monotonic()
    try:
        status, raw = tutor.request('/completion', key, request, timeout=2700)
        if status != 200:
            record.update(status='http_error', code=status)
            return record
        data = json.loads(raw)
        stop = data.get('stop_type')
        if stop not in ('eos','word') or data.get('truncated'):
            record['status'] = 'cutoff' if stop == 'limit' or data.get('truncated') else 'interrupted'
            return record
        content = data.get('content')
        if not isinstance(content, str):
            raise ValueError()
        visible = answer_review.visible(content)
        value = prediction(mode, visible)
        if mode != 'graduate' and value is None:
            record['status'] = 'unscorable'
            return record
        record.update(status='returned', got=value)
        if mode in ('graduate','worked'):
            record['answer'] = visible
    except (ValueError, TypeError, AttributeError, OverflowError, RecursionError):
        record['status'] = 'invalid'
    except (OSError, http.client.HTTPException, tutor.Problem):
        record['status'] = 'unavailable'
    finally:
        record['seconds'] = round(time.monotonic()-start, 3)
    return record


def measure(key, mode, question):
    results = []
    for retry in (False, True):
        results.append(attempt(key, mode, question, retry))
        if results[-1]['status'] == 'returned':
            break
    return results


def score(row, attempts):
    last = attempts[-1]
    record = dict(id=row['id'], attempts=attempts)
    if 'expected' in row:
        got = last.get('got')
        record['correct'] = got is not None and Decimal(str(got)) == Decimal(str(row['expected']))
    return record


def emit(record):
    # JSON encoding escapes newlines. Split long responses into independently
    # encoded chunks so model output cannot be a workflow command.
    raw = json.dumps(record, ensure_ascii=True, allow_nan=False, separators=(',',':'))
    for pos in range(0, len(raw), 2000):
        print('SOLVEALOUD_ROW', json.dumps([record['suite'], record['id'], pos, raw[pos:pos+2000]]), flush=True)


def run_bank(key, mode, out):
    rows = bank(mode)
    header = dict(model=tutor.MODEL, model_sha256=tutor.DIGEST, suite=mode, seed=SEED,
                  slots=SLOTS, count=len(rows),
                  questions_sha256=hashlib.sha256(json.dumps([r['question'] for r in rows]).encode()).hexdigest())
    print('SOLVEALOUD_SCREEN',json.dumps(header),flush=True)
    results = []
    with (out/(mode+'.jsonl')).open('x', encoding='utf-8') as dest, ThreadPoolExecutor(SLOTS) as pool:
        jobs = {pool.submit(measure, key, mode, row['question']):row for row in rows}
        for future in as_completed(jobs):
            record = dict(score(jobs[future], future.result()), suite=mode)
            results.append(record)
            dest.write(json.dumps(record, allow_nan=False)+'\n')
            dest.flush()
            emit(record)
    returned = sum(r['attempts'][-1]['status']=='returned' for r in results)
    correct = sum(r.get('correct',False) for r in results) if mode!='graduate' else None
    print('SOLVEALOUD_TOTAL',json.dumps(dict(suite=mode, returned=returned, total=len(rows), correct=correct)),flush=True)
    return returned == len(rows)


def run(opt):
    model, server = opt.model.resolve(strict=True), opt.server.resolve(strict=True)
    tutor.verify(model)
    opt.out.mkdir(parents=True, exist_ok=True)
    env = {k:v for k,v in os.environ.items() if not k.upper().startswith(('LLAMA_','HF_TOKEN'))}
    with socket.socket() as guard:
        guard.bind((tutor.HOST, 0))
        tutor.PORT = guard.getsockname()[1]
    args = tutor.server_command(str(server), model, tutor.inspect_server(str(server),env),
                                {'logical':4, 'threads':4})
    args[args.index('--parallel')+1] = str(SLOTS)
    args[args.index('--ctx-size')+1] = str(SLOTS*(512 if opt.suite == 'numbers' else 4096))
    if '--cache-ram' in args:
        args[args.index('--cache-ram')+1] = '0'
    args += ['--no-warmup','--no-repack','--load-mode','mmap','--lazy-mode','on',
             '--batch-size','512','--ubatch-size','128']
    proc, key = tutor.start_engine(args, env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        tutor.ready(proc, key)
        evaluate.verify_lora(key, None)
        modes = ['stem','numeric'] if opt.suite == 'numbers' else [opt.suite]
        finished = [run_bank(key, mode, opt.out) for mode in modes]
        if not all(finished):
            raise SystemExit('Unresolved responses. See the recorded attempt statuses.')
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ('server','model','out'):
        parser.add_argument('--'+field, type=Path, required=True)
    parser.add_argument('--suite', choices=['numbers','worked','graduate'], required=True)
    run(parser.parse_args())
