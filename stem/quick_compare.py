"""Non-promoting CI check of constrained numeric generation with and without a LoRA.

The held-out questions are shared with evaluate.py. The prompts, grammar, batch
size and budget differ. This script cannot create a launch approval.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import time

import evaluate as ev
from evaluate import tutor

SLOTS = 8
INSTRUCTION = ('Solve this problem independently. Give just the number in the requested units. '
               'Use a signed integer or decimal. No steps, units or surrounding text.')
GRAMMAR = 'root ::= "-"? [0-9]{1,10} ("." [0-9]{1,6})?'


def predict(key, question):
    # Use the native completion API so the grammar applies to the first
    # visible character. No implicit chat-template reasoning or end tags.
    prompt = (f'<|im_start|>system\n{INSTRUCTION}<|im_end|>\n'
              f'<|im_start|>user\n{question}<|im_end|>\n'
              '<|im_start|>assistant\n<think>\n\n</think>\n\n')
    request = {'prompt':prompt, 'temperature':0, 'seed':ev.SEED, 'stream':False,
               'n_predict':24, 'grammar':GRAMMAR, 'cache_prompt':False}
    status, body = tutor.request('/completion',key,request,timeout=420)
    if status != 200:
        raise ev.Problem(f'Numeric probe returned HTTP {status}.')
    response = json.loads(body)
    result = response.get('content')
    if (response.get('stop_type') in ('eos','word') and isinstance(result,str) and
            re.fullmatch(r'-?[0-9]{1,10}(?:\.[0-9]{1,6})?',result.strip())):
        return result.strip()
    return None


def run_pass(rows, server, base, env, adapter=None):
    args = tutor.server_command(str(server),base,tutor.inspect_server(str(server),env),
                                {'logical':4,'threads':4},adapter)
    args[args.index('--parallel')+1] = str(SLOTS)
    args[args.index('--ctx-size')+1] = str(512*SLOTS)
    if '--cache-ram' in args:
        args[args.index('--cache-ram')+1] = '0'
    args += ['--no-warmup','--no-repack','--load-mode','mmap','--lazy-mode','on',
             '--batch-size','512','--ubatch-size','128']
    proc, key = tutor.start_engine(args,env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        tutor.ready(proc,key)
        ev.verify_lora(key,adapter)
        with ThreadPoolExecutor(SLOTS) as pool:
            values = []
            for i, number in enumerate(pool.map(lambda row: predict(key,row['question']),rows),1):
                values.append(number)
                if i%9==0:
                    print('Candidate' if adapter else 'Original',i,'of',len(rows),flush=True)
        if not any(n is not None for n in values):
            raise ev.Problem('No valid numeric generations.')
        return values
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for field in ('model','server','adapter','out'):
        p.add_argument('--'+field,required=True,type=Path)
    opt = p.parse_args()
    model,server,adapter = [path.resolve(strict=True) for path in (opt.model,opt.server,opt.adapter)]
    if opt.out.exists() or opt.out.name.lower()!='quick-comparison.json':
        raise ev.Problem('Choose a new quick-comparison.json file.')
    rows, checksum = ev.load_questions()
    started = time.monotonic()
    tutor.verify(model)
    digest = ev.digest(adapter)
    env = {k:v for k,v in os.environ.items() if not k.upper().startswith(('LLAMA_', 'HF_TOKEN'))}
    with socket.socket() as probe:
        probe.bind((tutor.HOST,0))
        tutor.PORT = probe.getsockname()[1]
    original = run_pass(rows,server,model,env)
    candidate = run_pass(rows,server,model,env,adapter)
    if digest!=ev.digest(adapter):
        raise ev.Problem('Adapter changed during evaluation.')
    outcome = ev.compare(rows,original,candidate)
    del outcome['passed']
    report = {'scope':'Numeric answers only, no worked solutions or approval.',
              'model_sha256':tutor.DIGEST, 'adapter_sha256':digest, 'heldout_sha256':checksum,
              'system':INSTRUCTION,'grammar':GRAMMAR,'slots':SLOTS,'seed':ev.SEED,
              'seconds':round(time.monotonic()-started,2),
              'gained_ids':outcome['gained_ids'],'lost_ids':outcome['lost_ids']}
    for name in ('baseline','candidate'):
        result = outcome[name]
        report[name] = {'correct':result['correct'],'invalid':result['predictions'].count(None),
                        'by_domain':{d:r['correct'] for d,r in result['domains'].items()},
                        'predictions':result['predictions']}
    with opt.out.open('x',encoding='utf-8') as f:
        json.dump(report,f,indent=2,allow_nan=False)
    print(json.dumps(report,allow_nan=False))


if __name__ == '__main__':
    main()
