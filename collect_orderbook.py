#!/usr/bin/env python3
"""
EVİN — Order Book veri toplayıcı (13. tur altyapısı, PAPER / veri toplama only)
=============================================================================

OKX public API ile en likit ~30 coin'in order book anlık görüntüsünü alır
ve JSONL dosyasına EKLER (üzerine yazmaz). Alım-satım YAPMAZ, bota ve
state dosyalarına DOKUNMAZ.

Neden var?
    12 backtest turunda gösterge ailesi ve funding/carry ailesi sağlam
    kenar vermedi. Sıradaki ciddi aday: order book akışı — defter
    dengesizliğinin kısa vadeli yönü öngörüp öngörmediği.
    OKX public API geçmiş order book vermez; sadece canlı anlık görüntü
    verir. O yüzden önce veri biriktirmek gerekir.

Çalışma:
    python3 collect_orderbook.py --once
    python3 collect_orderbook.py --out /tmp/ob_test/snapshots.jsonl --coins 30

    Bir çalışma = 30 satır (coin başına 1 satır), her satır 1 JSON nesnesi.
    Tetikleme ~15 dakikada bir (GitHub Actions + cron-job.org) varsayılır:
    günde ~96 çalışma ≈ 2.880 satır.

DÜRÜST SINIR (okumadan yükleme):
    15 dakikalık anlık görüntüler order book AKIŞININ tamamını yakalayamaz
    — akış saniyeler içinde olur. Bu veriyle test edilebilecek tek soru:
    "15 dakikalık defter dengesizliği, SONRAKİ 15 dk / 1 saatlik yönü
    öngörüyor mu?" Kaba ama geçerli bir testtir. Saniyelik akış için
    WebSocket ile sürekli dinleyen bir sunucu (VPS) gerekir; bu script
    onu yapmaz.

Çıktı satırı (JSONL, tek satır = 1 coin):
    run_id, ts (UTC ISO), ts_ms, symbol, instId, last, bid_px, ask_px,
    mid, spread, spread_bps, bids [[fiyat, miktar] x20],
    asks [[fiyat, miktar] x20], bid_vol, ask_vol, bid_notional,
    ask_notional, imbalance_vol, imbalance_notional, vol_usdt_24h
    imbalance = (bid - ask) / (bid + ask): +1 = alıcı ağırlıklı,
    -1 = satıcı ağırlıklı.
"""

import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

import requests

BASE_URL = "https://www.okx.com"
TIMEOUT = 10
DEFAULT_COINS = 30
DEFAULT_LEVELS = 20
DEFAULT_WORKERS = 8
TRADABLE_MIN_VOL_USDT_24H = 1_000_000
NEW_LISTING_DAYS = 7

# Kripto-disi bloklist (2026-12-12 duzeltme paketi): bot_g20v.py'deki
# NON_CRYPTO_BLOCKLIST'in birebir kopyasi (147 sembol, backtest_liq1
# sonucu). Hisse/ETF/emtia/forex perpetual'lari (TSLA, XAU, SOXL...)
# en likit 30'a girip order book verisini kirletiyordu; toplayici
# artik en likit 30 KRIPTO coini alir. Bot tarafinda liste degisirse
# burasi da guncellenmeli.
NON_CRYPTO_BLOCKLIST = frozenset({
    "SPCX-USDT-SWAP", "SNXX-USDT-SWAP", "MINIMAX-USDT-SWAP",  # 2026-12-12 denetim: hisse/ETF, bloklistte eksikti
    "AAOI-USDT-SWAP", "AAPL-USDT-SWAP", "ADBE-USDT-SWAP", "AEHR-USDT-SWAP",
    "AMAT-USDT-SWAP", "AMC-USDT-SWAP", "AMD-USDT-SWAP", "AMZN-USDT-SWAP",
    "ANTHROPIC-USDT-SWAP", "APLD-USDT-SWAP", "APP-USDT-SWAP", "ARM-USDT-SWAP",
    "ASML-USDT-SWAP", "AVGO-USDT-SWAP", "BILL-USDT-SWAP", "BMNR-USDT-SWAP",
    "BRKB-USDT-SWAP", "BZ-USDT-SWAP", "CIEN-USDT-SWAP", "CL-USDT-SWAP",
    "COHR-USDT-SWAP", "COIN-USDT-SWAP", "COST-USDT-SWAP", "CRCL-USDT-SWAP",
    "CRDO-USDT-SWAP", "CRM-USDT-SWAP", "CRWD-USDT-SWAP", "CRWV-USDT-SWAP",
    "CSCO-USDT-SWAP", "CSOPSAMSUNG2L-USDT-SWAP", "CSOPSKHYNIX2L-USDT-SWAP",
    "CVX-USDT-SWAP", "CXMT-USDT-SWAP", "DELL-USDT-SWAP", "DKNG-USDT-SWAP",
    "EWJ-USDT-SWAP", "EWY-USDT-SWAP", "EWZ-USDT-SWAP", "F-USDT-SWAP",
    "GEV-USDT-SWAP", "GLW-USDT-SWAP", "GME-USDT-SWAP", "GOOGL-USDT-SWAP",
    "GPRO-USDT-SWAP", "GPS-USDT-SWAP", "HIMS-USDT-SWAP", "HOOD-USDT-SWAP",
    "HPE-USDT-SWAP", "HYUNDAI-USDT-SWAP", "IBM-USDT-SWAP", "INTC-USDT-SWAP",
    "IONQ-USDT-SWAP", "IREN-USDT-SWAP", "ISRG-USDT-SWAP", "IWM-USDT-SWAP",
    "JNJ-USDT-SWAP", "JP225-USDT-SWAP", "KIOXIA-USDT-SWAP", "KLAC-USDT-SWAP",
    "KO-USDT-SWAP", "KR200-USDT-SWAP", "LLY-USDT-SWAP", "LRCX-USDT-SWAP",
    "LUNR-USDT-SWAP", "MARA-USDT-SWAP", "META-USDT-SWAP", "MRK-USDT-SWAP",
    "MRNA-USDT-SWAP", "MRVL-USDT-SWAP", "MSFT-USDT-SWAP", "MSTR-USDT-SWAP",
    "MU-USDT-SWAP", "NBIS-USDT-SWAP", "NET-USDT-SWAP", "NFLX-USDT-SWAP",
    "NG-USDT-SWAP", "NOK-USDT-SWAP", "NOW-USDT-SWAP", "NVDA-USDT-SWAP",
    "NVDL-USDT-SWAP", "OKTA-USDT-SWAP", "OL-USDT-SWAP", "ON-USDT-SWAP",
    "OPENAI-USDT-SWAP", "ORCL-USDT-SWAP", "OSCR-USDT-SWAP", "OUST-USDT-SWAP",
    "PLTR-USDT-SWAP", "POPMART-USDT-SWAP", "PYPL-USDT-SWAP", "QCOM-USDT-SWAP",
    "QQQ-USDT-SWAP", "RDDT-USDT-SWAP", "RDW-USDT-SWAP", "RIOT-USDT-SWAP",
    "RIVN-USDT-SWAP", "RKLB-USDT-SWAP", "ROK-USDT-SWAP", "SAMSUNG-USDT-SWAP",
    "SHEIN-USDT-SWAP", "SHOP-USDT-SWAP", "SKHY-USDT-SWAP", "SKHYNIX-USDT-SWAP",
    "SMCI-USDT-SWAP", "SMH-USDT-SWAP", "SNDK-USDT-SWAP", "SNOW-USDT-SWAP",
    "SOFTBANK-USDT-SWAP", "SONY-USDT-SWAP", "SOXL-USDT-SWAP", "SOXS-USDT-SWAP",
    "SPX-USDT-SWAP", "SPY-USDT-SWAP", "SQQQ-USDT-SWAP", "TER-USDT-SWAP",
    "TMF-USDT-SWAP", "TQQQ-USDT-SWAP", "TSEM-USDT-SWAP", "TSLA-USDT-SWAP",
    "TSLL-USDT-SWAP", "TSM-USDT-SWAP", "TTMI-USDT-SWAP", "TTWO-USDT-SWAP",
    "TWLO-USDT-SWAP", "UNH-USDT-SWAP", "URNM-USDT-SWAP", "US100-USDT-SWAP",
    "US500-USDT-SWAP", "USO-USDT-SWAP", "UVXY-USDT-SWAP", "WDC-USDT-SWAP",
    "WMT-USDT-SWAP", "XAG-USDT-SWAP", "XAU-USDT-SWAP", "XBI-USDT-SWAP",
    "XCU-USDT-SWAP", "XIAOMI-USDT-SWAP", "XLE-USDT-SWAP", "XOM-USDT-SWAP",
    "XPD-USDT-SWAP", "XPT-USDT-SWAP", "ZHIPU-USDT-SWAP", "ZHONGJI-USDT-SWAP",
    "ZM-USDT-SWAP",
})


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def log(msg: str) -> None:
    print(f"[{datetime.now(timezone.utc).strftime('%H:%M:%S')}Z] {msg}", flush=True)


def okx_get(path: str, params: dict | None = None) -> dict:
    """OKX public GET. API key gerekmez. Hata olursa exception firlatir."""
    url = BASE_URL + path
    r = requests.get(url, params=params or {}, timeout=TIMEOUT)
    r.raise_for_status()
    data = r.json()
    if data.get("code") != "0":
        raise RuntimeError(f"OKX hatasi {path}: {data.get('msg')} (code={data.get('code')})")
    return data


def fetch_top_coins(n: int) -> list[dict]:
    """24s USDT hacmine gore en likit n KRIPTO coin (live + hacim >= 1M + 7 gunden eski; kripto-disi bloklist haric)."""
    inst = okx_get("/api/v5/public/instruments", {"instType": "SWAP"})["data"]
    inst_by_id = {x["instId"]: x for x in inst}
    # 2026-12-13: sabit bloklist yetmiyor (TEAM/KUAISHOU gibi hisse
    # perplari eksikti). OKX instCategory: "1" = Crypto; digerleri
    # disarida. Alan hic gelmezse bloklist davranisina donulur.
    has_category = any(str(x.get("instCategory") or "") for x in inst)
    tickers = okx_get("/api/v5/market/tickers", {"instType": "SWAP"})["data"]

    now_ms = int(time.time() * 1000)
    coins: list[dict] = []
    for t in tickers:
        inst_id = t.get("instId", "")
        if not inst_id.endswith("-USDT-SWAP"):
            continue
        if inst_id in NON_CRYPTO_BLOCKLIST:
            continue
        symbol = inst_id.replace("-USDT-SWAP", "")
        try:
            last = float(t.get("last") or 0)
            vol_ccy = float(t.get("volCcy24h") or 0)
        except (TypeError, ValueError):
            continue
        if last <= 0:
            continue
        vol_usdt = last * vol_ccy
        info = inst_by_id.get(inst_id, {})
        if info.get("state") != "live":
            continue
        if has_category and str(info.get("instCategory") or "") != "1":
            continue
        if vol_usdt < TRADABLE_MIN_VOL_USDT_24H:
            continue
        list_time = info.get("listTime")
        if list_time:
            try:
                age_days = (now_ms - int(list_time)) / 86_400_000
            except (TypeError, ValueError):
                age_days = None
            if age_days is not None and age_days < NEW_LISTING_DAYS:
                continue
        coins.append({
            "symbol": symbol,
            "instId": inst_id,
            "vol_usdt_24h": round(vol_usdt, 2),
        })
    coins.sort(key=lambda c: c["vol_usdt_24h"], reverse=True)
    return coins[:n]


def fetch_snapshot(coin: dict, levels: int, run_id: str) -> dict:
    """Bir coin'in order book + ticker anlik goruntusu."""
    inst_id = coin["instId"]
    books = okx_get("/api/v5/market/books", {"instId": inst_id, "sz": str(levels)})["data"][0]
    ticker = okx_get("/api/v5/market/ticker", {"instId": inst_id})["data"][0]

    # OKX books: [fiyat, miktar, ..., adet] — ilk iki alan yeterli
    bids = [[float(b[0]), float(b[1])] for b in books.get("bids", [])]
    asks = [[float(a[0]), float(a[1])] for a in books.get("asks", [])]
    if not bids or not asks:
        raise RuntimeError(f"Defter bos: {inst_id}")

    last = float(ticker.get("last") or 0)
    if last <= 0:
        raise RuntimeError(f"Gecersiz ticker fiyati: {inst_id}")

    best_bid = bids[0][0]
    best_ask = asks[0][0]
    mid = (best_bid + best_ask) / 2
    spread = best_ask - best_bid

    bid_vol = sum(size for _, size in bids)
    ask_vol = sum(size for _, size in asks)
    bid_notional = sum(price * size for price, size in bids)
    ask_notional = sum(price * size for price, size in asks)

    vol_total = bid_vol + ask_vol
    not_total = bid_notional + ask_notional
    imbalance_vol = (bid_vol - ask_vol) / vol_total if vol_total > 0 else None
    imbalance_notional = (
        (bid_notional - ask_notional) / not_total if not_total > 0 else None
    )

    ts_ms = int(time.time() * 1000)
    return {
        "run_id": run_id,
        "ts": datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc).isoformat().replace("+00:00", "Z"),
        "ts_ms": ts_ms,
        "symbol": coin["symbol"],
        "instId": inst_id,
        "last": last,
        "bid_px": best_bid,
        "ask_px": best_ask,
        "mid": mid,
        "spread": spread,
        "spread_bps": round(spread / mid * 10_000, 4) if mid > 0 else None,
        "bids": bids,
        "asks": asks,
        "bid_vol": round(bid_vol, 4),
        "ask_vol": round(ask_vol, 4),
        "bid_notional": round(bid_notional, 2),
        "ask_notional": round(ask_notional, 2),
        "imbalance_vol": round(imbalance_vol, 4) if imbalance_vol is not None else None,
        "imbalance_notional": round(imbalance_notional, 4) if imbalance_notional is not None else None,
        "vol_usdt_24h": coin["vol_usdt_24h"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="EVIN order book veri toplayici")
    parser.add_argument("--out", default=None,
                        help="JSONL dosyasi (varsayilan: script yanindaki data/orderbook_snapshots.jsonl)")
    parser.add_argument("--once", action="store_true",
                        help="Tek seferlik calisma (script her zaman bir kez calisip cikar; bot_g20v.py ile tutarli arayuz)")
    parser.add_argument("--coins", type=int, default=DEFAULT_COINS,
                        help="Kac coin taranacak (varsayilan 30)")
    parser.add_argument("--levels", type=int, default=DEFAULT_LEVELS,
                        help="Defter seviyesi (varsayilan 20)")
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS,
                        help="Paralel isci sayisi (varsayilan 8)")
    args = parser.parse_args()

    script_dir = os.path.dirname(os.path.abspath(__file__))
    out_path = args.out or os.path.join(script_dir, "data", "orderbook_snapshots.jsonl")
    _out_dir = os.path.dirname(os.path.abspath(out_path))
    os.makedirs(_out_dir, exist_ok=True)

    t0 = time.time()
    run_id = now_iso()
    log(f"EVIN order book toplayici baslatiliyor — {args.coins} coin, {args.levels} seviye")

    try:
        coins = fetch_top_coins(args.coins)
    except Exception as e:  # noqa: BLE001
        log(f"HATA: evren cekilemedi: {e}")
        return 1
    log(f"Evren: {len(coins)} coin (ilk 5: {', '.join(c['symbol'] for c in coins[:5])})")
    if not coins:
        log("HATA: taranacak coin yok.")
        return 1

    snapshots: list[dict] = []
    failed: list[str] = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(fetch_snapshot, c, args.levels, run_id): c for c in coins}
        for fut in as_completed(futures):
            coin = futures[fut]
            try:
                snapshots.append(fut.result())
            except Exception as e:  # noqa: BLE001
                failed.append(f"{coin['symbol']} ({e})")
    if failed:
        log(f"  Basarisiz: {len(failed)} coin — {', '.join(failed[:5])}")

    snapshots.sort(key=lambda s: s["ts_ms"])
    with open(out_path, "a", encoding="utf-8") as f:
        for snap in snapshots:
            f.write(json.dumps(snap, separators=(",", ":"), ensure_ascii=False) + "\n")

    dur = time.time() - t0
    size_bytes = os.path.getsize(out_path)
    with open(out_path, "rb") as f:
        total_lines = sum(1 for _ in f)
    avg_line = size_bytes / total_lines if total_lines else 0
    runs_per_day = 96  # 15 dakikada bir
    est_mb_day = len(snapshots) * avg_line * runs_per_day / 1_000_000
    log(f"Yazildi: {len(snapshots)} satir -> {out_path}")
    log(f"Sure: {dur:.1f} sn | Dosya: {total_lines} satir, {size_bytes/1_000_000:.2f} MB | "
        f"Ortalama satir: {avg_line:.0f} bayt | Tahmini buyume: ~{est_mb_day:.1f} MB/gun "
        f"({runs_per_day} calisma/gun, 15 dk aralik)")

    if not snapshots:
        log("HATA: hic anlik goruntu alinamadi.")
        return 1
    if len(snapshots) < max(1, len(coins) // 2):
        # Kismi basari yesil gorunmesin: yarisindan azi alindiysa
        # veri boslugu gorunur olsun (yazilan satirlar korunur).
        log(f"HATA: sadece {len(snapshots)}/{len(coins)} coin alinabildi.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
