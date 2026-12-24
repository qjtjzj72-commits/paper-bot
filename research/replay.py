"""실제로 돌릴 프로그램(bot/core.py)을 과거에 그대로 돌려 봐요. 3,000만 원, 한 주 단위, 환율과 배당, 수수료까지 넣어요."""
import sys,json,math,copy; sys.path.insert(0,'bot')
import core
from datetime import datetime,timedelta,timezone
plan=json.load(open('data/plan.json')); codes=['QQQ','TQQQ','SMH','SOXL','SPY','UPRO','GLD','TLT','069500','122630','KRW=X']
full={c:{**core.fetch(c,17),'splits':{}} for c in codes}   # 지난 가격에는 분할이 이미 반영돼 있어서, 여기서는 분할을 또 곱하면 안 돼요
class Cut(dict): pass
def view(day_us,day_kr):
    b={}
    for c in codes:
        lim=day_kr if core.market(c)=='KR' else day_us; r=full[c]['rows']; import bisect
        k=bisect.bisect_right(KEYS[c],lim); b[c]={**full[c],'rows':r[max(0,k-150):k]}
    return b
KEYS={c:[r[0] for r in full[c]['rows']] for c in codes}
start=datetime(2011,3,2,tzinfo=timezone.utc); end=datetime.now(timezone.utc)
st=core.new_book(plan,'2011-03-02'); V=[];t=start
while t<end:
    if t.weekday()<6:
        for h in (8,22):   # 한국 장이 끝난 뒤, 미국 장이 끝난 뒤
            now=t+timedelta(hours=h); u=core.local(now,'US'); us=f'{u:%Y%m%d}' if (u.hour,u.minute)>=(9,30) else f'{u-timedelta(days=1):%Y%m%d}'; kr=f'{core.local(now,"KR"):%Y%m%d}' if h==8 else f'{t:%Y%m%d}'
            b=view(us,kr)
            if any(len(b[c]['rows'])<130 for c in codes): continue
            today=max(us,kr); core.settle(st,b); core.corporate(st,b,us)
            held={c for s in st['sleeves'].values() for c in s['pos']}; px={c:b[c]['rows'][-1][2] for c in held}; fx=core.fx_on(b,us)
            core.quarterly(st,plan,b,today,px,fx); core.decide(st,plan,b,now)
            v=sum(core.value(s,px,fx) for s in st['sleeves'].values())
            if h==22: V.append((us,v,{k:core.value(s,px,fx) for k,s in st['sleeves'].items()},full_q:=b['QQQ']['rows'][-1][3]*fx,b['SPY']['rows'][-1][3]*fx))
    t+=timedelta(days=1)
def stat(x,d):
    y=(datetime.strptime(d[-1],'%Y%m%d')-datetime.strptime(d[0],'%Y%m%d')).days/365.25; pk=x[0];dd=0
    for v in x: pk=max(pk,v);dd=min(dd,v/pk-1)
    r=[x[i]/x[i-1]-1 for i in range(1,len(x))]; m=sum(r)/len(r); s=math.sqrt(sum((q-m)**2 for q in r)/len(r)); n=len(r)/y
    return f'{((x[-1]/x[0])**(1/y)-1)*100:6.1f}% {dd*100:4.0f}% sh{(m*n-.02)/(s*math.sqrt(n)):5.2f}'
out=[f"주문 {len(st['orders'])}건, 수수료 {st['fees']:,.0f}원, 배당 {st['dividends']:,.0f}원, 실현 {st['realized']:,.0f}원, 마지막 {V[-1][1]:,.0f}원"]
for nm,a,z in (('전체','0','9'),('2011~2018','0','20181231'),('2019~2022','20190101','20221231'),('2023~','20230101','9')):
    k=[v for v in V if a<=v[0]<=z]; d=[v[0] for v in k]; out.append(f"{nm:10} 프로그램 {stat([v[1] for v in k],d)} | QQQ(원화) {stat([v[3] for v in k],d)} | SPY(원화) {stat([v[4] for v in k],d)}")
years=sorted({v[0][:4] for v in V}); ends={y:[v for v in V if v[0][:4]==y] for y in years}
out.append('해마다: '+', '.join(f"{y} {(ends[y][-1][1]/ends[y][0][1]-1)*100:+.0f}%(QQQ {(ends[y][-1][3]/ends[y][0][3]-1)*100:+.0f}%)" for y in years))
bad=[o for o in st['orders'] if o.get('fill') and o['fill']['date']<o['session']]; neg=min(s['cash'] for s in st['sleeves'].values())
out.append(f'점검: 판단 전 체결 {len(bad)}건, 지금 현금 최솟값 {neg:,.0f}원'); out.append('최근 주문'); out+=[f"{o['at'][:16]} {o['side']} {o['name']} 목표 {o['target']:.0%} → {o.get('fill',{}).get('date')} {o.get('fill',{}).get('qty')}주 | {o['reason'][:150]}" for o in st['orders'][-14:]]
open('research/replay.txt','w').write('\n'.join(out)); print('\n'.join(out))
