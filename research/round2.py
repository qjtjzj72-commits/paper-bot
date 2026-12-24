"""여러 전략을 같은 조건으로 겨루게 해요. 신호는 그날 종가까지만 보고, 거래는 다음 날 시가에 해요.
가격 원본은 저장소에 남기지 않고 결과만 남겨요."""
import json,math,time,urllib.request
from datetime import datetime,timezone,timedelta
import numpy as np
UA={'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131 Safari/537.36'}
OUT=[]
def say(*a):
    s=' '.join(str(x) for x in a); print(s,flush=True); OUT.append(s)
def load(sym):
    for k in range(4):
        try:
            u=f'https://query1.finance.yahoo.com/v8/finance/chart/{sym}?period1=1072915200&period2={int(time.time())}&interval=1d&events=div'
            r=json.loads(urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=40).read())['chart']['result'][0]
            q=r['indicators']['quote'][0]; adj=r['indicators']['adjclose'][0]['adjclose']; tz=r['meta']['gmtoffset']; rows={}
            for i,t in enumerate(r['timestamp']):
                v=[q[x][i] for x in ('open','high','low','close')]+[adj[i]]
                if None in v or min(v)<=0: continue
                f=v[4]/v[3]; o,h,l,c=[x*f for x in v[:4]]
                rows[datetime.fromtimestamp(t+tz,timezone.utc).strftime('%Y%m%d')]=(o,max(h,o,c),min(l,o,c),c)
            time.sleep(.3); return rows
        except Exception as e: err=e; time.sleep(3)
    say('못 받음',sym,repr(err)[:80]); return {}
US='SPY QQQ TQQQ UPRO SOXL SMH XLE XLV XLF XLU XLK XLP XLI IWM EEM EWY EFA GLD TLT IEF SHY DBC SSO QLD'.split()
KR='069500 122630 252670 229200 233740 251340 114800 379810 133690 091160 305720'.split()
D={s:load(s) for s in US}; D.update({s:load(s+'.KS') for s in KR})
for s,r in D.items():
    if r: say(s,min(r),max(r),len(r))
class M:
    def __init__(s,codes):
        days=sorted(set.intersection(*[set(D[c]) for c in codes])); s.d=days; s.i={c:k for k,c in enumerate(codes)}; a=np.array([[D[c][d] for c in codes] for d in days]); s.o,s.h,s.l,s.c=a[:,:,0],a[:,:,1],a[:,:,2],a[:,:,3]; s.codes=codes
    def ma(s,c,n,i): return s.c[i-n+1:i+1,s.i[c]].mean()
    def ret(s,c,n,i): return s.c[i,s.i[c]]/s.c[i-n,s.i[c]]-1
    def vol(s,c,n,i):
        x=np.diff(np.log(s.c[i-n:i+1,s.i[c]])); return x.std()*math.sqrt(252)
def rsi(x):
    d=np.diff(x); u=d[d>0].sum(); n=-d[d<0].sum(); return 100*u/(u+n) if u+n else 50
def run(m,f,cost,start=260,cash=.02,every=None):
    n=len(m.codes); w=np.zeros(n); v=1.; V=[];T=[];tr=0; day=cash/252; st={}
    for i in range(start,len(m.d)-1):
        t=f(m,i,w,st); v*=1+(w*(m.o[i+1]/m.c[i]-1)).sum()
        if t is not None:
            nw=np.zeros(n)
            for c,x in t.items(): nw[m.i[c]]=x
            ch=np.abs(nw-w).sum()
            if ch>.02: v*=1-ch*cost; tr+=1; w=nw
        g=m.c[i+1]/m.o[i+1]; b=1+(w*(g-1)).sum()+(1-w.sum())*day; v*=b
        V.append(v);T.append(m.d[i+1])
    return T,V,tr
def stat(T,V,a='0',z='9'):
    k=[i for i,t in enumerate(T) if a<=t<=z]
    if len(k)<200: return None
    x=np.array([V[k[0]-1] if k[0] else 1.]+[V[i] for i in k]); r=np.diff(x)/x[:-1]; y=len(r)/250; dd=(x/np.maximum.accumulate(x)-1).min()
    return x[-1]**0*((x[-1]/x[0])**(1/y)-1)*100,dd*100,(r.mean()*250-.02)/(r.std()*math.sqrt(250)+1e-9)
def show(name,T,V,tr):
    s=[stat(T,V),stat(T,V,'0','20181231'),stat(T,V,'20190101','20221231'),stat(T,V,'20230101')]
    say(f'{name:34}',T[0][:6],' | '.join('      -       ' if x is None else f'{x[0]:6.1f}% {x[1]:4.0f} sh{x[2]:5.2f}' for x in s),f'거래 {tr/(len(T)/250):.0f}/년')
def month_end(m,i): return m.d[i][:6]!=m.d[i+1][:6]
def week_end(m,i):
    a,b=[datetime.strptime(m.d[k],'%Y%m%d') for k in (i,i+1)]; return a.isocalendar()[:2]!=b.isocalendar()[:2]
def go(name,codes,f,cost,**k):
    if any(not D.get(c) for c in codes): return
    m=M(codes); show(name,*run(m,f,cost,**k)); return m
hold=lambda c:(lambda m,i,w,s:{c:1} if w.sum()==0 else None)
def trend(sig,lev,n,buf=.0,safe=None,both=None):
    def f(m,i,w,s):
        p,a=m.c[i,m.i[sig]],m.ma(sig,n,i); on=s.get('on',False); new=p>a*(1+buf) if not on else p>a*(1-buf); s['on']=new
        if new==on and w.sum()>0: return None
        return {lev:1} if new else ({safe:1} if safe else {})
    return f
def voltgt(sig,lev,mult,tgt,n=20,trendn=200):
    def f(m,i,w,s):
        if trendn and m.c[i,m.i[sig]]<m.ma(sig,trendn,i): return {} if w.sum() else None
        t=min(1,tgt/(m.vol(sig,n,i)*mult)); return {lev:t} if abs(t-w[m.i[lev]])>.15 else None
    return f
def mom(pool,top,looks,when,absc=True,risk=None):
    def f(m,i,w,s):
        if not when(m,i): return None
        sc={c:np.mean([m.ret(c,l,i) for l in looks]) for c in pool}
        b=[c for c in sorted(pool,key=lambda c:-sc[c])[:top] if not absc or sc[c]>0]; t={c:1/top for c in b}
        return {c:t.get(c,0) for c in m.codes}
    return f
U=.0027; K=.0004
A='QQQ SMH XLE XLV XLF XLU XLK XLP XLI IWM EEM EWY GLD TLT'.split()
say('\n이름 / 시작 / 전체 | ~2018 | 2019~2022 | 2023~   (1년 수익률, 최대 하락, 위험 대비)')
R={}
def keep(name,codes,f,cost,**k):
    m=M(codes); T,V,tr=run(m,f,cost,**k); show(name,T,V,tr); R[name]=(dict(zip(T,V)),tr)
def volx(sig,lev,mult,tgt,n=20,gap=.15,stop=0):
    def f(m,i,w,s):
        t=min(1,tgt/(m.vol(sig,n,i)*mult)); return {lev:t} if abs(t-w[m.i[lev]])>gap else None
    return f
for n in (10,20,40,60):
    for tg in (.3,.4): keep(f'TQQQ 변동성{tg:.0%} {n}일',['QQQ','TQQQ'],volx('QQQ','TQQQ',3,tg,n),U)
for g in (.1,.25): keep(f'TQQQ 변동성40% 20일 간격{g}',['QQQ','TQQQ'],volx('QQQ','TQQQ',3,.4,20,g),U)
keep('UPRO 변동성40% 20일',['SPY','UPRO'],volx('SPY','UPRO',3,.4),U); keep('SOXL 변동성40% 20일',['SMH','SOXL'],volx('SMH','SOXL',3,.4),U)
keep('122630 변동성40% 20일',['069500','122630'],volx('069500','122630',2,.4),K)
def lmom(pool,sig,top,looks,tgt):
    def f(m,i,w,s):
        if not month_end(m,i): return None
        sc={c:np.mean([m.ret(sig.get(c,c),l,i) for l in looks]) for c in pool}; b=[c for c in sorted(pool,key=lambda c:-sc[c])[:top] if sc[c]>0]
        t={c:min(1/top,tgt/top/m.vol(c,20,i)) for c in b}; return {c:t.get(c,0) for c in m.codes}
    return f
P='TQQQ SOXL UPRO GLD TLT'.split(); SG={'TQQQ':'QQQ','SOXL':'SMH','UPRO':'SPY'}
for top in (1,2): keep(f'레버5 신호는 본주 상위{top} 변동성45%',P+['QQQ','SMH','SPY'],lmom(P,SG,top,[21,63,126],.45),U)
keep('ETF14 상위3 3·6·12달',A,mom(A,3,[63,126,252],month_end),U)
keep('추세 122630 60일',['069500','122630'],trend('069500','122630',60,.01),K)
keep('추세 122630 60일 변동성',['069500','122630'],lambda m,i,w,s:(lambda on,t:({'122630':t} if on and abs(t-w[1])>.15 else ({} if not on and w.sum() else None)))(m.c[i,0]>m.ma('069500',60,i),min(1,.4/(m.vol('069500',20,i)*2))),K)
keep('보유 QQQ',['QQQ','TQQQ'],hold('QQQ'),U); keep('보유 SPY',['SPY','TQQQ'],hold('SPY'),U)
FX=load('KRW=X')
def combo(name,parts,reb=1):
    ds=sorted(set.intersection(*[set(R[p][0]) for p in parts])); w=np.array(list(parts.values()),float); x=w.copy(); V=[]
    for k in range(1,len(ds)):
        g=np.array([R[p][0][ds[k]]/R[p][0][ds[k-1]] for p in parts]); x=x*g
        if reb and ds[k][4:6]!=ds[k-1][4:6] and int(ds[k][4:6]) in (1,4,7,10): x=w*x.sum()*(1-.0003)
        V.append(x.sum())
    show(name,ds[1:],V,0)
say('--- 섞기 (석 달마다 비중 다시 맞춤)')
T1='TQQQ 변동성40% 20일'; T2='레버5 신호는 본주 상위2 변동성45%'; T3='추세 122630 60일 변동성'; T4='ETF14 상위3 3·6·12달'
combo('TQQQ변동성 50 + 레버5 30 + 코스피 20',{T1:.5,T2:.3,T3:.2}); combo('각 3분의 1',{T1:.334,T2:.333,T3:.333}); combo('TQQQ변동성 40 + ETF14 30 + 코스피 30',{T1:.4,T4:.3,T3:.3}); combo('TQQQ변동성 60 + 코스피 40',{T1:.6,T3:.4}); combo('네 가지 25씩',{T1:.25,T2:.25,T3:.25,T4:.25})
combo('비교: 보유 QQQ (같은 기간)',{'보유 QQQ':1}); combo('비교: 보유 SPY (같은 기간)',{'보유 SPY':1})
import itertools
ds=sorted(set.intersection(*[set(R[p][0]) for p in (T1,T2,T3,T4)])); X=np.array([[R[p][0][d] for d in ds] for p in (T1,T2,T3,T4)]); say('함께 움직이는 정도',np.round(np.corrcoef(np.diff(np.log(X))),2).tolist())
say('--- 장중 대응: 전날 종가보다 많이 내리면 그날 바로 팔고 다음 날 다시 사기 (TQQQ)')
m=M(['QQQ','TQQQ']); o,h,l,c=m.o[:,1],m.h[:,1],m.l[:,1],m.c[:,1]
for st in (0,.05,.08,.12):
    v=1;V=[];T=[];tr=0;inn=True;w=1
    for i in range(260,len(c)-1):
        t=min(1,.4/(m.vol('QQQ',20,i)*3))
        if abs(t-w)>.15: v*=1-abs(t-w)*U; w=t;tr+=1
        if st and l[i+1]<=c[i]*(1-st):
            x=min(o[i+1],c[i]*(1-st))*.998; v*=(1+w*(x/c[i]-1))*(1-2*w*U); tr+=2
        else: v*=1+w*(c[i+1]/c[i]-1)
        V.append(v);T.append(m.d[i+1])
    show(f'손절 {st:.0%}',T,V,tr)
say('--- 시간봉 2년: 국내·미국 장중 전략')
def hours(sym):
    try:
        r=json.loads(urllib.request.urlopen(urllib.request.Request(f'https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=729d&interval=60m',headers=UA),timeout=40).read())['chart']['result'][0]; q=r['indicators']['quote'][0]; g=r['meta']['gmtoffset']; d={}
        for i,t in enumerate(r['timestamp']):
            if None in (q['open'][i],q['close'][i],q['high'][i],q['low'][i]): continue
            d.setdefault(datetime.fromtimestamp(t+g,timezone.utc).strftime('%Y%m%d'),[]).append((q['open'][i],q['high'][i],q['low'][i],q['close'][i]))
        return [(k,v) for k,v in sorted(d.items()) if len(v)>=6]
    except Exception as e: say(sym,repr(e)[:80]); return []
for sym,cost in (('122630.KS',.0005),('233740.KS',.0005),('252670.KS',.0008),('TQQQ',U),('SOXL',U),('TQQQ',.0005)):
    B=hours(sym); 
    if not B: continue
    for nm,fn in {'첫 1시간 오르면 끝까지':lambda b,p:(b[0][3],b[-1][3]) if b[0][3]>b[0][0] else None,'첫 1시간 내리면 반등 노리기':lambda b,p:(b[0][3],b[-1][3]) if b[0][3]<b[0][0] else None,'첫 1시간 고점 돌파':lambda b,p:next(((x[3],b[-1][3]) for x in b[1:-1] if x[3]>b[0][1]),None),'낮 흐름 따라 마지막 1시간':lambda b,p:(b[-2][3],b[-1][3]) if b[-2][3]>p else None}.items():
        v=1;V=[1];n=0
        for k in range(1,len(B)):
            z=fn(B[k][1],B[k-1][1][-1][3])
            if z: v*=z[1]/z[0]*(1-2*cost); n+=1
            V.append(v)
        half=len(V)//2; V=np.array(V); say(f'{sym:10} 비용{cost:.2%} {nm:16}',f'전체 {(V[-1]-1)*100:6.1f}%  앞 {(V[half]-1)*100:6.1f}%  뒤 {(V[-1]/V[half]-1)*100:6.1f}%  최대하락 {(V/np.maximum.accumulate(V)-1).min()*100:.0f}%  거래 {n}일/{len(B)}')
    say(f'{sym:10} 그냥 보유 {(B[-1][1][-1][3]/B[0][1][0][0]-1)*100:.0f}%')
open('research/result2.txt','w').write('\n'.join(OUT))
