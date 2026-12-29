"""모의투자 프로그램의 계산 부분. 가상의 돈만 다루고, 증권사 연결이나 주문 기능은 없어요.

- 판단: 장이 끝난 뒤의 종가로 해요.
- 체결: 판단한 시각 뒤에 처음 열리는 장의 시가로 해요. 프로그램이 늦게 돌아도 결과가 같고, 미래 가격을 볼 수 없어요.
"""
import json
import math
import time
import urllib.request
from datetime import datetime, timedelta, timezone

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131 Safari/537.36"}
FEE = {"US": 0.0025, "KR": 0.00015}
PARK = "488770"
DIV_TAX = {"US": 0.15, "KR": 0.154}
KST = timezone(timedelta(hours=9))


def market(code):
    return "KR" if code[:1].isdigit() else "US"


def us_offset(day):
    """미국 동부시간의 UTC 차이 (서머타임이면 -4)"""
    a, b = datetime(day.year, 3, 8), datetime(day.year, 11, 1)
    start, end = a + timedelta(days=(6 - a.weekday()) % 7), b + timedelta(days=(6 - b.weekday()) % 7)
    return -4 if start <= day.replace(tzinfo=None) < end else -5


def local(now, mk):
    """UTC 시각을 그 시장의 현지 시각으로"""
    return (now + timedelta(hours=9 if mk == "KR" else us_offset(now))).replace(tzinfo=None)


def first_session(now, mk):
    """지금 낸 주문이 체결될 수 있는 가장 빠른 현지 날짜"""
    t = local(now, mk)
    opened = (t.hour, t.minute) >= ((9, 0) if mk == "KR" else (9, 30))
    return f"{(t + timedelta(days=1)) if opened else t:%Y%m%d}"


def finished(day, now, mk):
    """그날 장이 끝났는지. 한국 가격은 20분쯤 늦게 와서 넉넉히 기다려요."""
    t = local(now, mk)
    return day < f"{t:%Y%m%d}" or (day == f"{t:%Y%m%d}" and (t.hour, t.minute) >= ((16, 0) if mk == "KR" else (16, 20)))


def fetch(sym, years=3):
    name = sym + ".KS" if market(sym) == "KR" else sym
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{name}?period1={int(time.time() - years * 366 * 86400)}&period2={int(time.time()) + 86400}&interval=1d&events=div%2Csplit"
    for k in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
                return parse(json.loads(r.read()))
        except Exception:
            if k == 3:
                raise
            time.sleep(3 * (k + 1))


def parse(raw):
    r = raw["chart"]["result"][0]
    off, q = r["meta"]["gmtoffset"], r["indicators"]["quote"][0]
    adj = (r["indicators"].get("adjclose") or [{}])[0].get("adjclose") or q["close"]
    day = lambda t: datetime.fromtimestamp(int(t) + off, timezone.utc).strftime("%Y%m%d")
    rows = {}
    for i, t in enumerate(r["timestamp"]):
        o, c, a = q["open"][i], q["close"][i], adj[i]
        if o and c:
            rows[day(t)] = (o, c, a or c)
    ev = r.get("events") or {}
    return {"rows": [(d, *rows[d]) for d in sorted(rows)], "now": r["meta"].get("regularMarketPrice"),
            "divs": {day(v["date"]): v["amount"] for v in (ev.get("dividends") or {}).values()},
            "splits": {day(v["date"]): v["numerator"] / v["denominator"] for v in (ev.get("splits") or {}).values()}}


# ---------- 신호 ----------
def closes(book, code, upto, n):
    """upto 날짜까지의 수정 종가 마지막 n개"""
    out = [r[3] for r in book[code]["rows"] if r[0] <= upto][-n:]
    if len(out) < n:
        raise ValueError(f"{code} 자료가 부족해요")
    return out


def vol(xs):
    r = [math.log(xs[i] / xs[i - 1]) for i in range(1, len(xs))]
    m = sum(r) / len(r)
    return math.sqrt(sum((x - m) ** 2 for x in r) / len(r) * 252)


def month_last(day):
    """그달의 마지막 평일인지"""
    d = datetime.strptime(day, "%Y%m%d") + timedelta(days=1)
    while d.weekday() > 4:
        d += timedelta(days=1)
    return d.month != int(day[4:6])


def s_voltarget(p, book, day, now, memo, fresh):
    v = vol(closes(book, p["signal"], day, p["window"] + 1)) * p["lever"]
    want = min(1.0, p["target"] / v)
    have = now.get(p["code"], 0)
    memo["info"] = f"{p['signal_name']} 최근 {p['window']}일 흔들림이 1년 기준 {v / p['lever'] * 100:.0f}%예요. {p['lever']}배 상품이라 비중 {want * 100:.0f}%가 알맞아요."
    if not fresh and abs(want - have) <= p["gap"]:
        return None, f"{memo['info']} 지금 비중 {have * 100:.0f}%와 차이가 작아서 그대로 둬요."
    return {p["code"]: want}, f"{memo['info']} {'비중을 여기에 맞춰요' if fresh else ('흔들림이 줄어서 늘려요' if want > have else '흔들림이 커져서 줄여요')}."


def s_momentum(p, book, day, now, memo, fresh):
    due = fresh or month_last(day) or memo.get("month") not in (None, day[:6], prev_month(day))
    score = {}
    for c in p["pool"]:
        xs = closes(book, p["signals"].get(c, c), day, max(p["looks"]) + 1)
        score[c] = sum(xs[-1] / xs[-1 - n] - 1 for n in p["looks"]) / len(p["looks"])
    order = sorted(score, key=lambda c: -score[c])
    memo["info"] = "최근 1·3·6달 평균 상승률: " + ", ".join(f"{p['names'][c]} {score[c] * 100:+.0f}%" for c in order)
    if not due:
        return None, "한 달에 한 번, 마지막 거래일에만 바꿔요."
    memo["month"] = day[:6]
    best = [c for c in order[:p["top"]] if score[c] > 0]
    want = {c: min(1 / p["top"], p["target"] / p["top"] / vol(closes(book, c, day, 21))) for c in best}
    return want, memo["info"] + ". " + (f"그래서 고른 것: {', '.join(p['names'][c] for c in best)}." if best else "오르는 게 없어서 전부 현금으로 둬요.")


def prev_month(day):
    d = datetime.strptime(day[:6] + "01", "%Y%m%d") - timedelta(days=1)
    return f"{d:%Y%m}"


def s_trend(p, book, day, now, memo, fresh):
    xs = closes(book, p["signal"], day, p["window"])
    price, avg, on, have = xs[-1], sum(xs) / len(xs), memo.get("on", False), now.get(p["code"], 0)
    new = price > avg * (1 + p["buffer"]) if not on else price > avg * (1 - p["buffer"])
    memo["on"] = new
    v = vol(closes(book, p["signal"], day, 21)) * p["lever"]
    want = min(1.0, p["target"] / v) if new else 0.0
    memo["info"] = f"{p['signal_name']}이 {p['window']}일 평균보다 {(price / avg - 1) * 100:+.1f}%예요."
    if not new:
        return ({} if have else None), memo["info"] + (" 평균 아래로 내려와서 모두 팔아요." if have else " 평균 위로 올라올 때까지 현금으로 기다려요.")
    if have and abs(want - have) <= p["gap"]:
        return None, memo["info"] + " 비중 차이가 작아서 그대로 둬요."
    return {p["code"]: want}, memo["info"] + (f" 흔들림에 맞춰 비중을 {want * 100:.0f}%로 바꿔요." if have else f" 오르는 흐름이라 비중 {want * 100:.0f}%로 사요.")


SIGNALS = {"voltarget": s_voltarget, "momentum": s_momentum, "trend": s_trend}


# ---------- 장부 ----------
def new_book(plan, start):
    return {"seed": plan["seed"], "start": start, "sleeves": {s["id"]: {"cash": plan["seed"] * s["weight"], "pos": {}, "memo": {}, "decided": None} for s in plan["sleeves"]},
            "orders": [], "realized": 0.0, "fees": 0.0, "dividends": 0.0, "events": None, "quarter": None, "bench": {}, "peak": plan["seed"], "mdd": 0.0}


def price_on(book, code, day, k):
    return next((r for r in book[code]["rows"] if r[0] >= day), None) if k == "open" else next((r for r in reversed(book[code]["rows"]) if r[0] <= day), None)


def fx_on(book, day):
    r = price_on(book, "KRW=X", day, "close") or book["KRW=X"]["rows"][0]
    return r[2]


def value(sl, prices, fx):
    return sl["cash"] + sum(h["qty"] * prices[c] * (fx if market(c) == "US" else 1) for c, h in sl["pos"].items())


def corporate(state, book, today):
    """주식 분할과 배당을 한 번씩만 반영해요. 체결보다 먼저 해요."""
    seen = state["events"] = state["events"] or []
    for sid, sl in state["sleeves"].items():
        for c, h in list(sl["pos"].items()):
            for d, x in sorted(book[c]["splits"].items()):
                key = f"{sid}-{c}-split-{d}"
                if h["since"] < d <= today and key not in seen:
                    h["qty"] = round(h["qty"] * x, 6)
                    seen.append(key)
            for d, a in sorted(book[c]["divs"].items()):
                key = f"{sid}-{c}-div-{d}"
                if h["since"] < d <= today and key not in seen:
                    got = h["qty"] * a * (fx_on(book, d) if market(c) == "US" else 1) * (1 - DIV_TAX[market(c)])
                    sl["cash"] += got
                    state["dividends"] += got
                    seen.append(key)


def interest(state, book, now):
    """쉬는 현금에는 국내 단기금리 ETF(KODEX 머니마켓액티브)의 실제 수익률만큼 이자를 붙여요. 장이 끝난 날마다 한 번만 해요."""
    rows = [r for r in (book.get(PARK) or {"rows": []})["rows"] if finished(r[0], now, "KR")]
    if not rows:
        return
    mark = state.get("park")
    if mark and rows[-1][0] > mark:
        old = next((r for r in reversed(rows) if r[0] <= mark), None)
        rate = rows[-1][3] / old[3] - 1 if old else 0
        if 0 < rate < 0.02:
            for sl in state["sleeves"].values():
                got = max(0.0, sl["cash"]) * rate
                sl["cash"] += got
                state["interest"] = state.get("interest", 0.0) + got
    if not mark or rows[-1][0] > mark:
        state["park"] = rows[-1][0]


def decide(state, plan, book, now):
    """끝난 장마다 한 번씩 전략을 확인하고, 필요하면 주문을 적어요."""
    log = []
    for s in plan["sleeves"]:
        sl = state["sleeves"].setdefault(s["id"], {"cash": 0.0, "pos": {}, "memo": {}, "decided": None})
        mk = market(s["params"].get("code") or s["params"]["pool"][0])
        key = s["params"].get("signal") or next(iter(s["params"]["signals"].values()))
        days = [r[0] for r in book[key]["rows"] if finished(r[0], now, mk)]
        if not days or (sl["decided"] and days[-1] <= sl["decided"]):
            continue
        day = days[-1]
        waiting = [o for o in state["orders"] if o["sleeve"] == s["id"] and not o.get("fill")]
        if waiting:
            if min(o["session"] for o in waiting) <= f"{local(now, mk):%Y%m%d}" and first_session(now, mk) > min(o["session"] for o in waiting):
                continue   # 장은 열렸는데 아직 시가가 안 들어왔어요. 체결부터 해요
            state["orders"] = [o for o in state["orders"] if o not in waiting]   # 체결 전에 새 종가가 나오면 새 종가로 다시 판단해요
            sl["memo"]["force"] = True
        fx = fx_on(book, day)
        px = {c: price_on(book, c, day, "close")[2] for c in set(sl["pos"]) | {o for o in [s["params"].get("code")] if o} | set(s["params"].get("pool") or [])}
        total = value(sl, px, fx)
        have = {c: h["qty"] * px[c] * (fx if market(c) == "US" else 1) / total for c, h in sl["pos"].items()} if total > 0 else {}
        fresh = sl["decided"] is None or bool(sl["memo"].pop("force", None))
        try:
            want, why = SIGNALS[s["kind"]](s["params"], book, day, have, sl["memo"], fresh)
        except ValueError as exc:
            log.append(f"{s['name']}: {exc}")
            continue
        sl["decided"], sl["memo"]["why"], sl["memo"]["day"] = day, why, day
        if want is None:
            continue
        at = now.astimezone(KST).strftime("%Y-%m-%dT%H:%M:%S")
        names = s["params"].get("names") or {s["params"].get("code"): s["params"].get("code_name")}
        for c in sorted(set(have) | set(want), key=lambda c: want.get(c, 0) - have.get(c, 0)):
            gap = want.get(c, 0) - have.get(c, 0)
            if abs(gap) < 0.02 and want.get(c, 0):
                continue
            if gap:
                state["orders"].append({"id": f"{s['id']}-{day}-{c}", "at": at, "sleeve": s["id"], "code": c, "name": names.get(c, c), "side": "buy" if gap > 0 else "sell",
                                        "target": round(want.get(c, 0), 4), "session": first_session(now, market(c)), "reason": f"[{s['name']}] {why}"})
    return log


def settle(state, book):
    """시가가 나온 주문을 체결해요. 파는 주문을 먼저 해요."""
    ready = []
    for o in state["orders"]:
        if not o.get("fill"):
            r = price_on(book, o["code"], o["session"], "open")
            if r:
                ready.append((r[0], o["side"] == "buy", o, r[1]))
    done = []
    for day, _, o, price in sorted(ready, key=lambda x: (x[0], x[1], x[2]["id"])):
        sl, c, us = state["sleeves"][o["sleeve"]], o["code"], market(o["code"]) == "US"
        fx, fee = fx_on(book, day) if us else 1.0, FEE[market(c)]
        px = {k: (price_on(book, k, day, "open") or price_on(book, k, day, "close"))[1] for k in sl["pos"]}
        px[c] = price
        total, unit = value(sl, px, fx_on(book, day)), price * fx
        h = sl["pos"].get(c) or {"qty": 0, "cost": 0.0, "name": o["name"], "since": day}
        want = int(total * o["target"] / (unit * (1 + fee)))
        f = {"date": day, "price": price, "fx": fx, "qty": 0, "amount": 0.0, "fee": 0.0}
        if o["side"] == "buy":
            q = max(0, min(want - h["qty"], int(sl["cash"] / (unit * (1 + fee)))))
            if q:
                f.update(qty=q, amount=q * unit, fee=q * unit * fee)
                sl["cash"] -= f["amount"] + f["fee"]
                h["qty"] += q
                h["cost"] += f["amount"] + f["fee"]
                sl["pos"][c] = h
            else:
                f["note"] = "한 주를 사기에 금액이 모자라서 넘어갔어요."
        else:
            q = h["qty"] if o["target"] <= 0 else max(0, h["qty"] - want)
            if q:
                part = h["cost"] * q / h["qty"]
                f.update(qty=q, amount=q * unit, fee=q * unit * fee)
                f["gain"] = f["amount"] - f["fee"] - part
                f["rate"] = f["gain"] / part
                state["realized"] += f["gain"]
                sl["cash"] += f["amount"] - f["fee"]
                h["qty"] -= q
                h["cost"] -= part
                if h["qty"] <= 1e-9:
                    sl["pos"].pop(c, None)
            else:
                f["note"] = "줄일 만큼 갖고 있지 않아서 넘어갔어요."
        state["fees"] += f["fee"]
        o["fill"] = f
        done.append(o)
    return done


def retire(state, plan, now):
    """계획에서 빠진 전략은 모두 팔고, 남은 돈을 다른 전략에 나눠 줘요."""
    keep = {s["id"]: s["weight"] for s in plan["sleeves"]}
    for sid in [k for k in state["sleeves"] if k not in keep]:
        sl = state["sleeves"][sid]
        state["orders"] = [o for o in state["orders"] if o.get("fill") or o["sleeve"] != sid or o["target"] == 0]
        for c, h in sl["pos"].items():
            if not any(o["code"] == c and o["sleeve"] == sid and not o.get("fill") for o in state["orders"]):
                state["orders"].append({"id": f"{sid}-end-{c}-{now:%Y%m%d}", "at": now.astimezone(KST).strftime("%Y-%m-%dT%H:%M:%S"), "sleeve": sid, "code": c, "name": h["name"], "side": "sell",
                                        "target": 0, "session": first_session(now, market(c)), "reason": "이 전략을 더 쓰지 않기로 해서 모두 팔아요."})
        if not sl["pos"]:
            for k, w in keep.items():
                state["sleeves"].setdefault(k, {"cash": 0.0, "pos": {}, "memo": {}, "decided": None})["cash"] += sl["cash"] * w / sum(keep.values())
                state["sleeves"][k]["memo"]["force"] = True
            del state["sleeves"][sid]


def quarterly(state, plan, book, today, prices, fx):
    """석 달에 한 번 세 전략의 돈을 정한 비율로 다시 맞춰요. 밀린 주문이 없을 때만 해요."""
    q = f"{today[:4]}Q{(int(today[4:6]) - 1) // 3 + 1}"
    if state["quarter"] is None:
        state["quarter"] = q
    if q == state["quarter"] or any(not o.get("fill") for o in state["orders"]):
        return False
    total = sum(value(sl, prices, fx) for sl in state["sleeves"].values())
    for s in plan["sleeves"]:
        sl = state["sleeves"][s["id"]]
        sl["cash"] += total * s["weight"] - value(sl, prices, fx)
        sl["memo"]["force"] = True
        sl["decided"] = None if sl["decided"] is None else "0"
    state["quarter"] = q
    return True
