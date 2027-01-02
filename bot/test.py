"""가짜 가격으로 하루하루 돌려서 기록이 맞는지 확인해요."""
import json,sys,tempfile,shutil,math
from pathlib import Path
from datetime import datetime,timedelta,timezone
sys.path.insert(0,str(Path(__file__).parent)); import core,run
T=Path(tempfile.mkdtemp()); (T/'data').mkdir(); shutil.copy(Path(__file__).parent.parent/'data/plan.json',T/'data'); run.DATA=T/'data'
days=[];d=datetime(2025,1,1)
while d<datetime(2027,6,1):
    if d.weekday()<5: days.append(f'{d:%Y%m%d}')
    d+=timedelta(days=1)
def px(c,k): s=sum(map(ord,c)); return (1300 if c=='KRW=X' else 100+s%50)*(1+.0004*k*(1 if s%3 else -.5)+.03*math.sin(k/9+s))
NOW=[None]; split={'TQQQ':'20270115'}
def fetch(c,y):
    mk='KR' if core.market(c)=='KR' else 'US'; t=core.local(NOW[0],mk); lim=f'{t:%Y%m%d}' if (t.hour,t.minute)>=((9,0) if mk=='KR' else (9,30)) else f'{t-timedelta(days=1):%Y%m%d}'
    rows=[]; sp=split.get(c); done=sp and lim>=sp
    for k,q in enumerate(days):
        if q<=lim: f=.5 if done else 1; rows.append((q,px(c,k)*f*.999,px(c,k)*f,px(c,k)*f))
    return {'rows':rows,'now':None,'divs':{},'splits':{sp:2.0} if done else {}}
t=datetime(2026,12,24,17,0,tzinfo=timezone.utc); prev=None;n=0
while t<datetime(2027,5,20,tzinfo=timezone.utc):
    if t.weekday()<5:
        NOW[0]=t; v=run.main(fetch,t); n+=1
        assert abs(v['total']-v['cash']-sum(p['value'] for p in v['positions']))<1
        if prev: assert abs(v['total']/prev-1)<.12,(t,prev,v['total'])
        prev=v['total']
        for o in v['orders']:
            if o.get('fill'):
                assert o['fill']['date']>=o['session']; at=datetime.fromisoformat(o['at']).replace(tzinfo=core.KST).astimezone(timezone.utc); assert o['session']==core.first_session(at,core.market(o['code']))
    t+=timedelta(minutes=30) if n%7 else timedelta(hours=5)
b=json.loads((T/'data/book.json').read_text()); qs=[o for o in b['orders'] if o.get('fill')]
assert all(s['cash']>-1 for s in b['sleeves'].values()),b['sleeves']; assert len({o['id'] for o in b['orders']})==len(b['orders'])
assert b['diary'] and len(b['diary'])>90 and any('샀어요' in x['text'] for x in b['diary'].values()) and any('팔았어요' in x['text'] for x in b['diary'].values()); print([x['text'] for x in b['diary'].values() if '팔았어요' in x['text']][0]); print('실행',n,'체결',len(qs),'분기',b['quarter'],'최종',round(v['total']),'기준',v['bench']); 
plan=json.loads((T/'data/plan.json').read_text()); plan['sleeves']=plan['sleeves'][:2]; (T/'data/plan.json').write_text(json.dumps(plan))
for i in range(200):
    t+=timedelta(hours=3)
    if t.weekday()<5: NOW[0]=t; w=run.main(fetch,t)
b=json.loads((T/'data/book.json').read_text()); assert 'kospi' not in b['sleeves']; assert abs(w['total']/v['total']-1)<.3; print('전략 빼기 OK',round(w['total'])); print((T/'README.md').read_text()[:900])

# 오전에 마지막 날 값이 빠진 자료로 돌려도 온전한 자료로 돌린 것과 같아야 해요. 주말에는 환율이 그날 날짜로 따로 들어와요.
def sim(bad):
    S=Path(tempfile.mkdtemp()); (S/'data').mkdir(); shutil.copy(Path(__file__).parent.parent/'data/plan.json',S/'data'); run.DATA=S/'data'; out=[]; old={}
    def get(c,y):
        b=fetch(c,y); n=NOW[0]
        if c=='KRW=X' and n.weekday()>4: b['rows'].append((f'{n:%Y%m%d}',*[b['rows'][-1][2]*1.005]*3))
        if bad and n.hour in (1,2): b['rows'].remove([r for r in b['rows'] if core.finished(r[0],n,core.market(c)) and r[0] in days][-1])
        return b
    t=datetime(2026,12,24,17,0,tzinfo=timezone.utc)
    while t<datetime(2027,2,10,tzinfo=timezone.utc):
        NOW[0]=t; v=run.main(get,t); out.append((v['total'],v['bench'],v['mdd']))
        book=json.loads((S/'data/book.json').read_text()); q=get('QQQ',1)['rows']; f=get('KRW=X',1)['rows'][-1][2]
        us=[p for p in v['positions'] if core.market(p['code'])=='US']
        if us and not bad:   # 평가금액과 지수가 같은 환율을 쓰는지
            p=us[0]; assert abs(p['value']/p['qty']/p['price']/f-1)<1e-9
            b0=next(r for r in q if r[0]>='20261225'); g=core.fx_on({'KRW=X':get('KRW=X',1)},b0[0]); assert abs((1+v['bench']['QQQ'])/(q[-1][2]*f/(b0[1]*g))-1)<1e-9,(t,v['bench'])
        for x in v['series'][:-1]: assert old.setdefault(x['d'],x)==x,(t,old[x['d']],x)   # 지난날의 기록은 바뀌지 않아요
        t+=timedelta(hours=1)
    return out,book['orders'],book['daily']
import contextlib,io
with contextlib.redirect_stdout(io.StringIO()): good,bad=sim(False),sim(True)
assert good==bad,next((i,a,b) for i,(a,b) in enumerate(zip(good[0],bad[0])) if a!=b); print('빠진 값 채우기 OK',len(good[0])); print('BOT OK')
