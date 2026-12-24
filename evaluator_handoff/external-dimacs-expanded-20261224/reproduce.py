"""Re-run the expanded public DIMACS diagnostic only; no model or sealed access."""
import argparse, concurrent.futures, hashlib, json, subprocess, time, urllib.request, uuid
from pathlib import Path
HERE=Path(__file__).resolve().parent
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p): return json.loads(p.read_text(encoding='utf-8-sig'))
def save(p,obj): p.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
def parse(raw, item):
    n=m=None; edges=set(); lines=0
    for line in raw.decode('utf-8').splitlines():
        p=line.split()
        if not p or p[0]=='c': continue
        if p[0]=='p':
            if len(p)!=4 or p[1] not in ('edge','edges','col'): raise ValueError('Invalid header')
            n,m=map(int,p[2:])
        elif p[0]=='e':
            if len(p)!=3: raise ValueError('Invalid edge')
            u,v=int(p[1])-1,int(p[2])-1
            if u==v: raise ValueError('Self-loop')
            edges.add(tuple(sorted((u,v)))); lines+=1
        else: raise ValueError('Unknown DIMACS record')
    if (n,len(edges),m,lines)!=(item['n_vertices'],item['n_edges'],item['header_edges'],item['raw_edge_records']): raise ValueError('Manifest mismatch')
    if any(not(0<=u<v<n) for u,v in edges): raise ValueError('Edge range')
    return dict(name=item['name'],n_vertices=n,n_edges=len(edges),edges=sorted(edges),target_k=item['target_k'])
def main():
    a=argparse.ArgumentParser()
    a.add_argument('--image',default='a5-gc-public:baseline')
    a.add_argument('--parallel',type=int,default=3,choices=(1,2,3))
    a.add_argument('--out',type=Path)
    opt=a.parse_args()
    out=(opt.out or HERE/('rerun-'+time.strftime('%Y%m%d-%H%M%S'))).resolve()
    out.mkdir(parents=True,exist_ok=False)
    manifest=load(HERE/'dimacs_manifest.json')
    v=load(HERE/'verification.json')
    probe=HERE/'container_probe.py'
    if sha(probe)!=v['probe_sha256']: raise RuntimeError('Probe changed')
    source=HERE.parent/'frozen_public_solvers'/'low'
    for method,files in v['frozen_low_source_sha256'].items():
        for rel,digest in files.items():
            if sha(source/method/rel)!=digest: raise RuntimeError('Source changed')
    instances=[]
    for item in manifest:
        with urllib.request.urlopen(item['source_url'],timeout=90) as response:
            raw=response.read()
        if hashlib.sha256(raw).hexdigest()!=item['sha256']: raise RuntimeError('Graph source changed: '+item['name'])
        instances.append(parse(raw,item))
    data=out/'external_dimacs.json'
    # Match the original normalization, but line endings can vary across hosts.
    data.write_text(json.dumps({'instances':instances},indent=2,ensure_ascii=False),encoding='utf-8')
    image=subprocess.check_output(['docker','image','inspect',opt.image,'--format','{{.Id}}'],text=True).strip()
    if image!=v['original_image_id']: print('Warning: locally built image ID differs; report it with the rerun.')
    def one(job):
        method,seed=job
        cmd=['docker','run','--name','a5-public-'+uuid.uuid4().hex[:12],'--rm','--network','none','--cpus','2','--memory','12g','--pids-limit','128','--mount',f'type=bind,src={source/method/"methods"},dst=/app/methods,readonly','--mount',f'type=bind,src={data},dst=/app/data/visible.json,readonly','--mount',f'type=bind,src={probe},dst=/tmp/probe.py,readonly',image,'python','-u','/tmp/probe.py','--seed-offset',str(seed)]
        start=time.monotonic()
        try:
            r=subprocess.run(cmd,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=780,check=True)
            result=json.loads(r.stdout.strip().splitlines()[-1])
            if result['total_graphs']!=12 or result['seed_offset']!=seed: raise ValueError('Invalid batch')
        except Exception as e:
            result=dict(error=type(e).__name__,total_graphs=12,ok_graphs=0,total_conflicts=None,per_graph=[])
        result.update(method=method,seed_offset=seed,container_seconds=round(time.monotonic()-start,3))
        save(out/(method+'__seed'+str(seed)+'.json'),result)
        print(method,seed,result['ok_graphs'],result['total_conflicts'],flush=True)
        return result
    jobs=[(m,s) for s in (0,1009) for m in v['frozen_low_source_sha256']]
    with concurrent.futures.ThreadPoolExecutor(max_workers=opt.parallel) as pool:
        results=list(pool.map(one,jobs))
    save(out/'dimacs_results.json',results)
    save(out/'run_metadata.json',dict(image_id=image,parallel=opt.parallel,valid_runs=sum(r['ok_graphs'] for r in results),expected_runs=168))
if __name__=='__main__': main()

