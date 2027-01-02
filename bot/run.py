"""GitHub가 장중에 30분마다 실행해요. 가격을 받아 체결하고, 끝난 장이 있으면 판단하고, 기록을 남겨요."""
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import core

DATA = Path(__file__).parent.parent / "data"
read = lambda n, d: json.loads((DATA / n).read_text(encoding="utf-8")) if (DATA / n).exists() else d


def write(name, x):
    tmp = DATA / (name + ".tmp")
    tmp.write_text(json.dumps(x, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, DATA / name)


def trading_day(now):
    """기록에 쓰는 날짜. 한국 장과 그날 밤 미국 장을 같은 날로 묶어요."""
    d = now.astimezone(core.KST) - timedelta(hours=8, minutes=30)
    while d.weekday() > 4:
        d -= timedelta(days=1)
    return f"{d:%Y%m%d}"


def steady(state, book, now):
    """가격 자료에서 마지막 날 값이 오전에 잠깐 빠질 때가 있어요. 전에 받아 둔 그날 값이 있으면 나흘까지만 채워 써요."""
    saved, limit = state.setdefault("last", {}), f"{now - timedelta(days=4):%Y%m%d}"
    for c, b in book.items():
        old = saved.get(c)
        # 그 뒤에 분할이나 배당이 있었으면 예전 값과 기준이 달라서 채우지 않아요
        if old and old[0] >= limit and all(r[0] != old[0] for r in b["rows"]) and not any(d > old[0] for d in [*b["splits"], *b["divs"]]):
            b["rows"] = sorted([*b["rows"], tuple(old)])
        done = [r for r in b["rows"][-5:] if core.finished(r[0], now, core.market(c)) and datetime.strptime(r[0], "%Y%m%d").weekday() < 5]   # 장이 끝난 평일의 값만 받아 둬요
        if done:
            saved[c] = list(done[-1])


def diary(state, plan, day, book, parts, total, marks):
    """그날의 매매 일지. 장이 열려 있는 동안에는 같은 날의 일지를 새로 쓰고, 날이 바뀌면 다시 고치지 않아요."""
    if not any(book[c]["rows"][-1][0] == day or any(r[0] == day for r in book[c]["rows"][-5:]) for c in ("QQQ", core.PARK)):
        return   # 두 나라 모두 쉬는 날
    pc = lambda x: f"{x * 100:+.2f}%"
    before = [d for d in sorted(state["daily"]) if d < day]
    last = state["daily"][before[-1]]["v"] if before else state["seed"]
    out = [f"**{int(day[4:6])}월 {int(day[6:])}일 매매 일지** (프로그램이 자동으로 적었어요)",
           f"평가금액은 {total:,.0f}원이고 하루 전보다 {pc(total / last - 1)}예요. 시작한 뒤로는 {pc(total / state['seed'] - 1)}이고, 같은 기간 S&P500은 {pc(marks['SPY'](day) / state['seed'] - 1)}, 나스닥100은 {pc(marks['QQQ'](day) / state['seed'] - 1)}예요."]
    trades = [o for o in state["orders"] if (o.get("fill") or {}).get("date") == day and o["fill"]["qty"]]
    for o in trades:
        f = o["fill"]
        price = f"${f['price']:,.2f}" if core.market(o["code"]) == "US" else f"{f['price']:,.0f}원"
        out.append(f"- **{'샀어요' if o['side'] == 'buy' else '팔았어요'}:** {o['name']} {f['qty']:,.0f}주를 {price}에, 모두 {f['amount']:,.0f}원" + (f" (손익 {f['gain']:+,.0f}원, {pc(f['rate'])})" if "gain" in f else "") + f". {o['reason']}")
    if not trades:
        out.append("- **거래:** 없었어요.")
    for s in plan["sleeves"]:
        memo = state["sleeves"][s["id"]]["memo"]
        if memo.get("why"):
            out.append(f"- **{s['name']}** ({int(memo['day'][4:6])}월 {int(memo['day'][6:])}일 종가 기준): {memo['why']}")
    wait = [o for o in state["orders"] if not o.get("fill")]
    if wait:
        out.append("- **다음 장 시가에 할 일:** " + ", ".join(f"{o['name']} {'사기' if o['side'] == 'buy' else '팔기'} (비중 {o['target'] * 100:.0f}%로)" for o in wait))
    rows = state.setdefault("diary", {})
    rows[day] = {"id": f"day-{day}", "at": state["ticks"][-1][0] + ":00", "text": "\n".join(out)}


def main(fetch=core.fetch, now=None):
    now, plan, state = now or datetime.now(timezone.utc), read("plan.json", None), read("book.json", None)
    if not state:
        state = core.new_book(plan, now.astimezone(core.KST).strftime("%Y-%m-%dT%H:%M:%S"))
    codes = {"KRW=X", "SPY", "QQQ", core.PARK} | {c for sl in state["sleeves"].values() for c in sl["pos"]} | {o["code"] for o in state["orders"] if not o.get("fill")}
    for s in plan["sleeves"]:
        p = s["params"]
        codes |= {p[k] for k in ("signal", "code") if p.get(k)} | set(p.get("pool") or []) | set((p.get("signals") or {}).values())
    started = datetime.fromisoformat(state["start"]).replace(tzinfo=core.KST)
    years, book, errors = max(2, (now - started).days / 365 + 1), {}, []
    for c in sorted(codes):
        try:
            book[c] = fetch(c, years)
        except Exception as exc:
            errors.append(f"{c} 가격을 받지 못했어요 ({type(exc).__name__})")
    if errors:   # 가격이 하나라도 비면 잘못 판단할 수 있어서, 아무것도 하지 않고 다음 차례를 기다려요
        view = read("state.json", {})
        view.update(errors=errors, checked=now.astimezone(core.KST).strftime("%Y-%m-%dT%H:%M:%S"))
        write("state.json", view)
        print(errors)
        return view
    steady(state, book, now)
    today = f"{core.local(now, 'US'):%Y%m%d}"
    core.interest(state, book, now)
    core.corporate(state, book, today)
    done = core.settle(state, book)
    held = {c for sl in state["sleeves"].values() for c in sl["pos"]}
    px, fx = {c: book[c]["rows"][-1][2] for c in book}, book["KRW=X"]["rows"][-1][2]
    core.retire(state, plan, now)
    core.quarterly(state, plan, book, trading_day(now), px, fx)
    errors += core.decide(state, plan, book, now)

    # --- 보여줄 내용 ---
    names = {}
    for o in state["orders"]:
        names[o["code"]] = o["name"]
    parts = {k: core.value(sl, px, fx) for k, sl in state["sleeves"].items()}
    total, cash = sum(parts.values()), sum(sl["cash"] for sl in state["sleeves"].values())
    state["peak"] = max(state["peak"], total)
    state["mdd"] = min(state["mdd"], total / state["peak"] - 1)
    daily, day = state.setdefault("daily", {}), trading_day(now)
    daily[day] = {"v": round(total), "s": {k: round(v) for k, v in parts.items()}}
    ticks = state.setdefault("ticks", [])
    ticks.append([now.astimezone(core.KST).strftime("%Y-%m-%dT%H:%M"), round(total)])
    state["ticks"] = ticks[-600:]
    first = core.first_session(started.astimezone(timezone.utc), "US")

    def bench(code):
        rows = book[code]["rows"]
        base = next((r for r in rows if r[0] >= first), None)
        if not base:
            return lambda d: state["seed"]
        zero = base[1] * base[3] / base[2] * core.fx_on(book, base[0])

        def at(d):
            kept = daily.get(d, {}).get("b", {}).get(code)
            if d != day and kept:
                return kept   # 지난날은 그날 평가금액과 같은 순간에 계산해 둔 값을 써요
            r, rate = (rows[-1], fx) if d == day else (core.price_on(book, code, d, "close"), core.fx_on(book, d))   # 오늘은 평가금액과 같은 가격, 같은 환율로 계산해요
            return state["seed"] * r[3] * rate / zero if d >= base[0] and r else state["seed"]
        return at
    marks = {c: bench(c) for c in ("SPY", "QQQ")}
    daily[day]["b"] = {c: round(marks[c](day)) for c in marks}
    diary(state, plan, day, book, parts, total, marks)
    notes = sorted(read("notes.json", []) + list(state.get("diary", {}).values())[-120:], key=lambda n: n["at"], reverse=True)
    series = [{"d": d, "v": daily[d]["v"], **{c: round(marks[c](d)) for c in marks}} for d in sorted(daily)]
    positions = []
    for c in sorted(held | {c for sl in state["sleeves"].values() for c in sl["pos"]}):
        rate = fx if core.market(c) == "US" else 1
        qty = sum(sl["pos"][c]["qty"] for sl in state["sleeves"].values() if c in sl["pos"])
        cost = sum(sl["pos"][c]["cost"] for sl in state["sleeves"].values() if c in sl["pos"])
        if qty:
            v = qty * px[c] * rate
            positions.append({"code": c, "name": names.get(c, c), "qty": round(qty, 4), "price": px[c], "avg": cost / qty / rate, "value": v, "gain": v - cost, "rate": v / cost - 1, "weight": v / total * 100})
    sold = [o for o in state["orders"] if o["side"] == "sell" and (o.get("fill") or {}).get("qty")]
    view = {"seed": state["seed"], "start": state["start"], "total": total, "rate": total / state["seed"] - 1, "cash": cash, "cash_weight": cash / total * 100, "realized": state["realized"], "fees": state["fees"],
            "dividends": state["dividends"], "interest": state.get("interest", 0.0), "mdd": state["mdd"], "win": [sum(o["fill"]["gain"] > 0 for o in sold), len(sold)], "bench": {c: marks[c](day) / state["seed"] - 1 for c in marks},
            "series": series, "ticks": state["ticks"], "positions": sorted(positions, key=lambda p: -p["value"]), "orders": list(reversed(state["orders"][-400:])),
            "sleeves": [{"id": s["id"], "name": s["name"], "weight": s["weight"] * 100, "value": parts.get(s["id"], 0), "now": state["sleeves"][s["id"]]["memo"].get("why", ""), "day": state["sleeves"][s["id"]]["memo"].get("day"),
                         "held": [names.get(c, c) for c in state["sleeves"][s["id"]]["pos"]]} for s in plan["sleeves"]],
            "strategy": [{**plan["strategy"], "at": plan["strategy"].get("at") or state["start"]}] + plan.get("history", []), "notes": notes, "errors": errors,
            "at": now.astimezone(core.KST).strftime("%Y-%m-%dT%H:%M:%S"), "checked": now.astimezone(core.KST).strftime("%Y-%m-%dT%H:%M:%S")}
    write("book.json", state)
    write("state.json", view)
    (DATA.parent / "README.md").write_text(readme(view), encoding="utf-8")
    print(f"평가금액 {total:,.0f}원, 체결 {len(done)}건, 대기 {sum(not o.get('fill') for o in state['orders'])}건", errors)
    return view


def readme(v):
    pc = lambda x: f"{x * 100:+.1f}%"
    st = v["strategy"][0]
    out = ["# Claude 모의투자", "", "가상의 돈 3,000만 원을 정해진 규칙으로 운용하는 기록이에요. 진짜 돈이 아니고, 실제 주문은 나가지 않아요. 투자 권유도 아니에요.", "",
           f"**{v['at'][:16].replace('T', ' ')} 기준** (한국시간)", "", "| 평가금액 | 수익률 | S&P500을 샀다면 | 나스닥100을 샀다면 | 최대 하락 |", "|---|---|---|---|---|",
           f"| {v['total']:,.0f}원 | {pc(v['rate'])} | {pc(v['bench']['SPY'])} | {pc(v['bench']['QQQ'])} | {v['mdd'] * 100:.1f}% |", "", f"## 지금 전략: {st['name']}", "", st["summary"], ""]
    out += [f"- {x}" for x in st["how"]] + ["", "## 전략별 지금 상태", "", "| 전략 | 금액 | 지금 판단 |", "|---|---|---|"]
    out += [f"| {s['name']} | {s['value']:,.0f}원 | {s['now']} |" for s in v["sleeves"]]
    if v["positions"]:
        out += ["", "## 갖고 있는 종목", "", "| 종목 | 수량 | 평가금액 | 비중 | 손익 |", "|---|---|---|---|---|"] + [f"| {p['name']} ({p['code']}) | {p['qty']:,.0f} | {p['value']:,.0f}원 | {p['weight']:.1f}% | {pc(p['rate'])} |" for p in v["positions"]]
    out += ["", "## 운용 일지", ""]
    for n in v["notes"][:4]:
        out += [f"### {n['at'][:10]}", "", n["text"].replace("\n- ", "\n\n- ", 1), ""]
    out += ["", "## 최근 거래", ""]
    for o in v["orders"][:15]:
        f, side = o.get("fill"), "매수" if o["side"] == "buy" else "매도"
        what = f"{f['date']} 체결, {f['qty']:,.0f}주, {f['amount']:,.0f}원" if f and f["qty"] else (f"{f['date']} {f['note']}" if f else f"다음 장 시가에 체결 예정, 목표 비중 {o['target'] * 100:.0f}%")
        out.append(f"- **{side} {o['name']}** ({what})<br>{o['reason']}")
    out += ["", "---", "", "체결은 판단한 뒤 처음 열리는 장의 시가로 계산해요. 수수료는 해외 0.25%, 국내 0.015%이고, 배당은 세금을 떼고 더해요. 쉬는 현금에는 국내 단기금리 ETF의 실제 수익률만큼 이자를 붙여요. 양도소득세는 넣지 않았어요. 가격 출처는 Yahoo Finance예요.", ""]
    return "\n".join(out)


if __name__ == "__main__":
    main()
