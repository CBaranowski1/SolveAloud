"""Train a small reversible output-projection LoRA on a frozen local Q4_K_M.
Only the command-line entry point opens the user's model or writes user files.
"""
import argparse
import hashlib
import json
import os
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
from features import Features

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
            correct+=int((z.argmax(axis=1)==0).sum())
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

def collect(base, runtime, rows, cache, threads):
    samples=[]
    cache.mkdir(parents=True,exist_ok=True)
    prefix=start_tutor.DIGEST+sha(HERE/'features.py')
    with Features(base,runtime,threads) as model:
        if (model.arch,model.width,model.vocab_size)!=('qwen4exp',2048,248320):
            raise RuntimeError('This is not the expected Qwen 4 projection.')
        for i,row in enumerate(rows):
            digest=hashlib.sha256((prefix+json.dumps(row,sort_keys=True)).encode()).hexdigest()
            target=cache/(digest+'.npz')
            if target.exists():
                with np.load(target,allow_pickle=False) as stored:
                    values=tuple(stored[k] for k in ('X','ids','scores'))
            else:
                values=model.sample(row['question'],row['answer'])
                part=target.with_suffix('.partial')
                with part.open('wb') as f:np.savez(f,X=values[0],ids=values[1],scores=values[2])
                os.replace(part,target)
            samples.append(values)
            print('Processed {}/{} worked examples'.format(i+1,len(rows)),flush=True)
        return samples,model.vocab_size

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model',type=Path,default=os.getenv('LUMEN_MODEL'))
    p.add_argument('--runtime',type=Path,default=ROOT/'llama.cpp')
    p.add_argument('--threads',type=int,default=12)
    p.add_argument('--limit',type=int,default=0,help='Optional test subset, at least 10')
    p.add_argument('--data',type=Path,default=HERE/'train.jsonl')
    opt=p.parse_args()
    home=Path.home()/'Lumen'
    dest=home/'stem'
    paths=[ROOT/start_tutor.FILE,ROOT/'models'/start_tutor.FILE,home/'models'/start_tutor.FILE]
    base=opt.model or next((f for f in paths if f.is_file()),paths[-1])
    if not base.is_file():raise SystemExit('Run the normal Qwen launcher once to get the model first.')
    if not 1<=opt.threads<=64:raise SystemExit('Threads must be between 1 and 64.')
    start_tutor.verify(base)
    lines=[json.loads(s) for s in opt.data.read_text(encoding='utf-8').splitlines() if s.strip()]
    rng=np.random.default_rng(936)
    rng.shuffle(lines)
    if opt.limit:lines=lines[:opt.limit]
    if not 10<=len(lines)<=1000:raise SystemExit('Provide 10 to 1,000 examples.')
    feats,vocab=collect(base,opt.runtime.resolve(),lines,dest/'features',opt.threads)
    held=max(2,len(feats)//8)
    A,B,metrics=fit(feats[held:],feats[:held],vocab)
    candidate=dest/'reader-head.gguf'
    with tempfile.TemporaryDirectory(dir=dest) as temp:
        partial=Path(temp)/'train.gguf'
        gguf(partial,'qwen4exp',A,B)
        if candidate.exists():
            previous=dest/('reader-head-'+sha(candidate)[:16]+'.gguf')
            if not previous.exists():os.replace(candidate,previous)
        os.replace(partial,candidate)
    metrics.update(adapter_sha256=sha(candidate),model_sha256=start_tutor.DIGEST,examples=len(lines),
                   dataset_sha256=sha(opt.data),development_examples=held,created=int(time.time()))
    (dest/'fit-report.json').write_text(json.dumps(metrics,indent=2),encoding='utf-8')
    print('Candidate created:',candidate)
    print('This is a training result only. Run Compare-STEM before using it.')
if __name__=='__main__':main()
