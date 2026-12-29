"""Walk-forward test of prediction-site and small AI methods not in all_methods.py (every pick uses earlier draws only).

Usage: python site_methods.py scores.json   (writes each method's scores for the next draw)
"""
import sys,json,time,math,warnings
warnings.filterwarnings("ignore")
import numpy as np, lotto_lib as L
from datetime import date
from itertools import combinations
t0=time.time(); D=L.load_draws(); T=len(D); N=42
Y=np.zeros((T+1,N),np.float32)
for i,d in enumerate(D): Y[i,np.array(d["main"])-1]=1
wd=np.array([0 if date.fromisoformat(d["date"]).weekday() in(6,0,1) else 1 for d in D]+[1]) # next = Thursday
B=np.array([d["bonus"] for d in D])
C=np.vstack([np.zeros(N),np.cumsum(Y[:T],0)])      # C[t]=counts before draw t
def win(t,w): return (C[t]-C[max(0,t-w)])/min(w,max(t,1))
# features for each (draw t, number)
F=[];gap=np.zeros(N);ew=np.full(N,1/7);ew2=np.full(N,1/7);wdc=np.ones((2,N));co=np.ones((N,N));fol=np.ones((N,N));tri={}
S={k:np.zeros((T+1,N)) for k in("ewma_fast","ewma_slow","fluctuation_delta","pair_plus_hot","triplets","chain_follow","delta_gaps")}
gapc=np.ones(N)  # counts of differences between neighbouring sorted numbers (delta system)
for t in range(T+1):
    last=np.flatnonzero(Y[t-1]) if t else np.array([],int)
    nb=np.zeros(N)
    for x in last:
        if x>0: nb[x-1]+=1
        if x<41: nb[x+1]+=1
    cs=co[last].sum(0)/(C[t]+7) if t else np.ones(N)
    fs=fol[last].sum(0)/(C[t]+7) if t else np.ones(N)
    F.append(np.stack([win(t,10),win(t,50),win(t,200),C[t]/max(t,1),np.log1p(gap),Y[t-1] if t else np.zeros(N),nb,wdc[wd[t]]/wdc[wd[t]].sum()*6,cs,fs,ew],1))
    S["ewma_fast"][t]=ew;S["ewma_slow"][t]=ew2;S["fluctuation_delta"][t]=win(t,20)-C[t]/max(t,1)
    S["pair_plus_hot"][t]=cs/cs.std()+win(t,50)/max(win(t,50).std(),1e-9);S["chain_follow"][t]=fs
    sc=np.zeros(N)
    for a,b in combinations(last,2): 
        v=tri.get((a,b)); 
        if v is not None: sc+=v
    S["triplets"][t]=sc+1e-6*C[t]
    if t: # delta system: numbers reachable from last draw by the most usual gaps
        for x in last:
            for y in range(N):
                if y!=x: S["delta_gaps"][t,y]+=gapc[abs(y-x)]
    if t==T: break
    y=Y[t]; g=np.flatnonzero(y)
    for a,b in combinations(g,2):
        co[a,b]+=1;co[b,a]+=1;tri.setdefault((a,b),np.zeros(N))[g]+=1
    for a in last: fol[a,g]+=1
    for a,b in zip(g,g[1:]): gapc[b-a]+=1
    wdc[wd[t]]+=y; gap=np.where(y>0,0,gap+1); ew=.95*ew+.05*y; ew2=.995*ew2+.005*y
F=np.array(F,np.float32)
def train(X,y,h,seed=0,ep=6):
    r=np.random.default_rng(seed); mu,sd=X.mean(0),X.std(0)+1e-6; X=((X-mu)/sd).astype(np.float32); n,f=X.shape
    P=[r.normal(0,.1,(f,h)).astype(np.float32),np.zeros(h,np.float32),r.normal(0,.1,h).astype(np.float32)] if h else [np.zeros(f,np.float32)]
    P.append(np.full(1,-1.79,np.float32)); m=[np.zeros_like(q) for q in P]; v=[np.zeros_like(q) for q in P]; k=0
    fw=lambda X:(lambda H:(H,H@P[2]+P[3]))(np.tanh(X@P[0]+P[1])) if h else (None,X@P[0]+P[1])
    for e in range(ep):
        o=r.permutation(n)
        for i in range(0,n,1024):
            j=o[i:i+1024];x=X[j];H,z=fw(x);g=(1/(1+np.exp(-z))-y[j])/len(j)
            if h: gh=np.outer(g,P[2])*(1-H*H); G=[x.T@gh,gh.sum(0),H.T@g,g.sum(keepdims=True)]
            else: G=[x.T@g,g.sum(keepdims=True)]
            k+=1
            for q in range(len(P)):
                G[q]=G[q]+1e-4*P[q]*(q!=len(P)-1); m[q]=.9*m[q]+.1*G[q]; v[q]=.999*v[q]+.001*G[q]**2
                P[q]=P[q]-.002*(m[q]/(1-.9**k))/(np.sqrt(v[q]/(1-.999**k))+1e-8)
    return lambda Z:fw(((Z-mu)/sd).astype(np.float32))[1]
mk={"ai_logistic":0,"ai_neural_net":16}
START=500; STEP=250
def fit(nm,s):
    e=min(s+STEP,T+1); m=train(F[100:s].reshape(-1,F.shape[2]),Y[100:s].reshape(-1),mk[nm])
    return nm,s,e,m(F[s:e].reshape(-1,F.shape[2])).reshape(-1,N)
for nm in mk:S[nm]=np.zeros((T+1,N))
for nm,s,e,p in (fit(n,s) for n in mk for s in range(START,T+1,STEP)): S[nm][s:e]=p
rng=np.random.default_rng(1);S["RANDOM control"]=rng.random((T+1,N))
print("draws tested",T-START,"chance = 0.857 per 6 numbers; real edge needs z > ~3")
for nm,s in S.items():
    o=np.argsort(-(s+1e-9*rng.random(s.shape)),1); r=[]
    for k in(6,18):
        h=np.take_along_axis(Y[START:T],o[START:T,:k],1).sum(1);mu=k/7;sd=math.sqrt(k*(1/7)*(6/7)*((42-k)/41))
        r.append("top%d: %.3f z=%+.1f"%(k,h.mean(),(h.mean()-mu)/sd*math.sqrt(len(h))))
    print("%-18s"%nm," | ".join(r)," next:",sorted((o[T,:12]+1).tolist()))
json.dump({k:v[T].tolist() for k,v in S.items()},open(sys.argv[1],"w"))
print(round(time.time()-t0),"s")
