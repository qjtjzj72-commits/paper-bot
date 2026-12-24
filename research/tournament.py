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
say('\n이름 / 시작 / 전체 | ~2018 | 2019~2022 | 2023~   (1년 수익률, 최대 하락, 위험 대비)')
def go(name,codes,f,cost,**k):
    if any(not D.get(c) for c in codes): return
    m=M(codes); show(name,*run(m,f,cost,**k)); return m
U=.0027; K=.0004
hold=lambda c:(lambda m,i,w,s:{c:1} if w.sum()==0 else None)
for c in ['SPY','QQQ','TQQQ','SOXL']: go('보유 '+c,[c],hold(c),U)
for c in ['069500','122630','379810','133690']: go('보유 '+c,[c],hold(c),K)
say('--- 레버리지 + 추세')
def trend(sig,lev,n,buf=.0,safe=None,both=None):
    def f(m,i,w,s):
        p,a=m.c[i,m.i[sig]],m.ma(sig,n,i); on=s.get('on',False); new=p>a*(1+buf) if not on else p>a*(1-buf); s['on']=new
        if new==on and w.sum()>0: return None
        return {lev:1} if new else ({safe:1} if safe else {})
    return f
for n,b in [(200,0),(200,.02),(200,.03),(150,.02),(100,.02),(250,.02)]: go(f'TQQQ if QQQ>{n}일 ±{b:.0%}',['QQQ','TQQQ'],trend('QQQ','TQQQ',n,b),U)
go('SOXL if SMH>200일 ±3%',['SMH','SOXL'],trend('SMH','SOXL',200,.03),U); go('UPRO if SPY>200일 ±2%',['SPY','UPRO'],trend('SPY','UPRO',200,.02),U); go('QLD if QQQ>200일 ±2%',['QQQ','QLD'],trend('QQQ','QLD',200,.02),U)
def voltgt(sig,lev,mult,tgt,n=20,trendn=200):
    def f(m,i,w,s):
        if trendn and m.c[i,m.i[sig]]<m.ma(sig,trendn,i): return {} if w.sum() else None
        t=min(1,tgt/(m.vol(sig,n,i)*mult)); return {lev:t} if abs(t-w[m.i[lev]])>.15 else None
    return f
for tg in (.25,.35,.45): go(f'TQQQ 변동성 {tg:.0%} 추세200',['QQQ','TQQQ'],voltgt('QQQ','TQQQ',3,tg),U)
go('TQQQ 변동성 35% 추세없음',['QQQ','TQQQ'],voltgt('QQQ','TQQQ',3,.35,20,0),U)
say('--- 강한 것으로 갈아타기')
def mom(pool,top,looks,when,absc=True,risk=None):
    def f(m,i,w,s):
        if not when(m,i): return None
        sc={c:np.mean([m.ret(c,l,i) for l in looks]) for c in pool}
        b=[c for c in sorted(pool,key=lambda c:-sc[c])[:top] if not absc or sc[c]>0]; t={c:1/top for c in b}
        return {c:t.get(c,0) for c in m.codes}
    return f
A='QQQ SMH XLE XLV XLF XLU XLK XLP XLI IWM EEM EWY GLD TLT'.split()
for top in (1,2,3):
    for nm,l in (('6달',[126]),('1·3·6달',[21,63,126]),('3·6·12달',[63,126,252])): go(f'ETF14 상위{top} {nm} 월',A,mom(A,top,l,month_end),U)
go('ETF14 상위2 1·3·6달 주',A,mom(A,2,[21,63,126],week_end),U)
L='TQQQ SOXL UPRO GLD TLT'.split()
for top in (1,2): go(f'레버5 상위{top} 1·3·6달 월',L,mom(L,top,[21,63,126],month_end),U)
say('--- 국내 ETF, 자주 거래')
def dip(sig,lev,lo,hi,n=2,tr=200,mx=99):
    def f(m,i,w,s):
        r=rsi(m.c[i-n:i+1,m.i[sig]]); up=tr==0 or m.c[i,m.i[sig]]>m.ma(sig,tr,i)
        if w.sum()==0:
            if r<lo and up: s['k']=0; return {lev:1}
            return None
        s['k']=s.get('k',0)+1; return {} if r>hi or s['k']>=mx else None
    return f
for sig,lev in (('069500','122630'),('229200','233740'),('069500','069500')):
    for lo in (10,20):
        for tr in (0,200): go(f'급락반등 {lev} RSI2<{lo} 추세{tr}',list(dict.fromkeys([sig,lev])),dip(sig,lev,lo,70,2,tr),K)
for n,b in ((20,0),(60,.01),(120,.02),(200,.02)): go(f'추세 122630 {n}일',['069500','122630'],trend('069500','122630',n,b),K)
go('추세 60일 롱/인버스2X',['069500','122630','252670'],trend('069500','122630',60,.01,'252670'),K)
def intraday(name,code,cost,mode,k=.5,man=0):
    if not D.get(code): return
    m=M([code]); o,h,l,c=m.o[:,0],m.h[:,0],m.l[:,0],m.c[:,0]; v=1;V=[];T=[];tr=0
    for i in range(260,len(c)-1):
        up=not man or c[i-1]>c[i-man:i].mean()
        if mode=='night':
            if not man or c[i]>c[i-man+1:i+1].mean(): v*=(1+o[i+1]/c[i]-1)*(1-2*cost); tr+=2
        elif mode=='day':
            if up: v*=c[i]/o[i]*(1-2*cost); tr+=2
        else:
            g=o[i]+k*(h[i-1]-l[i-1])
            if up and h[i]>=g and g>0: v*=o[i+1]/g*(1-2*cost); tr+=2
        V.append(v);T.append(m.d[i])
    show(name,T,V,tr)
for c in ('069500','122630','229200','233740'):
    for man in (0,20): intraday(f'밤에만 보유 {c} 추세{man}',c,K,'night',man=man)
    for k in (.4,.6):  intraday(f'변동성 돌파 {c} k{k} 추세20',c,.0012,'brk',k,20)
    intraday(f'낮에만 보유 {c}',c,K,'day')
intraday('밤에만 보유 QQQ(미국 수수료)','QQQ',U,'night')
open('research/result.txt','w').write('\n'.join(OUT))
