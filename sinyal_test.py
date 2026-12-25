#!/usr/bin/env python3
"""Sinyal gucu testi: her 1H 50 mum kirilimini olcer. Islem acmaz, state'e dokunmaz.
bot_g20v.py ile ayni klasorde calisir."""
import argparse, bisect, csv, os, statistics as st, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import bot_g20v as b

H = 3_600_000
HORIZONS = (4, 12, 24, 60)
FEE = b.FEE_RATE_ROUNDTRIP * 100   # yuzde

def history(inst, bar, count):
    """Kapanmis mumlar, eskiden yeniye: (ts, high, low, close, usdt_hacim, baz_hacim)."""
    rows, after = {}, None
    while len(rows) < count:
        p = {"instId": inst, "bar": bar, "limit": "100"}
        if after:
            p["after"] = str(after)
        time.sleep(0.8)   # 8 isci x 0.8 sn = en fazla ~10 istek/sn
        data = b.okx_get("/api/v5/market/history-candles", p)["data"]
        if not data:
            break
        for r in data:
            if r[8] == "1":
                rows[int(r[0])] = (int(r[0]), float(r[2]), float(r[3]), float(r[4]),
                                   float(r[7]), float(r[5]))
        oldest = min(int(r[0]) for r in data)
        if after is not None and oldest >= after:
            break
        after = oldest
    return [rows[k] for k in sorted(rows)]

def to_4h(c):
    """1H mumlardan yalniz tam (4 mumluk) 4H mumlar."""
    g = {}
    for x in c:
        g.setdefault(x[0] // (4 * H), []).append(x)
    return [(k * 4 * H, max(x[1] for x in v), min(x[2] for x in v), v[-1][3])
            for k, v in sorted(g.items()) if len(v) == 4]

def events(sym, c, btc_close, gates):
    if len(c) < 300:
        return []
    ts = [x[0] for x in c]; hi = [x[1] for x in c]; lo = [x[2] for x in c]
    cl = [x[3] for x in c]; vol = [x[5] for x in c]
    atr = b.atr_series(hi, lo, cl)
    f = to_4h(c)
    if len(f) < 60:
        return []
    fc = [x[3] for x in f]
    e9, e21 = b.ema(fc, 9), b.ema(fc, 21)
    adx = b.adx_series([x[1] for x in f], [x[2] for x in f], fc)
    fend = [x[0] + 4 * H for x in f]
    out, last = [], {}
    for i in range(max(200, b.BREAKOUT_N), len(c)):
        top = max(hi[i-b.BREAKOUT_N:i])
        bot = min(lo[i-b.BREAKOUT_N:i])
        d = 1 if cl[i] > top else -1 if cl[i] < bot else 0
        if not d or ts[i] - last.get(d, 0) < 24 * H:   # ayni yonde 24 saatte 1 olay
            continue
        j = bisect.bisect_right(fend, ts[i] + H) - 1   # son tamamlanmis 4H (ileriye bakma yok)
        avg = sum(vol[i-20:i]) / 20
        if j < 30 or adx[j] is None or avg <= 0 or atr[i] <= 0:
            continue
        last[d] = ts[i]
        ev = {"symbol": sym, "ts": ts[i], "yon": "LONG" if d == 1 else "SHORT",
              "trend": int((e9[j] > e21[j]) == (d == 1)), "adx": adx[j],
              "hacim_x": vol[i] / avg,
              "mesafe_atr": ((cl[i] - top) if d == 1 else (bot - cl[i])) / atr[i],
              "likidite": sum(x[4] for x in c[i-23:i+1]),
              "kapi": int(gates.get((ts[i] + H), False))}
        for h in HORIZONS:
            k = bisect.bisect_left(ts, ts[i] + h * H)
            net = vs = None
            if k < len(ts) and ts[k] == ts[i] + h * H:
                r = (cl[k] / cl[i] - 1) * 100
                net = d * r - FEE
                a, z = btc_close.get(ts[i]), btc_close.get(ts[k])
                if a and z:
                    vs = d * (r - (z / a - 1) * 100) - FEE
            ev[f"net{h}"], ev[f"btc{h}"] = net, vs
        out.append(ev)
    return out

def gate_map(start, end):
    """Her saat icin BTC 1D kapisi (o ana kadar kapanmis gunluk mumlarla)."""
    d = history("BTC-USDT-SWAP", "1D", (end - start) // (24 * H) + 120)
    hi = [x[1] for x in d]; lo = [x[2] for x in d]; cl = [x[3] for x in d]
    adx, atr = b.adx_series(hi, lo, cl), b.atr_series(hi, lo, cl)
    ends = [x[0] + 24 * H for x in d]
    out = {}
    for t in range(start // H * H, end + H, H):
        j = bisect.bisect_right(ends, t) - 1
        if j >= 40 and adx[j] is not None:
            med = st.median(atr[j-20:j])
            out[t] = adx[j] >= b.GATE_ADX_MIN and atr[j] > med * b.VOL_GATE_FACTOR
    return out

def stat(evs, key):
    """Gunluk ortalamalarla ayni agirlikta ort, kazanma ve t.

    Ayni gun icindeki cok sayida sinyal tek bir gunluk gozlem gibi agirliklanir;
    boylece rapordaki ortalama ile t degerinin isareti/agirligi tutarli olur.
    """
    v = [(e["ts"] // (24 * H), e[key]) for e in evs if e[key] is not None]
    if len(v) < 30:
        return f"az veri ({len(v)})"
    days = {}
    for day, x in v:
        days.setdefault(day, []).append(x)
    m = [sum(x) / len(x) for x in days.values()]
    win = [sum(x > 0 for x in xs) / len(xs) for xs in days.values()]
    t = st.mean(m) / (st.stdev(m) / len(m) ** 0.5) if len(m) > 2 and st.stdev(m) > 0 else 0
    return (f"n={len(v)} gun={len(m)} ort={st.mean(m):+.2f}% "
            f"kazanma={100*st.mean(win):.0f}% t={t:+.1f}")

def report(evs, cut):
    # Likidite esigi yalniz kesif doneminden hesaplanir; kontrol donemi
    # (son 30 gun) esik secimine karismaz.
    discovery = [e for e in evs if e["ts"] < cut]
    liq = sorted(e["likidite"] for e in (discovery or evs))
    big = liq[min(len(liq) - 1, int(len(liq) * 0.8))]
    base = lambda e: (e["trend"]
                      and e["adx"] >= (b.ADX_MIN_LONG if e["yon"] == "LONG" else b.ADX_MIN_SHORT)
                      and e["hacim_x"] >= b.VOL_MULT)
    groups = {
        "Tum kirilimlar": lambda e: True,
        "Botun sinyali": base,
        "Bot + BTC kapisi": lambda e: base(e) and e["kapi"],
        "Bot + en likit %20": lambda e: base(e) and e["likidite"] >= big,
        "Bot + diger %80": lambda e: base(e) and e["likidite"] < big,
        "Trend uyumlu": lambda e: e["trend"],
        "Trende karsi": lambda e: not e["trend"],
        "ADX 35+": lambda e: e["adx"] >= 35,
        "Hacim 3x+": lambda e: e["hacim_x"] >= 3,
        "Mesafe <0.3 ATR": lambda e: e["mesafe_atr"] < 0.3,
        "Mesafe 1+ ATR": lambda e: e["mesafe_atr"] >= 1,
    }
    lines = ["# Sinyal testi", "",
             "ort/kazanma/t: gunluk ortalamalarla ayni agirlikta, komisyon sonrasi. t: 2'nin altiysa sansa yakin.",
             "KESIF = son 30 gunden onceki donem, KONTROL = son 30 gun. Ikisinde de arti olmayan filtreye guvenme.",
             "Likidite esigi yalniz KESIF doneminden hesaplandi; ADX/hacim esikleri bot sabitlerinden okundu.", ""]
    for yon in ("LONG", "SHORT"):
        lines.append(f"## {yon}")
        for name, fn in groups.items():
            g = [e for e in evs if e["yon"] == yon and fn(e)]
            lines.append(f"### {name}")
            for h in HORIZONS:
                old = [e for e in g if e["ts"] + h * H < cut]
                new = [e for e in g if e["ts"] >= cut]
                lines.append(f"- {h}sa KESIF {stat(old, f'net{h}')} | KONTROL {stat(new, f'net{h}')} "
                             f"| BTC'ye gore KONTROL {stat(new, f'btc{h}')}")
    return "\n".join(lines)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=180)
    args = ap.parse_args()
    end = int(time.time() * 1000)
    n = args.days * 24 + 200
    coins = [c for c in b.fetch_universe() if c["liquid"]]
    btc = history("BTC-USDT-SWAP", "1H", n)
    btc_close = {x[0]: x[3] for x in btc}
    gates = gate_map(end - n * H, end)
    failed = []
    def one(c):
        try:
            return events(c["symbol"], history(c["instId"], "1H", n), btc_close, gates)
        except Exception as e:
            failed.append(c["symbol"]); print(c["symbol"], "atlandi:", e, flush=True)
            return []
    with ThreadPoolExecutor(max_workers=8) as ex:
        evs = [e for r in ex.map(one, coins) for e in r]
    if not evs:
        print("Hic olay bulunamadi."); return 1
    with open("sinyal_olaylari.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(evs[0])); w.writeheader(); w.writerows(evs)
    txt = report(evs, end - 30 * 24 * H) + f"\n\n{len(coins)} coin, {len(failed)} atlandi, {len(evs)} kirilim."
    Path("sinyal_ozet.md").write_text(txt, encoding="utf-8")
    print(txt)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(txt)
    return 0

if __name__ == "__main__":
    sys.exit(main())
