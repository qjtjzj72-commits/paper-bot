import json,time,urllib.request
from datetime import datetime,timezone
UA={'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36'}
out={'at':datetime.now(timezone.utc).isoformat()}
def get(u):
    with urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=25) as r: return r.status,r.read()
def yahoo(s,rng,iv):
    st,b=get(f'https://query1.finance.yahoo.com/v8/finance/chart/{s}?range={rng}&interval={iv}'); r=json.loads(b)['chart']['result'][0]; t=r.get('timestamp') or []; m=r['meta']; q=r['indicators']['quote'][0]
    f=lambda x:datetime.fromtimestamp(x,timezone.utc).isoformat()
    return {'n':len(t),'first':f(t[0]),'last':f(t[-1]),'close':q['close'][-1],'open':q['open'][-1],'market':m.get('regularMarketPrice'),'mtime':f(m['regularMarketTime']),'delay':m.get('exchangeDataDelayedBy'),'adj':'adjclose' in r['indicators']}
J=[(s,'10y','1d') for s in ['SPY','QQQ','TQQQ','379810.KS','KRW=X','122630.KS','000660.KS']]+[(s,'5d','15m') for s in ['QQQ','NVDA','379810.KS','122630.KS','KRW=X']]
for s,r,i in J:
    try: out[f'yahoo {s} {i}']=yahoo(s,r,i)
    except Exception as e: out[f'yahoo {s} {i}']=repr(e)[:200]
    time.sleep(.4)
for n,u in {'stooq':'https://stooq.com/q/d/l/?s=qqq.us&i=d','naver_day':'https://fchart.stock.naver.com/sise.nhn?symbol=379810&timeframe=day&count=5&requestType=0','naver_now':'https://polling.finance.naver.com/api/realtime/domestic/stock/379810','naver_us':'https://polling.finance.naver.com/api/realtime/worldstock/etf/QQQ.O'}.items():
    try: st,b=get(u); out[n]=[st,len(b),b[-260:].decode('utf-8','replace')]
    except Exception as e: out[n]=repr(e)[:200]
json.dump(out,open('probe.json','w'),ensure_ascii=False,indent=1)
