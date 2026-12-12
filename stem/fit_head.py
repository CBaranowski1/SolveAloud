"""Train a small reversible output-projection LoRA on a frozen local Q4_K_M.
Only the command-line entry point opens the user's model or writes user files.
"""
import argparse
import hashlib
import json
import os
import re
import unicodedata
from pathlib import Path
import struct
import sys
import time
import tempfile

os.environ.setdefault("OPENBLAS_NUM_THREADS", "4")
import numpy as np
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(HERE))
import start_tutor
from features import Features, K
from evaluate import load_questions, write_json

def sha(path):
    digest=hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda:f.read(2**20),b""):digest.update(b)
    return digest.hexdigest()

def gguf(path,arch,A,B):
    """GGUF v3, C-contiguous fp32 matrices with 32-byte alignment."""
    def string(x):
        s=x.encode()
        return struct.pack("<Q",len(s))+s
    if A.shape[0]!=B.shape[1] or not np.isfinite(A).all() or not np.isfinite(B).all():
        raise ValueError("Invalid low-rank update")
    meta={"general.architecture":arch,"general.type":"adapter","adapter.type":"lora",
          "general.name":"Lumen STEM output projection","adapter.lora.alpha":float(A.shape[0])}
    header=b"GGUF"+struct.pack("<IQQ",3,2,len(meta))
    for k,v in meta.items():
        header+=string(k)+(struct.pack("<I",8)+string(v) if isinstance(v,str) else struct.pack("<If",6,v))
    parts=[]
    offset=0
    for label,M in [("output.weight.lora_a",A),("output.weight.lora_b",B)]:
        rows,cols=M.shape
        header+=string(label)+struct.pack("<IQQIQ",2,cols,rows,0,offset)
        block=M.astype("<f4",copy=False).tobytes()
        block+=bytes((-len(block))%32)
        parts.append(block)
        offset+=len(block)
    with path.open("xb") as out:
        out.write(header+bytes((-len(header))%32))
        for part in parts:out.write(part)

def fit(train,valid,vocab,rank=8,epochs=4):
    """Sampled cross entropy on the correct answer token and 31 competing tokens.
    Fit both A and B. A maps the hidden vector to rank dimensions, B maps back
    to token deltas. No gradients flow into the underlying transformer.
    """
    rng=np.random.default_rng(9182)
    def combined(rows):return tuple(np.concatenate(x,axis=0) for x in zip(*rows))
    X,ids,L=combined(train)
    VX,Vid,VL=combined(valid)
    used=np.unique(np.r_[ids.ravel(),Vid.ravel()])
    ids,Vid=(np.searchsorted(used,x) for x in (ids,Vid))
    # Apply per-feature scale during optimization, fold into A before export.
    scale=np.maximum(0.05,np.sqrt(np.mean(X**2,axis=0)))
    X=X/scale
    VX=VX/scale
    d=X.shape[1]
    A=(rng.normal(0,1/np.sqrt(d),(rank,d))).astype(np.float32)
    B=np.zeros((len(used),rank),np.float32)
    ma,va,mb,vb=[np.zeros_like(x) for x in (A,A,B,B)]
    def objective():
        loss=correct=0
        for start in range(0,len(VX),256):
            s=slice(start,start+256)
            z=VL[s]+np.einsum('nr,nkr->nk',VX[s]@A.T,B[Vid[s]])
            z=z-z.max(axis=1,keepdims=True)
            loss+=float((np.log(np.exp(z).sum(axis=1))-z[:,0]).sum())
            correct+=int((z[:,0]>z[:,1:].max(axis=1)).sum())
        return {"sampled_loss":loss/len(VX),"next_token_top1":correct/len(VX)}
    before=objective()
    logs=[before]
    best=None
    step=0
    for epoch in range(epochs):
        order=rng.permutation(len(X))
        for off in range(0,len(order),192):
            idx=order[off:off+192]
            x,c=X[idx],ids[idx]
            h=x@A.T
            b=B[c]
            delta=np.einsum('nr,nkr->nk',h,b)
            z=L[idx]+delta
            p=np.exp(z-z.max(axis=1,keepdims=True))
            p/=p.sum(axis=1,keepdims=True)
            p[:,0]-=1
            # Small logit penalty limits drift away from pretrained behavior.
            g=(p+.025*delta/float(delta.shape[1]))/len(idx)
            ga=np.einsum('nk,nkr->nr',g,b).T@x
            gb=np.zeros_like(B)
            np.add.at(gb,c,g[:,:,None]*h[:,None,:])
            step+=1
            for val,grad,m,v,lr in [(A,ga,ma,va,.00018),(B,gb,mb,vb,.0012)]:
                m*=.9;m+=.1*grad
                v*=.999;v+=.001*grad**2
                val*=1-lr*.03
                val-=lr*(m/(1-.9**step))/(np.sqrt(v/(1-.999**step))+1e-7)
        # Avoid a few token rows dominating the vocabulary.
        B/=np.maximum(1,np.linalg.norm(B,axis=1,keepdims=True)/.20)
        ev=objective()
        logs.append(ev)
        if best is None or ev['sampled_loss']<best[0]:
            best=(ev['sampled_loss'],A.copy()/scale,B.copy(),epoch+1)
        print('Epoch',epoch+1,'development loss',round(ev['sampled_loss'],5),flush=True)
    full=np.zeros((vocab,rank),np.float32)
    full[used]=best[2]
    return best[1],full,{"epochs":logs,"chosen_epoch":best[3],"train_tokens":len(X),"validation_tokens":len(VX)}


# These fixed reference answers are never used for fitting or choosing an epoch.
# Their purpose is to exercise the reloaded adapter on unseen input, independently
# of the sampled-loss development score and the 45-question release comparison.
PROBES = (
    ("How many onto functions map a four-element set to a two-element set?",
     "Each input has two choices. Exclude the two constant maps to get 2^4 - 2 = 14."),
    ("A 7 F capacitor is charged to 4 V. How much energy is stored in joules?",
     "Use E = CV^2/2. Substituting gives 7 times 16 divided by 2, or 56 joules."),
)
DEV_FAMILIES = {"heat_modes", "covariance"}


def question_key(text):
    text = unicodedata.normalize('NFKC', text).casefold().replace('−', '-')
    return re.sub(r'\s+', ' ', text).strip().rstrip('?.!')


def template_key(text):
    return re.sub(r'[\d\W_]+', ' ', question_key(text)).strip()


def split_examples(rows, focus='all', limit=0):
    """Keep repeated templates together. Always reserve the release questions."""
    if limit and not 10 <= limit <= 1000:
        raise ValueError('Choose a limit from 10 to 1,000, or zero for all examples.')
    heldout, _ = load_questions()
    heldout += json.loads((HERE / 'math_levels.json').read_text(encoding='utf-8'))
    reserved = {template_key(r['question']) for r in heldout}
    reserved.update(template_key(q) for q, _ in PROBES)
    by_question = {}
    for row in rows:
        if not isinstance(row, dict) or not all(isinstance(row.get(k), str) and row[k].strip()
                                                for k in ('question', 'answer')):
            raise ValueError('Every example needs a question and a worked answer.')
        key = question_key(row['question'])
        if key in by_question or template_key(key) in reserved:
            raise ValueError('Duplicate or reserved evaluation question in training data.')
        by_question[key] = row
    if focus == 'verified':
        import verified_examples as verified
        rows = verified.examples()
        if any(by_question.get(question_key(row['question'])) != row for row in rows):
            raise ValueError('Restore the checked worked examples before using --focus verified.')
        size = min(limit or len(rows), len(rows))
        dev_count = max(2, size // 6)
        dev = [r for r in rows if verified.family(r) in DEV_FAMILIES][:dev_count]
        train = [r for r in rows if verified.family(r) not in DEV_FAMILIES][:size - len(dev)]
        return train, dev
    if focus != 'all':
        raise ValueError('Unknown training focus.')
    rows = list(rows)
    rng = np.random.default_rng(936)
    rng.shuffle(rows)
    size = min(limit or len(rows), len(rows))
    if not 10 <= size <= 1000:
        raise ValueError('Provide 10 to 1,000 examples.')
    from curriculum import family_index
    from verified_examples import FAMILIES
    families = {question_key(q): group for q, group in family_index().items()}
    groups = {}
    for row in rows:
        # The supplied data have true family IDs. For custom questions only,
        # group likely variants by ignoring numbers and punctuation.
        key = question_key(row['question'])
        group = families.get(key, ('custom', template_key(key)))
        groups.setdefault(group, []).append(row)
    dev, train = [], []
    domains = {}
    # Keep the same two advanced validation families as the focused split.
    def order(group):
        family = group[1]
        return 0 if family in DEV_FAMILIES else 2 if family in FAMILIES else 1
    for domain, family in sorted(groups, key=order):
        domains.setdefault(domain, []).append(groups[domain, family])
    # Rotate across domains instead of overrepresenting the largest one.
    while any(domains.values()):
        for batches in domains.values():
            if batches:
                group = batches.pop(0)
                (dev if len(dev) < max(2, len(rows)//8) else train).extend(group)
    if len(train) < 2:
        raise ValueError('Use more independent question templates for a disjoint split.')
    # Choose small runs from the full partition, so changing --limit cannot
    # move yesterday's training questions into today's development set.
    if size < len(rows):
        rng.shuffle(train)
        rng.shuffle(dev)
        dev_count = max(2, size // 8, size - len(train))
        return train[:size - dev_count], dev[:dev_count]
    return train, dev


def collect(model, rows, cache):
    samples = []
    cache.mkdir(parents=True, exist_ok=True)
    prefix = start_tutor.DIGEST + sha(HERE / 'features.py')
    for i, row in enumerate(rows):
        digest = hashlib.sha256((prefix + json.dumps(row, sort_keys=True)).encode()).hexdigest()
        target = cache / (digest + '.npz')
        if target.exists():
            with np.load(target, allow_pickle=False) as stored:
                values = tuple(stored[k] for k in ('X', 'ids', 'scores'))
        else:
            values = model.sample(row['question'], row['answer'])
            with tempfile.TemporaryDirectory(dir=cache) as folder:
                part = Path(folder) / 'sample.npz'
                np.savez(part, X=values[0], ids=values[1], scores=values[2])
                os.replace(part, target)
        X, ids, scores = values
        if (not 0 < len(X) <= 512 or X.shape != (len(X), model.width) or
                ids.shape != scores.shape or ids.shape != (len(X), K) or
                X.dtype != np.float32 or scores.dtype != np.float32 or ids.dtype != np.int32 or
                ids.min() < 0 or ids.max() >= model.vocab_size or
                not np.isfinite(X).all() or not np.isfinite(scores).all()):
            raise ValueError(f'Invalid feature cache. Delete {target.name} and rerun.')
        samples.append(values)
        print(f'Processed {i+1}/{len(rows)} worked examples', flush=True)
    return samples


def reload_check(model, path, A, B):
    """Confirm native adapter application and report independent token metrics."""
    def probe():
        return tuple(np.concatenate(x) for x in zip(*(model.sample(q, a, audit=True) for q, a in PROBES)))

    def stats(scores, nll):
        # Each row's second column is the true best non-target logit.
        margin = scores[:, 0] - scores[:, 1]
        return {'mean_nll': float(nll.mean()), 'top1_correct': int((margin > 0).sum()),
                'mean_target_margin': float(margin.mean())}

    print('Checking the baseline on independent worked answers...', flush=True)
    X, ids, before, baseline_nll = probe()
    model.activate(path)
    print('Checking the reloaded GGUF on the same answers...', flush=True)
    _, ids_after, after, candidate_nll = probe()
    if not np.array_equal(ids[:, 0], ids_after[:, 0]):
        raise RuntimeError('Token targets changed between measurements.')
    predicted = np.einsum('nr,nr->n', X @ A.T, B[ids[:, 0]])
    observed = after[:, 0] - before[:, 0]
    if not np.any(observed) or not np.allclose(predicted, observed, rtol=0.01, atol=0.001):
        raise RuntimeError('Native adapter effect did not match the exported projection.')
    return {'scope': 'Teacher-forced answer tokens only. No generated answers or release approval.',
            'questions': len(PROBES), 'tokens': len(X), 'baseline': stats(before, baseline_nll),
            'candidate': stats(after, candidate_nll),
            'max_abs_target_logit_change': float(np.max(np.abs(observed))),
            'max_abs_projection_error': float(np.max(np.abs(predicted - observed)))}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model', type=Path, default=os.getenv('LUMEN_MODEL'))
    p.add_argument('--runtime', type=Path, default=ROOT / 'llama.cpp')
    p.add_argument('--threads', type=int, default=12)
    p.add_argument('--limit', type=int, default=0, help='Optional subset size, at least 10')
    p.add_argument('--data', type=Path, default=HERE / 'train.jsonl')
    p.add_argument('--focus', choices=('all', 'verified'), default='all',
                   help='verified selects only the independently checked advanced examples')
    p.add_argument('--output-dir', type=Path, default=Path.home() / 'Lumen' / 'stem')
    p.add_argument('--test-reload', action='store_true',
                   help='Verify native LoRA reload and compare unseen token predictions')
    opt = p.parse_args()
    dest = opt.output_dir.expanduser().resolve()
    paths = [ROOT / start_tutor.FILE, ROOT / 'models' / start_tutor.FILE,
             Path.home() / 'Lumen' / 'models' / start_tutor.FILE]
    base = opt.model or next((f for f in paths if f.is_file()), paths[-1])
    if not base.is_file():
        raise SystemExit('Run the normal Qwen launcher once to get the model first.')
    if not 1 <= opt.threads <= 64:
        raise SystemExit('Threads must be between 1 and 64.')
    raw = opt.data.read_bytes()
    rows = [json.loads(s) for s in raw.decode('utf-8').splitlines() if s.strip()]
    train, dev = split_examples(rows, opt.focus, opt.limit)
    print(f'Using {len(train)} training and {len(dev)} development examples.', flush=True)
    start_tutor.verify(base)
    candidate = dest / 'reader-head.gguf'
    dest.mkdir(parents=True, exist_ok=True)
    with Features(base, opt.runtime.resolve(), opt.threads) as model, tempfile.TemporaryDirectory(dir=dest) as temp:
        if (model.arch, model.width, model.vocab_size) != ('qwen4exp', 2048, 248320):
            raise RuntimeError('This is not the expected Qwen 4 projection.')
        feats = collect(model, train + dev, dest / 'features')
        A, B, metrics = fit(feats[:len(train)], feats[len(train):], model.vocab_size)
        partial = Path(temp) / 'train.gguf'
        gguf(partial, model.arch, A, B)
        if opt.test_reload:
            metrics['reload_check'] = reload_check(model, partial, A, B)
            print(json.dumps(metrics['reload_check'], allow_nan=False), flush=True)
        if candidate.exists():
            previous = dest / ('reader-head-' + sha(candidate)[:16] + '.gguf')
            if not previous.exists():
                os.replace(candidate, previous)
        os.replace(partial, candidate)
    split = json.dumps([train, dev], sort_keys=True).encode()
    metrics.update(adapter_sha256=sha(candidate), model_sha256=start_tutor.DIGEST,
                   focus=opt.focus, examples=len(train) + len(dev),
                   dataset_sha256=hashlib.sha256(raw).hexdigest(),
                   split_sha256=hashlib.sha256(split).hexdigest(),
                   development_examples=len(dev), created=int(time.time()))
    if opt.focus == 'verified':
        metrics['development_families'] = sorted(DEV_FAMILIES)
    write_json(dest / 'fit-report.json', metrics)
    print('Candidate created:', candidate)
    print('This is a training result only. Run Compare-STEM before using it.')


if __name__ == '__main__':
    main()
