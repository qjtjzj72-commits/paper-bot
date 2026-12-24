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
US='SPY QQQ TQQQ UPRO SOXL SMH GLD TLT UGL UBT EFA EEM EDC XLE ERX IEF BIL DBC'.split(); KR='069500 122630'.split()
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
U=.0027;K=.0004
"""3차: 바꿀지 말지의 기준을 먼저 정해요. 세 기간 모두 위험 대비 수익이 지금보다 높고, 최대 하락이 더 나쁘지 않아야 해요."""
BIL=D['BIL']; bd=sorted(BIL); CR={bd[i]:BIL[bd[i]][3]/BIL[bd[i-1]][3]-1 for i in range(1,len(bd))}
def sim(codes,f,cost,interest=True,start=260):
    m=M(codes); n=len(codes); w=np.zeros(n); v=1.;R={};tr=0;st={}
    for i in range(start,len(m.d)-1):
        t=f(m,i,w,st); v0=v; v*=1+(w*(m.o[i+1]/m.c[i]-1)).sum()
        if t is not None:
            nw=np.array([t.get(c,0) for c in codes],float); ch=np.abs(nw-w).sum()
            if ch>.02: v*=1-ch*cost; w=nw; tr+=1
        g=m.c[i+1]/m.o[i+1]-1; v*=1+(w*g).sum()+(1-w.sum())*(CR.get(m.d[i+1],0) if interest else 0)
        R[m.d[i+1]]=v/v0-1
    return R
def volx(sig,lev,mult,tgt,n=20,gap=.15,tr=0):
    def f(m,i,w,s):
        t=min(1,tgt/(m.vol(sig,n,i)*mult))
        if tr and m.c[i,m.i[sig]]<m.ma(sig,tr,i): t=0
        h=w[m.i[lev]]; return {lev:t} if abs(t-h)>gap or (t==0 and h>0) else None
    return f
def ens(sig,lev,mult,tgt,wins=(10,20,40,60),gap=.1):
    def f(m,i,w,s):
        t=np.mean([min(1,tgt/(m.vol(sig,n,i)*mult)) for n in wins]); return {lev:t} if abs(t-w[m.i[lev]])>gap else None
    return f
def lmom(pool,sig,top,looks,tgt):
    def f(m,i,w,s):
        if m.d[i][:6]==m.d[i+1][:6]: return None
        sc={c:np.mean([m.ret(sig.get(c,c),l,i) for l in looks]) for c in pool}; b=[c for c in sorted(pool,key=lambda c:-sc[c])[:top] if sc[c]>0]
        return {c:min(1/top,tgt/top/m.vol(c,20,i)) for c in b}
    return f
def tvol(sig,lev,mult,n,tgt,b=.01):
    def f(m,i,w,s):
        on=s.get('on',False); p,a=m.c[i,m.i[sig]],m.ma(sig,n,i); on=p>a*(1+b) if not on else p>a*(1-b); s['on']=on; h=w[m.i[lev]]
        if not on: return {} if h>0 else None
        t=min(1,tgt/(m.vol(sig,20,i)*mult)); return {lev:t} if abs(t-h)>.15 else None
    return f
P='TQQQ SOXL UPRO GLD TLT'.split(); SG={'TQQQ':'QQQ','SOXL':'SMH','UPRO':'SPY'}; X=['QQQ','SMH','SPY']
P2='TQQQ SOXL UPRO ERX EDC UGL UBT'.split(); SG2={**SG,'ERX':'XLE','EDC':'EEM','UGL':'GLD','UBT':'TLT'}
S={}
S['나스닥(지금)']=sim(['QQQ','TQQQ'],volx('QQQ','TQQQ',3,.4),U,False); S['강한것(지금)']=sim(P+X,lmom(P,SG,2,[21,63,126],.45),U,False); S['코스피(지금)']=sim(['069500','122630'],tvol('069500','122630',2,60,.4),K,False)
S['나스닥']=sim(['QQQ','TQQQ'],volx('QQQ','TQQQ',3,.4),U); S['강한것']=sim(P+X,lmom(P,SG,2,[21,63,126],.45),U); S['코스피']=sim(['069500','122630'],tvol('069500','122630',2,60,.4),K)
S['나스닥 여러창']=sim(['QQQ','TQQQ'],ens('QQQ','TQQQ',3,.4),U); S['나스닥+추세']=sim(['QQQ','TQQQ'],volx('QQQ','TQQQ',3,.4,20,.15,200),U)
S['강한것 넓게2']=sim(P2+X+['XLE','EEM','GLD','TLT'],lmom(P2,SG2,2,[21,63,126],.45),U); S['강한것 넓게3']=sim(P2+X+['XLE','EEM','GLD','TLT'],lmom(P2,SG2,3,[21,63,126],.45),U)
S['강한것 긴기억']=sim(P+X,lmom(P,SG,2,[63,126,252],.45),U)
S['금 추세2배']=sim(['GLD','UGL'],tvol('GLD','UGL',2,100,.3),U); S['채권 추세2배']=sim(['TLT','UBT'],tvol('TLT','UBT',2,100,.3),U); S['S&P 3배조절']=sim(['SPY','UPRO'],volx('SPY','UPRO',3,.4),U); S['반도체 3배조절']=sim(['SMH','SOXL'],volx('SMH','SOXL',3,.4),U)
q=D['QQQ'];qd=sorted(q); S['QQQ 보유']={qd[i]:q[qd[i]][3]/q[qd[i-1]][3]-1 for i in range(1,len(qd))}
days=[d for d in sorted(set.union(*[set(r) for r in S.values()])) if d>='20110601']
A={k:np.array([r.get(d,0.) for d in days]) for k,r in S.items()}
per=[('0','9'),('0','20181231'),('20190101','20221231'),('20230101','9')]
def st(r):
    out=[]
    for a,z in per:
        x=r[[a<=d<=z for d in days]]; v=np.cumprod(1+x); y=len(x)/256; out.append(((v[-1]**(1/y)-1)*100,(v/np.maximum.accumulate(np.r_[1,v])[1:]-1).min()*100,(x.mean()*256-np.mean([CR.get(d,0) for d in days])*256)/(x.std()*16)))
    return out
REF=None
def show(n,r):
    global REF
    s=st(r); 
    if REF is None: REF=s
    ok=all(s[k][2]>REF[k][2]+.005 for k in (1,2,3)) and s[0][1]>=REF[0][1]-.5
    say(f'{n:40}',' | '.join(f'{a:5.1f}% {b:4.0f} sh{c:5.2f}' for a,b,c in s),'  <= 통과' if ok else '')
def mix(w,qtr=True):
    k=list(w); x=np.array([w[a] for a in k],float); x0=x.copy(); out=[]
    for i,d in enumerate(days):
        if i and qtr and d[4:6]!=days[i-1][4:6] and d[4:6] in('01','04','07','10'): x=x0*x.sum()*(1-.0004)
        t=x.sum(); x=x*(1+np.array([A[a][i] for a in k])); out.append(x.sum()/t-1)
    return np.array(out)
say('\n이름 | 전체 | ~2018 | 2019~2022 | 2023~  (1년 수익률, 최대 하락, 위험 대비)')
show('지금 전략 50/30/20',mix({'나스닥(지금)':.5,'강한것(지금)':.3,'코스피(지금)':.2}))
for k in A: show('  단독 '+k,A[k])
say('--- 후보')
C={'1 노는 현금에 단기금리':{'나스닥':.5,'강한것':.3,'코스피':.2},'2 1번+나스닥 여러 창':{'나스닥 여러창':.5,'강한것':.3,'코스피':.2},'3 1번+강한것 넓게2':{'나스닥':.5,'강한것 넓게2':.3,'코스피':.2},'4 1번+강한것 넓게3':{'나스닥':.5,'강한것 넓게3':.3,'코스피':.2},'5 1번+강한것 긴기억':{'나스닥':.5,'강한것 긴기억':.3,'코스피':.2},
'6 1번+금 추세':{'나스닥':.4,'강한것':.25,'코스피':.15,'금 추세2배':.2},'7 1번+금·채권 추세':{'나스닥':.4,'강한것':.2,'코스피':.15,'금 추세2배':.15,'채권 추세2배':.1},'8 1번+S&P·반도체':{'나스닥':.25,'S&P 3배조절':.15,'반도체 3배조절':.1,'강한것':.3,'코스피':.2},'9 여러창+금':{'나스닥 여러창':.4,'강한것':.25,'코스피':.15,'금 추세2배':.2},'10 나스닥+추세 섞기':{'나스닥':.25,'나스닥+추세':.25,'강한것':.3,'코스피':.2},'11 같은 비중 네 가지':{'나스닥':.25,'강한것':.25,'코스피':.25,'금 추세2배':.25}}
Z={}
for n,w in C.items(): Z[n]=mix(w); show(n,Z[n])
say('--- 전체 자산의 흔들림을 한 번 더 조절 (돈을 더 태우기: 남는 현금을 다른 전략이 쓰게)')
def boost(w,tgt,cap):
    k=list(w); W=np.array([w[a] for a in k]); R0=np.array([A[a] for a in k]); r=(W[:,None]*R0).sum(0); cr=np.array([CR.get(d,0) for d in days]); out=[]; L=1.
    for i in range(len(days)):
        if i>60 and (i%5==0):
            n=min(cap,tgt/(r[i-60:i].std()*16+1e-9)); 
            if abs(n-L)>.15: out_c=abs(n-L)*.5*U; L=n
            else: out_c=0
        else: out_c=0
        out.append(L*(r[i]-cr[i])+cr[i]-out_c)
    return np.array(out)
for t,c in ((.3,1.),(.35,1.3),(.4,1.5)): show(f'전체 흔들림 {t:.0%}, 최대 {c}배',boost(C['1 노는 현금에 단기금리'],t,c))
say('--- 해마다 지난 2년 성적이 좋은 것에 몰아주기 (미리 고를 수 있나?)')
k=['나스닥','강한것','코스피','금 추세2배','S&P 3배조절','반도체 3배조절','채권 추세2배']; out=[];w=np.ones(7)/7
for i,d in enumerate(days):
    if i>512 and d[:4]!=days[i-1][:4]:
        s=[A[a][i-512:i].mean()/A[a][i-512:i].std() for a in k]; top=np.argsort(s)[-3:]; w=np.zeros(7); w[top]=1/3
    out.append(sum(w[j]*A[a][i] for j,a in enumerate(k)))
show('지난 2년 상위 3개',np.array(out)); show('일곱 가지 똑같이',mix({a:1/7 for a in k}))
say('마지막으로 남긴 후보와 지금 전략의 1년 단위 승률:',{n:round(float(np.mean([np.prod(1+Z[n][i:i+256])>np.prod(1+mix({"나스닥(지금)":.5,"강한것(지금)":.3,"코스피(지금)":.2})[i:i+256]) for i in range(0,len(days)-256,64)])),2) for n in list(Z)[:4]+['6 1번+금 추세','9 여러창+금']})
open('research/result3.txt','w').write('\n'.join(OUT))
