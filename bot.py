#!/usr/bin/env python3
"""
EVİN — OKX paper-trading botu (sanal / paper only)
================================================================
- Gercek para YOK, API key YOK, gercek emir YOK.
- Sadece OKX public API'den market verisi okur, sanal islem acar/kapatir.
- Sonuclari state.json dosyasina yazar; panel bu dosyayi okur.

Evren (guncel kapsam):
- OKX instruments endpoint'inden tum USDT perpetual (SWAP) semboller
  dinamik olarak cekilir. 24 saatlik USDT hacmine gore siralanir.
- Likit kabul: state == "live" VE 24s USDT hacmi >= 1.000.000 USDT
  VE listeleneli en az 7 gun olmus olmasi.
- Likit olmayan / cok dusuk hacimli / yeni listelenmis coinlere islem
  ACILMAZ; sadece izleme listesinde (watchlist) gosterilir.
- Rate limit'e takilmamak icin tarama kademeli: her dongude sadece
  bir grup (BATCH_SIZE = 20 coin) icin mum cekilir, gruplar sirayla
  doner. Acik pozisyonlar ise her dongude kontrol edilir (risk icin).

Strateji (15dk mum — Patron 2026-12-09: 5dk gürültü çok, kazanma düşük):
- EMA 9 / EMA 21 kesisimi + momentum + hacim onayi.
- EMA9 > EMA21, momentum yukari, hacim ortalamanin ustundeyse LONG.
- EMA9 < EMA21, momentum asagi, hacim ortalamanin ustundeyse SHORT.
- Cift yonlu. Sadece long degil.
- Sinyal filtreleri (sadece yeni islem acarken): BTC 15dk trendine ters
  yon islem acilmaz; 1h trend ters yondeyse sinyal engellenir;
  order book dengesizligi sinyalin tersi yondeyse, funding cok
  kalabalik taraftaysa veya open interest belirgin dusuyorsa da
  engellenir. Engellenen sinyal state.json'da filtered/filter_reason
  ile isaretlenir.

Risk:
- Sanal bakiye: 10.000 USDT
- Islem basina risk: %1
- Kaldirac: max 10x (sabit 10x kullanilir)
- Stop-loss: giristen %1,0 uzaklikta, take-profit: %2,0 (1:2)
- Gunluk zarar limiti YOK — bot zararda da durmadan calisir
  (Patron 2026-12-08: "gunluk limit yok hep calissin").
- Max 10 acik pozisyon, max tutma 120 dakika.
- Islem ucreti varsayimi: gidis-donus toplam %0,10 (notional uzerinden).

Calistirma:
    python3 bot.py --once --scan-batches 3   # tek seferlik test / tarama
    python3 bot.py                            # 7/24 dongu (30 sn aralikla)
    python3 bot.py --interval 30 --batch-size 20
Durdurma: Ctrl+C
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import requests

BASE_URL = "https://www.okx.com"
TIMEOUT = 10

# --- Sabitler ---------------------------------------------------------
START_BALANCE = 10_000.0
RISK_PER_TRADE = 0.01          # %1
MAX_LEVERAGE = 10
LEVERAGE = 10
SL_PCT = 0.01                 # %1,0
TP_PCT = 0.02                  # %2,0
DAILY_MAX_LOSS_PCT = 0.0       # %0 = günlük limit YOK (Sanal 2026-12-08: "günlük limit yok hep çalışsın")
MAX_OPEN_POSITIONS = 10
MAX_HOLD_MINUTES = 120
FEE_RATE_ROUNDTRIP = 0.001     # %0,10

BAR = "15m"
CANDLE_LIMIT = 100

# Evren / tarama
TRADABLE_MIN_VOL_USDT_24H = 1_000_000.0
NEW_LISTING_DAYS = 7
BATCH_SIZE = 20
LOOP_INTERVAL = 30             # saniye
UNIVERSE_REFRESH_MINUTES = 60

MOMENTUM_LOOKBACK = 5          # mum
MOMENTUM_MIN_PCT = 0.20        # %0,20 (eskiden %0,05 — cok gevsekti)
EMA_SEP_MIN_PCT = 0.05         # %0,05 (eskiden %0,02 — cok gevsekti)
VOLUME_RATIO_MIN = 1.0         # son hacim >= ortalamanin %100'u (eskiden %80'i)

# Sinyal filtreleri — sadece YENI pozisyon acarken uygulanir.
# Acik pozisyon yonetimi (SL / TP / sinyal donusu / max sure) degismez.
BTC_FILTER = True   # BTC 5m EMA9/EMA21 trendine ters yon islem acma
MTF_FILTER = True   # 15m/1h trend ters yondeyse sinyali engelle
OB_FILTER = True    # Order book dengesizligi sinyalin tersi yondeyse engelle
OB_IMBALANCE_MIN = 0.2   # |ob_imbalance| esigi (-1...+1 arasi)
FUNDING_FILTER = True    # Funding cok kalabalik taraftaysa o yonu engelle
FUNDING_RATE_MAX = 0.0005  # |funding_rate| esigi (8 saatlik oran)
OI_FILTER = True         # OI belirgin dusuyorsa sinyal yonuyle celisir, engelle
OI_DROP_MIN_PCT = 2.0    # OI dusus esigi (%)

# Cekirdek coinler (hacim siralamasinda zaten en ustteler; testte
# ilk grupta olduklarini garanti etmek icin ayrica tutulur)
CORE_SYMBOLS = ["BTC", "ETH", "SOL", "BNB", "XRP", "DOGE",
                "ADA", "AVAX", "LINK", "LTC", "DOT", "NEAR"]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def log(msg: str) -> None:
    print(f"[{datetime.now(timezone.utc).strftime('%H:%M:%S')}Z] {msg}", flush=True)


# --- OKX public API ----------------------------------------------------
def okx_get(path: str, params: dict | None = None) -> dict:
    """OKX public GET. API key gerekmez. Hata olursa exception firlatir."""
    url = BASE_URL + path
    r = requests.get(url, params=params or {}, timeout=TIMEOUT)
    r.raise_for_status()
    data = r.json()
    if data.get("code") != "0":
        raise RuntimeError(f"OKX hatasi {path}: {data.get('msg')} (code={data.get('code')})")
    return data


def fetch_universe() -> list[dict]:
    """
    Tum USDT-SWAP sembollerini cek, 24s USDT hacmine gore sirala.
    USDT hacim vekili: last * volCcy24h
    (OKX'te volCcy24h baz varlik cinsindendir; last ile carpinca
    USDT karsiligi cikar. Bu, SATS/PEPE gibi dusuk fiyatli coinlerde
    ham volCcy ile siralamanin yarattigi yanlisligi duzeltir.)
    """
    inst = okx_get("/api/v5/public/instruments", {"instType": "SWAP"})["data"]
    inst_by_id = {x["instId"]: x for x in inst}
    tickers = okx_get("/api/v5/market/tickers", {"instType": "SWAP"})["data"]

    now_ms = int(time.time() * 1000)
    coins: list[dict] = []
    for t in tickers:
        inst_id = t.get("instId", "")
        if not inst_id.endswith("-USDT-SWAP"):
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
        state = info.get("state", "")
        list_time = info.get("listTime")
        age_days: float | None = None
        newly_listed = False
        if list_time:
            try:
                age_days = (now_ms - int(list_time)) / 86_400_000
                newly_listed = age_days < NEW_LISTING_DAYS
            except (TypeError, ValueError):
                age_days = None
        liquid = (
            state == "live"
            and vol_usdt >= TRADABLE_MIN_VOL_USDT_24H
            and not newly_listed
        )
        coins.append({
            "symbol": symbol,
            "instId": inst_id,
            "price": last,
            "vol_usdt_24h": round(vol_usdt, 2),
            "state": state,
            "age_days": round(age_days, 1) if age_days is not None else None,
            "newly_listed": newly_listed,
            "liquid": liquid,
        })
    coins.sort(key=lambda c: c["vol_usdt_24h"], reverse=True)
    return coins



def fetch_ticker(inst_id: str) -> dict:
    """Guncel ticker fiyatini ve 24s verisini al."""
    data = okx_get("/api/v5/market/ticker", {"instId": inst_id})["data"]
    if not data:
        raise RuntimeError(f"Ticker verisi bos: {inst_id}")
    item = data[0]
    last = float(item.get("last") or 0)
    if last <= 0:
        raise RuntimeError(f"Gecersiz ticker fiyati: {inst_id}")
    return {"last": last, "bid": float(item.get("bidPx") or 0),
            "ask": float(item.get("askPx") or 0)}

def fetch_candles(inst_id: str, limit: int = CANDLE_LIMIT, bar: str = BAR) -> list[dict]:
    """Mumlar. OKX en yeniden eskiye doner; biz eskiye gore siralariz.
    bar: 5m / 15m / 1h gibi (15m ve 1h trend modulleri icin de kullanilir)."""
    data = okx_get("/api/v5/market/candles",
                   {"instId": inst_id, "bar": bar, "limit": str(limit)})["data"]
    candles = []
    for row in data:
        # [ts, open, high, low, close, vol, volCcy, volCcyQuote, confirm]
        # confirm: "1" = kapanmis mum, "0" = henuz kapanmamis (canli) mum
        candles.append({
            "ts": int(row[0]),
            "open": float(row[1]),
            "high": float(row[2]),
            "low": float(row[3]),
            "close": float(row[4]),
            "vol": float(row[5]),
            "confirm": (row[8] == "1") if len(row) > 8 else True,
        })
    candles.sort(key=lambda c: c["ts"])
    return candles


# --- Ek modül verileri (BEKLİYOR 6 modül için, public API, key yok) ---
# Her fonksiyon hata verirse None doner; o sembol icin ilgili modul
# BEKLIYOR kalir (sahte oy yok). Alim-satim mantigina hic dokunmazlar,
# sadece paneldeki 6 modul icin gercek veri saglarlar.
def fetch_trend(inst_id: str, bar: str) -> str | None:
    """15m / 1h EMA 9/21 yonu: YUKARI / ASAGI / YATAY (kapanmis mumlarla)."""
    try:
        candles = fetch_candles(inst_id, limit=40, bar=bar)
        if candles and not candles[-1].get("confirm", True):
            candles = candles[:-1]
        if len(candles) < 30:
            return None
        closes = [c["close"] for c in candles]
        e9, e21 = ema(closes, 9)[-1], ema(closes, 21)[-1]
        if e9 > e21:
            return "YUKARI"
        if e9 < e21:
            return "ASAGI"
        return "YATAY"
    except Exception:  # noqa: BLE001
        return None


def fetch_orderbook_imbalance(inst_id: str) -> float | None:
    """Order book bid/ask dengesizligi: -1.0 (satici agirlikli) .. +1.0 (alici agirlikli)."""
    try:
        data = okx_get("/api/v5/market/books", {"instId": inst_id, "sz": "20"})["data"][0]
        bids = sum(float(b[1]) for b in data.get("bids", []))
        asks = sum(float(a[1]) for a in data.get("asks", []))
        total = bids + asks
        if total <= 0:
            return None
        return round((bids - asks) / total, 4)
    except Exception:  # noqa: BLE001
        return None


def fetch_funding_rate(inst_id: str) -> float | None:
    """Funding rate (8 saatlik). Pozitif = long'lar short'lara oder."""
    try:
        data = okx_get("/api/v5/public/funding-rate", {"instId": inst_id})["data"][0]
        return float(data.get("fundingRate"))
    except Exception:  # noqa: BLE001
        return None


def fetch_open_interest(inst_id: str) -> float | None:
    """Acik pozisyon (open interest, baz varlik cinsinden)."""
    try:
        data = okx_get("/api/v5/public/open-interest", {"instId": inst_id})["data"][0]
        return float(data.get("oiCcy") or data.get("oi"))
    except Exception:  # noqa: BLE001
        return None


def fetch_extra(inst_id: str, prev_oi: float | None) -> dict:
    """Bir coin icin 6 ek modul verisini tek yerden cek (trend_15m/1h,
    orderbook, funding, open interest + degisimi). Her alt cagri kendi
    icinde guvenlidir; basarisiz olan alan None kalir."""
    oi_now = fetch_open_interest(inst_id)
    oi_change = None
    if oi_now is not None and prev_oi:
        try:
            oi_change = round((oi_now - prev_oi) / prev_oi * 100, 4)
        except (TypeError, ZeroDivisionError):
            oi_change = None
    return {
        "trend_15m": fetch_trend(inst_id, "15m"),
        "trend_1h": fetch_trend(inst_id, "1H"),  # OKX saatlik bar "1H" (buyuk H)
        "ob_imbalance": fetch_orderbook_imbalance(inst_id),
        "funding_rate": fetch_funding_rate(inst_id),
        "oi": oi_now,
        "oi_change_pct": oi_change,
    }


# --- Indikatorler -------------------------------------------------------
def ema(values: list[float], period: int) -> list[float]:
    if not values:
        return []
    k = 2 / (period + 1)
    out = [values[0]]
    for v in values[1:]:
        out.append(v * k + out[-1] * (1 - k))
    return out


def analyse(candles: list[dict]) -> dict | None:
    """Bir coin icin sinyal analizi. Yeterli mum yoksa None.
    NOT: Son mum henuz kapanmadiysa (confirm == "0") sinyal hesabinda
    kullanilmaz; cunku hacmi eksik olur ve hacim onayi sistematik
    olarak gecemez. Fiyat/EMA/momentum kapanmis mumlarla hesaplanir.
    Pozisyon yonetiminde ise canli fiyat ayri tutulur."""
    if candles and not candles[-1].get("confirm", True):
        candles = candles[:-1]
    if len(candles) < 30:
        return None
    closes = [c["close"] for c in candles]
    vols = [c["vol"] for c in candles]
    e9 = ema(closes, 9)
    e21 = ema(closes, 21)
    ema9, ema21 = e9[-1], e21[-1]
    last = closes[-1]
    prev = closes[-1 - MOMENTUM_LOOKBACK]
    momentum_pct = (last - prev) / prev * 100 if prev else 0.0
    avg_vol = sum(vols[-21:-1]) / max(len(vols[-21:-1]), 1)
    vol_ratio = (vols[-1] / avg_vol) if avg_vol > 0 else 0.0
    sep_pct = abs(ema9 - ema21) / ema21 * 100 if ema21 else 0.0

    # Gercek EMA kesismesi: son 2 kapanmis mumda yon degismis olmali.
    # (Tek mum penceresi dardi: bot o coini o 15 dk'da taramazsa sinyal
    # kaciyordu; 2 mum pencere ayni fikri koruyup kacagi azaltir.)
    prev_ema9, prev_ema21 = e9[-2], e21[-2]
    prev2_ema9, prev2_ema21 = e9[-3], e21[-3]
    crossed_up = ((prev_ema9 <= prev_ema21 and ema9 > ema21)
                  or (prev2_ema9 <= prev2_ema21 and prev_ema9 > prev_ema21))
    crossed_down = ((prev_ema9 >= prev_ema21 and ema9 < ema21)
                    or (prev2_ema9 >= prev2_ema21 and prev_ema9 < prev_ema21))

    signal = "BEKLE"
    reason = ""
    if crossed_up and momentum_pct >= MOMENTUM_MIN_PCT and vol_ratio >= VOLUME_RATIO_MIN and sep_pct >= EMA_SEP_MIN_PCT:
        signal = "LONG"
        reason = f"EMA9/EMA21 yukari kesisim, momentum +%{momentum_pct:.2f}, hacim x{vol_ratio:.2f}"
    elif crossed_down and momentum_pct <= -MOMENTUM_MIN_PCT and vol_ratio >= VOLUME_RATIO_MIN and sep_pct >= EMA_SEP_MIN_PCT:
        signal = "SHORT"
        reason = f"EMA9/EMA21 asagi kesisim, momentum %{momentum_pct:.2f}, hacim x{vol_ratio:.2f}"
    else:
        parts = []
        if ema9 > ema21:
            parts.append("EMA yukari ama momentum/hacim onayi yok")
        elif ema9 < ema21:
            parts.append("EMA asagi ama momentum/hacim onayi yok")
        else:
            parts.append("EMA yatay")
        if abs(momentum_pct) < MOMENTUM_MIN_PCT:
            parts.append(f"momentum zayif (%{momentum_pct:.2f})")
        if vol_ratio < VOLUME_RATIO_MIN:
            parts.append(f"hacim dusuk (x{vol_ratio:.2f})")
        reason = "; ".join(parts)

    direction = "YUKARI" if ema9 > ema21 else ("ASAGI" if ema9 < ema21 else "YATAY")
    return {
        "price": last,
        "ema9": ema9,
        "ema21": ema21,
        "momentum_pct": round(momentum_pct, 4),
        "volume_ratio": round(vol_ratio, 4),
        "direction": direction,
        "signal": signal,
        "reason": reason,
        "candle_ts": candles[-1]["ts"],
    }


def filter_reason(state: dict, sig: dict) -> str | None:
    """Yeni pozisyon acmadan once sinyal filtreleri.
    Engellenecekse gercek gerekceyi dondurur, degilse None.
    state['signals'] degistirmez (sadece okur) — bu sayede acik
    pozisyonlarin 'SINYAL DONUSU' kapanisi ve panelin modul oylari
    etkilenmez; engellenen sinyal ayri alanlarla isaretlenir.
    Yeni API cagrisi yapmaz: BTC yonu signals['BTC']'den, 15m/1h
    trend o sembolun zaten cekilmis alanlarindan okunur."""
    direction = sig.get("signal")
    if direction not in ("LONG", "SHORT"):
        return None
    # 1) BTC trend filtresi: BTC 5dk EMA yonune ters islem acma.
    #    BTC YATAY veya BTC verisi yoksa filtre uygulanmaz.
    if BTC_FILTER:
        btc_dir = state.get("btc_filter_data", {}).get("trend_5m")
        if btc_dir == "YUKARI" and direction == "SHORT":
            return "BTC filtresi: BTC yukarida (EMA9>EMA21), SHORT engellendi"
        if btc_dir == "ASAGI" and direction == "LONG":
            return "BTC filtresi: BTC asagida (EMA9<EMA21), LONG engellendi"
    # 2) Coklu zaman dilimi onayi: 15m/1h trend ters yondeyse engelle.
    #    trend alani None/eksikse (veri cekilememisse) o dilim yok sayilir.
    if MTF_FILTER:
        bad = []
        if direction == "LONG":
            if sig.get("trend_15m") == "ASAGI":
                bad.append("15m ASAGI")
            if sig.get("trend_1h") == "ASAGI":
                bad.append("1h ASAGI")
        else:  # SHORT
            if sig.get("trend_15m") == "YUKARI":
                bad.append("15m YUKARI")
            if sig.get("trend_1h") == "YUKARI":
                bad.append("1h YUKARI")
        if bad:
            return "MTF filtresi: " + ", ".join(bad) + f" — {direction} engellendi"
    # 3) Order book filtresi: emir defteri sinyalin tersi yonde agirlikliysa
    #    engelle. ob_imbalance None ise (veri cekilememisse) yok say.
    if OB_FILTER:
        ob = sig.get("ob_imbalance")
        if ob is not None:
            if direction == "LONG" and ob < -OB_IMBALANCE_MIN:
                return f"OB filtresi: order book satici agirlikli ({ob:+.2f}), LONG engellendi"
            if direction == "SHORT" and ob > OB_IMBALANCE_MIN:
                return f"OB filtresi: order book alici agirlikli ({ob:+.2f}), SHORT engellendi"
    # 4) Funding filtresi: funding cok pozitifse long'lar, cok negatifse
    #    short'lar kalabalik demektir; kalabalik tarafi engelle.
    #    funding_rate None ise (veri yok) yok say.
    if FUNDING_FILTER:
        fr = sig.get("funding_rate")
        if fr is not None:
            if direction == "LONG" and fr > FUNDING_RATE_MAX:
                return f"Funding filtresi: funding cok yuksek (+{fr:.4%}), LONG engellendi"
            if direction == "SHORT" and fr < -FUNDING_RATE_MAX:
                return f"Funding filtresi: funding cok negatif ({fr:.4%}), SHORT engellendi"
    # 5) Open interest onayi: OI sinyal yonuyle birlikte artmali; belirgin
    #    dusus celiskidir (pozisyonlar kapaniyor demektir).
    #    oi_change_pct None ise (ilk tarama, onceki veri yok) yok say.
    if OI_FILTER:
        oi_ch = sig.get("oi_change_pct")
        if oi_ch is not None and oi_ch < -OI_DROP_MIN_PCT:
            return f"OI filtresi: open interest %{abs(oi_ch):.2f} dusuyor, {direction} engellendi"
    return None


# --- State ---------------------------------------------------------------
def default_state() -> dict:
    today = datetime.now(timezone.utc).date().isoformat()
    return {
        "version": "v2",
        "mode": "paper",
        "exchange": "OKX",
        "market_type": "USDT perpetual (SWAP)",
        "timeframe": BAR,
        "strategy": "EMA 9/21 gercek kesisim + momentum + hacim onayi, cift yonlu (LONG/SHORT); yeni islemde BTC 5m trend filtresi + 15m/1h onayi + order book + funding + OI filtresi",
        "updated_at": now_iso(),
        "balance": START_BALANCE,
        "equity": START_BALANCE,
        "total_pnl": 0.0,
        "total_pnl_pct": 0.0,
        "win_rate": 0.0,
        "total_trades": 0,
        "winning_trades": 0,
        "losing_trades": 0,
        "long_trades": 0,
        "short_trades": 0,
        "both_directions_pct": 0.0,
        "trades_per_hour": 0,
        "avg_hold_seconds": 0,
        "daily_date": today,
        "daily_start_equity": START_BALANCE,
        "daily_pnl": 0.0,
        "daily_loss_limit_hit": False,
        "open_positions": [],
        "recent_trades": [],
        # Omurluk sayac: recent_trades 50 ile sinirli oldugu icin
        # toplam islem / kazanma orani pencereden dusen islemleri
        # kaybediyordu. lifetime hic sifirlanmaz ve liste kesilmesinden
        # etkilenmez; realized_pnl tum kapanan islemlerin toplami.
        "lifetime": {
            "total_trades": 0,
            "winning_trades": 0,
            "losing_trades": 0,
            "long_trades": 0,
            "short_trades": 0,
            "realized_pnl": 0.0,
        },
        "signals": {},
        # Kapanis yoneticisi (close_position modulu): her tur calisir,
        # kontrol edilen pozisyon sayisi + kapanis nedenleri gercek veridir.
        "close_manager": {"checked": 0, "closed": 0, "reasons": {}, "updated_at": None},
        "market": [],
        "universe": {
            "total": 0,
            "live_usdt_swap": 0,
            "tradable": 0,
            "watchlist": 0,
            "tradable_min_vol_usdt_24h": TRADABLE_MIN_VOL_USDT_24H,
            "new_listing_days": NEW_LISTING_DAYS,
            "batch_size": BATCH_SIZE,
            "batch_index": 0,
            "total_batches": 0,
            "scanned_coins": 0,
            "scanned_this_cycle": [],
            "last_refresh": None,
            "last_full_sweep_at": None,
            "full_sweep_minutes_est": 0.0,
        },
        "risk": {
            "start_balance": START_BALANCE,
            "risk_per_trade_pct": RISK_PER_TRADE * 100,
            "max_leverage": MAX_LEVERAGE,
            "leverage": LEVERAGE,
            "stop_loss_pct": SL_PCT * 100,
            "take_profit_pct": TP_PCT * 100,
            "daily_max_loss_pct": DAILY_MAX_LOSS_PCT * 100,
            "max_open_positions": MAX_OPEN_POSITIONS,
            "max_hold_minutes": MAX_HOLD_MINUTES,
            "fee_roundtrip_pct": FEE_RATE_ROUNDTRIP * 100,
        },
        "feed": [],
    }


def load_state(path: Path) -> dict:
    if path.exists():
        try:
            with open(path, encoding="utf-8") as f:
                st = json.load(f)
            had_lifetime = isinstance(st.get("lifetime"), dict)
            # eski state ile uyumluluk: eksik alanlari tamamla
            base = default_state()
            for k, v in base.items():
                st.setdefault(k, v)
            st.setdefault("universe", base["universe"])
            if not isinstance(st.get("universe"), dict):
                st["universe"] = {}
            for k, v in base["universe"].items():
                st["universe"].setdefault(k, v)
            if not isinstance(st.get("lifetime"), dict):
                st["lifetime"] = {}
            for k, v in base["lifetime"].items():
                st["lifetime"].setdefault(k, v)
            for key, default in (("open_positions", []), ("recent_trades", []),
                                 ("signals", {}), ("market", []), ("feed", [])):
                if not isinstance(st.get(key), type(default)):
                    st[key] = default.copy()
            if not isinstance(st.get("risk"), dict):
                st["risk"] = {}
            if not had_lifetime:
                # Ilk yukseltme: mevcut state'ten tohumla. O anki
                # total/winning/losing degerleri 50'lik pencereden
                # gelir; pencereden dusmus eski islemlerin
                # kazanma/kaybetme sayisi bilinmiyor, uydurulmuyor.
                # realized_pnl bakiyeden turetilir (tum gecmisi kapsar).
                st["lifetime"] = {
                    "total_trades": int(st.get("total_trades") or 0),
                    "winning_trades": int(st.get("winning_trades") or 0),
                    "losing_trades": int(st.get("losing_trades") or 0),
                    "long_trades": int(st.get("long_trades") or 0),
                    "short_trades": int(st.get("short_trades") or 0),
                    "realized_pnl": round(float(st.get("balance") or START_BALANCE) - START_BALANCE, 2),
                }
                log(f"lifetime sayaci tohumlandi: {st['lifetime']} "
                    "(50'lik pencereden; dusmus islemler bilinmiyor)")
            # risk / strateji ayarlari koddan gelir; eski state.json'daki
            # bayat degerler korunmaz, her acilista guncel sabitlerle ezilir.
            st["risk"] = base["risk"]
            st["strategy"] = base["strategy"]
            st["timeframe"] = base["timeframe"]
            return st
        except Exception as e:  # noqa: BLE001
            log(f"state.json okunamadi ({e}), sifirdan baslaniyor.")
    return default_state()


def save_state(path: Path, state: dict) -> None:
    state["updated_at"] = now_iso()
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def recalc_stats(state: dict) -> None:
    """Kapanan islemlerden istatistikleri yeniden hesapla.
    Toplam islem / kazanma orani OMURLUK sayactan gelir; recent_trades
    50 ile sinirli oldugu icin pencereden hesaplansaydi eski islemler
    kaybolurdu. trades_per_hour ve avg_hold_seconds pencere bazlidir,
    recent_trades'ten hesaplanmaya devam eder."""
    trades = state.get("recent_trades", [])
    lt = state.get("lifetime")
    if isinstance(lt, dict) and lt.get("total_trades"):
        total = int(lt.get("total_trades") or 0)
        wins = int(lt.get("winning_trades") or 0)
        losses = int(lt.get("losing_trades") or 0)
        longs = int(lt.get("long_trades") or 0)
        shorts = int(lt.get("short_trades") or 0)
    else:
        # lifetime yoksa (eski test state'leri) eski davranis: pencereden
        total = len(trades)
        wins = sum(1 for t in trades if t.get("pnl", 0) > 0)
        losses = sum(1 for t in trades if t.get("pnl", 0) <= 0 and t.get("pnl") is not None)
        longs = sum(1 for t in trades if t.get("direction") == "LONG")
        shorts = sum(1 for t in trades if t.get("direction") == "SHORT")
    state["total_trades"] = total
    state["winning_trades"] = wins
    state["losing_trades"] = losses
    state["long_trades"] = longs
    state["short_trades"] = shorts
    state["win_rate"] = round(wins / total * 100, 2) if total else 0.0
    if total:
        state["both_directions_pct"] = round(
            (1 - abs(longs - shorts) / total) * 100, 2)
    else:
        state["both_directions_pct"] = 0.0
    # son 1 saatteki islem
    now_ms = int(time.time() * 1000)
    state["trades_per_hour"] = sum(
        1 for t in trades
        if t.get("closed_at_ms") and now_ms - t["closed_at_ms"] <= 3_600_000)
    holds = [t.get("hold_seconds", 0) for t in trades if t.get("hold_seconds")]
    state["avg_hold_seconds"] = round(sum(holds) / len(holds)) if holds else 0
    # toplam PnL = bakiye - baslangic + acik pozisyon gerceklesmemis PnL
    unreal = sum(p.get("unrealized_pnl", 0.0) for p in state.get("open_positions", []))
    state["equity"] = round(state["balance"] + unreal, 2)
    state["total_pnl"] = round(state["equity"] - START_BALANCE, 2)
    state["total_pnl_pct"] = round(state["total_pnl"] / START_BALANCE * 100, 2) if START_BALANCE else 0.0


def check_daily_reset(state: dict) -> None:
    today = datetime.now(timezone.utc).date().isoformat()
    if state.get("daily_date") != today:
        state["daily_date"] = today
        state["daily_start_equity"] = state.get("equity", START_BALANCE)
        state["daily_pnl"] = 0.0
        state["daily_loss_limit_hit"] = False
        log(f"Yeni gun ({today}); gunluk baslangic equity: {state['daily_start_equity']}")


# --- Pozisyon yonetimi ----------------------------------------------------
def open_position(state: dict, symbol: str, inst_id: str, signal: dict) -> dict | None:
    equity = state.get("equity", START_BALANCE)
    entry = signal["price"]
    risk_amount = equity * RISK_PER_TRADE
    # SL zarari + tahmini gidis-donus komisyonu risk butcesini asmamali.
    effective_risk_pct = SL_PCT + FEE_RATE_ROUNDTRIP
    notional = risk_amount / effective_risk_pct
    margin = notional / LEVERAGE
    # toplam marjin kullanimi equity'yi gecmesin.
    # Bu ayarlarla (risk %1, SL %1, 10x) bir pozisyon $1.000 marjin ister;
    # pratikte en fazla 10 pozisyon acilir, fazlasi marjin yetmedigi icin acilmaz.
    used_margin = sum(p.get("margin", 0) for p in state["open_positions"])
    if used_margin + margin > equity * 1.00:
        log(f"  {symbol}: marjin limiti dolu, islem acilmadi.")
        return None
    direction = signal["signal"]  # LONG / SHORT
    if direction == "LONG":
        sl = entry * (1 - SL_PCT)
        tp = entry * (1 + TP_PCT)
    else:
        sl = entry * (1 + SL_PCT)
        tp = entry * (1 - TP_PCT)
    qty = notional / entry
    pos = {
        "symbol": symbol,
        "instId": inst_id,
        "direction": direction,
        "entry": round(entry, 8),
        "qty": round(qty, 6),
        "notional": round(notional, 2),
        "margin": round(margin, 2),
        "leverage": LEVERAGE,
        "stop_loss": round(sl, 8),
        "take_profit": round(tp, 8),
        "opened_at": now_iso(),
        "opened_at_ms": int(time.time() * 1000),
        "current_price": round(entry, 8),
        "unrealized_pnl": 0.0,
        "unrealized_pnl_pct": 0.0,
    }
    state["open_positions"].append(pos)
    log(f"  ACILDI {symbol} {direction} giris={entry} qty={qty:.4f} "
        f"notional=${notional:,.0f} marjin=${margin:,.0f} SL={sl:.4g} TP={tp:.4g}")
    return pos


def close_position(state: dict, pos: dict, exit_price: float, reason: str) -> dict:
    entry = pos["entry"]
    direction_mult = 1 if pos["direction"] == "LONG" else -1
    gross = (exit_price - entry) / entry * direction_mult * pos["notional"]
    fee = pos["notional"] * FEE_RATE_ROUNDTRIP
    pnl = gross - fee
    state["balance"] = round(state["balance"] + pnl, 2)
    hold_s = int((time.time() * 1000 - pos["opened_at_ms"]) / 1000)
    trade = {
        "symbol": pos["symbol"],
        "direction": pos["direction"],
        "entry": entry,
        "exit": round(exit_price, 8),
        "qty": pos["qty"],
        "notional": pos["notional"],
        "leverage": pos["leverage"],
        "pnl": round(pnl, 2),
        "pnl_pct": round(pnl / pos["margin"] * 100, 2) if pos["margin"] else 0.0,
        "reason": reason,
        "opened_at": pos["opened_at"],
        "closed_at": now_iso(),
        "closed_at_ms": int(time.time() * 1000),
        "hold_seconds": hold_s,
    }
    state["recent_trades"].insert(0, trade)
    state["recent_trades"] = state["recent_trades"][:50]
    # omurluk sayac: liste kesilmesinden etkilenmez, hic sifirlanmaz
    lt = state.setdefault("lifetime", {
        "total_trades": 0, "winning_trades": 0, "losing_trades": 0,
        "long_trades": 0, "short_trades": 0, "realized_pnl": 0.0,
    })
    lt["total_trades"] = int(lt.get("total_trades") or 0) + 1
    if pnl > 0:
        lt["winning_trades"] = int(lt.get("winning_trades") or 0) + 1
    else:
        lt["losing_trades"] = int(lt.get("losing_trades") or 0) + 1
    if pos["direction"] == "LONG":
        lt["long_trades"] = int(lt.get("long_trades") or 0) + 1
    else:
        lt["short_trades"] = int(lt.get("short_trades") or 0) + 1
    lt["realized_pnl"] = round(float(lt.get("realized_pnl") or 0.0) + pnl, 2)
    state["open_positions"] = [p for p in state["open_positions"] if p is not pos]
    # gunluk PnL (gerceklesen)
    if state.get("daily_date") == datetime.now(timezone.utc).date().isoformat():
        state["daily_pnl"] = round(state.get("daily_pnl", 0.0) + pnl, 2)
    log(f"  KAPANDI {pos['symbol']} {pos['direction']} cikis={exit_price} "
        f"PnL=${pnl:,.2f} ({reason}, {hold_s}s)")
    return trade


def manage_open_positions(state: dict, price_by_inst: dict[str, dict]) -> None:
    """Acik pozisyonlari SL/TP, sinyal donusu ve max sure ile kontrol et.
    Kontrol edilen pozisyon sayisi + kapanis nedenleri state['close_manager']
    alanina yazilir; paneldeki close_position modulu bu gercek veriden
    beslenir (sahte oy yok)."""
    checked = 0
    closed = 0
    reasons: dict[str, int] = {}
    for pos in list(state["open_positions"]):
        info = price_by_inst.get(pos["instId"])
        if not info:
            continue
        checked += 1

        def _close(p, exit_price, reason):
            nonlocal closed
            close_position(state, p, exit_price, reason)
            closed += 1
            reasons[reason] = reasons.get(reason, 0) + 1

        last = info["last"]
        high = info["high"]
        low = info["low"]
        pos["current_price"] = round(last, 8)
        mult = 1 if pos["direction"] == "LONG" else -1
        pos["unrealized_pnl"] = round((last - pos["entry"]) / pos["entry"] * mult * pos["notional"], 2)
        pos["unrealized_pnl_pct"] = round(pos["unrealized_pnl"] / pos["margin"] * 100, 2) if pos["margin"] else 0.0

        # SL / TP — mumun high/low'u ile kontrol (kapanisi beklemeden)
        if pos["direction"] == "LONG":
            if low <= pos["stop_loss"]:
                _close(pos, pos["stop_loss"], "STOP-LOSS")
                continue
            if high >= pos["take_profit"]:
                _close(pos, pos["take_profit"], "TAKE-PROFIT")
                continue
        else:  # SHORT
            if high >= pos["stop_loss"]:
                _close(pos, pos["stop_loss"], "STOP-LOSS")
                continue
            if low <= pos["take_profit"]:
                _close(pos, pos["take_profit"], "TAKE-PROFIT")
                continue
        # Sinyal donusu: ters yon sinyali geldiyse kapat
        sig = state.get("signals", {}).get(pos["symbol"], {})
        sig_dir = sig.get("signal")
        sig_ts = sig.get("candle_ts")
        opened_ms = int(pos.get("opened_at_ms", 0))
        # Yalnizca pozisyon acildiktan sonra kapanmis yeni mumdaki ters sinyal kapatir.
        if (sig_dir in ("LONG", "SHORT") and sig_dir != pos["direction"]
                and isinstance(sig_ts, (int, float))
                and sig_ts > opened_ms):
            _close(pos, last, "YENI MUMDA SINYAL DONUSU")
            continue
        # Max tutma suresi
        age_min = (time.time() * 1000 - pos["opened_at_ms"]) / 60_000
        if age_min >= MAX_HOLD_MINUTES:
            _close(pos, last, "MAX SURE (120 dk)")

    # Kapanis yoneticisi bu tur calisti: gercek sayilari kaydet.
    state["close_manager"] = {"checked": checked, "closed": closed,
                              "reasons": reasons, "updated_at": now_iso()}


# --- Ana dongu --------------------------------------------------------------
def refresh_universe(state: dict) -> list[dict]:
    coins = fetch_universe()
    live = [c for c in coins if c["state"] == "live"]
    tradable = [c for c in coins if c["liquid"]]
    watchlist = [c for c in coins if not c["liquid"]]
    u = state["universe"]
    u["total"] = len(coins)
    u["live_usdt_swap"] = len(live)
    u["tradable"] = len(tradable)
    u["watchlist"] = len(watchlist)
    u["last_refresh"] = now_iso()
    n_batches = math.ceil(len(tradable) / max(BATCH_SIZE, 1)) if tradable else 0
    u["total_batches"] = n_batches
    if n_batches:
        u["full_sweep_minutes_est"] = round(n_batches * LOOP_INTERVAL / 60, 1)
    log(f"Evren yenilendi: {len(coins)} USDT-SWAP ({len(live)} live), "
        f"likit/isleme uygun: {len(tradable)}, izleme: {len(watchlist)}, "
        f"grup sayisi: {n_batches}, tam tarama ~{u['full_sweep_minutes_est']} dk")
    return coins


def build_market(state: dict, coins: list[dict]) -> list[dict]:
    """Panel icin: tum evren + taranmis coinlerin sinyali."""
    sigs = state.get("signals", {})
    out = []
    for c in coins:
        s = sigs.get(c["symbol"], {})
        out.append({
            "symbol": c["symbol"],
            "instId": c["instId"],
            "price": s.get("price", c["price"]),
            "vol_usdt_24h": c["vol_usdt_24h"],
            "liquid": c["liquid"],
            "newly_listed": c["newly_listed"],
            "ema9": s.get("ema9"),
            "ema21": s.get("ema21"),
            "momentum_pct": s.get("momentum_pct"),
            "volume_ratio": s.get("volume_ratio"),
            "direction": s.get("direction", "-"),
            "signal": s.get("signal", "IZLEME" if not c["liquid"] else "HENÜZ_TARANMADI"),
            "scanned_at": s.get("scanned_at"),
        })
    return out


def run_cycle(state: dict, coins: list[dict], scan_batches: int = 1) -> list[dict]:
    """Bir dongu: acik pozisyonlari kontrol et + siradaki grup(lar)i tara."""
    check_daily_reset(state)
    tradable = [c for c in coins if c["liquid"]]

    # 1) Acik pozisyonlarin fiyatini her kosulda cek; tradable bos olsa da yonet.
    price_by_inst: dict[str, dict] = {}
    open_ids = list(dict.fromkeys(p["instId"] for p in state["open_positions"]))
    for inst_id in open_ids:
        try:
            ticker = fetch_ticker(inst_id)
            candles = fetch_candles(inst_id, limit=20, bar="1m")
            # Yalnizca pozisyon acildiktan sonra baslayan 1m mumlari SL/TP'ye kat.
            # Mumun bir kismi pozisyon oncesine aitse eski high/low ile yanlis kapanma olmasin.
            opened_ms = min(int(p.get("opened_at_ms", 0))
                            for p in state["open_positions"] if p["instId"] == inst_id)
            post_entry = [c for c in candles if c["ts"] >= opened_ms]
            high = max((c["high"] for c in post_entry), default=ticker["last"])
            low = min((c["low"] for c in post_entry), default=ticker["last"])
            price_by_inst[inst_id] = {"last": ticker["last"], "high": high, "low": low}
            time.sleep(0.10)
        except Exception as e:  # noqa: BLE001
            log(f"  Pozisyon fiyati alinamadi {inst_id}: {e}")

    # BTC 5m trendini ayri ve guncel cek; eski signals kaydina guvenme.
    btc_trend = None
    if BTC_FILTER:
        try:
            btc_trend = fetch_trend("BTC-USDT-SWAP", "5m")
        except Exception as e:  # noqa: BLE001
            log(f"BTC 5m trendi alinamadi: {e}")
    state["btc_filter_data"] = {"trend_5m": btc_trend, "updated_at": now_iso()}

    # 2) Siradaki grup(lar)i tara
    u = state["universe"]
    total_batches = u.get("total_batches") or math.ceil(len(tradable) / BATCH_SIZE)
    scanned: list[str] = []
    scanned_inst: dict[str, str] = {}
    prev_ois: dict[str, float | None] = {}
    new_signals = 0
    for _ in range(max(scan_batches, 1) if total_batches else 0):
        batch_idx = u.get("batch_index", 0) % total_batches
        batch = tradable[batch_idx * BATCH_SIZE:(batch_idx + 1) * BATCH_SIZE]
        log(f"Tarama grubu {batch_idx + 1}/{total_batches} ({len(batch)} coin): "
            + ", ".join(c["symbol"] for c in batch[:8])
            + ("..." if len(batch) > 8 else ""))
        for coin in batch:
            try:
                candles = fetch_candles(coin["instId"])
                info = analyse(candles)
                if info is None:
                    continue
                last = candles[-1]
                price_by_inst[coin["instId"]] = {
                    "last": last["close"], "high": last["high"], "low": last["low"]}
                # OI degisimi icin onceki turun OI degerini sakla (sinyal
                # ezilmeden once); ek veriler dongu sonunda paralel cekilir.
                prev_ois[coin["symbol"]] = state["signals"].get(coin["symbol"], {}).get("oi")
                state["signals"][coin["symbol"]] = {
                    **info,
                    "instId": coin["instId"],
                    "vol_usdt_24h": coin["vol_usdt_24h"],
                    "scanned_at": now_iso(),
                }
                scanned.append(coin["symbol"])
                scanned_inst[coin["symbol"]] = coin["instId"]
                new_signals += 1
                time.sleep(0.15)
            except Exception as e:  # noqa: BLE001
                log(f"  {coin['symbol']} taranamadi: {e}")
        u["batch_index"] = (batch_idx + 1) % total_batches
        if u["batch_index"] == 0:
            u["last_full_sweep_at"] = now_iso()
    # --- Ek modul verileri: sadece bu tur taranan coinler, PARALEL ---
    # Seri cekim turu 4-5 kat uzatiyordu (12 batch ~16 dk > 15 dk tetikleme);
    # 8 paralel isciyle ayni veri ~10 sn'de cekilir. Sinyal / SL / TP /
    # pozisyon mantigina dokunulmaz; hata veren alan None kalir.
    if scanned:
        def _extra(sym: str) -> tuple[str, dict]:
            try:
                return sym, fetch_extra(scanned_inst[sym], prev_ois.get(sym))
            except Exception:  # noqa: BLE001
                return sym, {}

        with ThreadPoolExecutor(max_workers=8) as ex:
            for sym, extra in ex.map(_extra, scanned):
                if extra:
                    state["signals"].setdefault(sym, {}).update(extra)
    u["scanned_this_cycle"] = scanned
    u["scanned_coins"] = len(state.get("signals", {}))

    # 3) Acik pozisyonlari yonet (guncel fiyat + sinyal ile)
    manage_open_positions(state, price_by_inst)

    # 4) Yeni islem ac (sadece bu dongude taranan sinyal veren coinlerden)
    #    Gunluk zarar limiti KALDIRILDI (Sanal 2026-12-08): bot zararda da
    #    olsa durmadan calisir, yeni islem acmaya devam eder.
    state["daily_loss_limit_hit"] = False
    btc_blocked = 0
    mtf_blocked = 0
    ob_blocked = 0
    funding_blocked = 0
    oi_blocked = 0
    if len(state["open_positions"]) < MAX_OPEN_POSITIONS:
        opened = 0
        for sym in scanned:
            if len(state["open_positions"]) >= MAX_OPEN_POSITIONS or opened >= 2:
                break
            sig = state["signals"].get(sym, {})
            if sig.get("signal") not in ("LONG", "SHORT"):
                continue
            if any(p["symbol"] == sym for p in state["open_positions"]):
                continue
            # Sinyal filtreleri — sadece yeni islem acarken. Sinyalin
            # kendisi degistirilmez (acik pozisyonlarin 'SINYAL DONUSU'
            # kapanisi ayni kalir); engellenen sinyal filtered /
            # filter_reason alanlariyla isaretlenir.
            why = filter_reason(state, sig)
            if why:
                sig["filtered"] = True
                sig["filter_reason"] = why
                if why.startswith("BTC"):
                    btc_blocked += 1
                elif why.startswith("MTF"):
                    mtf_blocked += 1
                elif why.startswith("OB"):
                    ob_blocked += 1
                elif why.startswith("Funding"):
                    funding_blocked += 1
                elif why.startswith("OI"):
                    oi_blocked += 1
                log(f"  {sym} {sig['signal']} filtrelendi: {why}")
                continue
            sig["filtered"] = False
            sig.pop("filter_reason", None)
            coin = next((c for c in tradable if c["symbol"] == sym), None)
            if coin:
                try:
                    ticker = fetch_ticker(coin["instId"])
                    # Spread filtresi: bid/ask mevcutsa %0.20 ustu spread ile girme.
                    bid, ask = ticker.get("bid", 0), ticker.get("ask", 0)
                    if bid > 0 and ask > 0:
                        spread_pct = (ask - bid) / ((ask + bid) / 2) * 100
                        if spread_pct > 0.20:
                            sig["filtered"] = True
                            sig["filter_reason"] = f"Spread cok yuksek (%{spread_pct:.3f})"
                            log(f"  {sym} filtrelendi: {sig['filter_reason']}")
                            continue
                    entry_sig = dict(sig)
                    entry_sig["price"] = ticker["last"]
                    if open_position(state, sym, coin["instId"], entry_sig):
                        opened += 1
                except Exception as e:  # noqa: BLE001
                    log(f"  {sym}: guncel giris fiyati alinamadi, islem acilmadi: {e}")
        if opened == 0:
            log("  Bu grupta yeni islem sinyali yok (veya zaten acik).")
    else:
        log(f"  Max acik pozisyon ({MAX_OPEN_POSITIONS}) dolu.")
    # Filtre sayaci (gercek sayilar; state.json'da seffaf tutulur)
    state["filters"] = {
        "btc_filter": BTC_FILTER,
        "mtf_filter": MTF_FILTER,
        "ob_filter": OB_FILTER,
        "funding_filter": FUNDING_FILTER,
        "oi_filter": OI_FILTER,
        "btc_blocked": btc_blocked,
        "mtf_blocked": mtf_blocked,
        "ob_blocked": ob_blocked,
        "funding_blocked": funding_blocked,
        "oi_blocked": oi_blocked,
        "updated_at": now_iso(),
    }

    recalc_stats(state)
    # gunluk PnL: equity bazli (gerceklesen + gerceklesmemis), gun basina gore
    # (sadece bilgi icin tutulur, limit yok — yeni islem acmayi durdurmaz)
    daily_start = state.get("daily_start_equity", START_BALANCE)
    state["daily_pnl"] = round(state.get("equity", START_BALANCE) - daily_start, 2)
    # feed satiri
    feed_items = []
    for sym in scanned[:6]:
        s = state["signals"].get(sym, {})
        feed_items.append(f"{sym} {s.get('signal', '-')} @ {s.get('price', 0):.4g} "
                          f"EMA9/21 {s.get('ema9', 0):.4g}/{s.get('ema21', 0):.4g}")
    if state["open_positions"]:
        feed_items.append(f"ACIK: {len(state['open_positions'])} pozisyon, "
                          f"PnL ${sum(p.get('unrealized_pnl', 0) for p in state['open_positions']):,.2f}")
    state["feed"] = feed_items
    state["market"] = build_market(state, coins)
    return coins


def main() -> int:
    global BATCH_SIZE
    ap = argparse.ArgumentParser(description="EVİN — OKX paper bot")
    ap.add_argument("--state", default=None, help="state.json yolu (varsayilan: script yanindaki state.json)")
    ap.add_argument("--once", action="store_true", help="Tek dongu yap, cik")
    ap.add_argument("--scan-batches", type=int, default=1, help="Tek dongude taranacak grup sayisi (varsayilan 1)")
    ap.add_argument("--interval", type=int, default=LOOP_INTERVAL, help="Dongu arasi saniye (varsayilan 30)")
    ap.add_argument("--batch-size", type=int, default=BATCH_SIZE, help="Grup basina coin sayisi (varsayilan 20)")
    args = ap.parse_args()

    if args.batch_size < 1:
        ap.error("--batch-size en az 1 olmalidir")
    if args.interval < 1:
        ap.error("--interval en az 1 saniye olmalidir")
    if args.scan_batches < 1:
        ap.error("--scan-batches en az 1 olmalidir")
    BATCH_SIZE = args.batch_size

    script_dir = Path(__file__).resolve().parent
    state_path = Path(args.state) if args.state else script_dir / "state.json"

    log("EVİN baslatiliyor — PAPER ONLY, gercek para yok, API key yok.")
    state = load_state(state_path)
    log(f"Sanal bakiye: ${state['balance']:,.2f} | Acik pozisyon: {len(state['open_positions'])} "
        f"| Toplam islem: {state.get('total_trades', 0)}")

    try:
        coins = refresh_universe(state)
    except Exception as e:  # noqa: BLE001
        log(f"Evren cekilemedi: {e}")
        return 1
    save_state(state_path, state)

    if args.once:
        try:
            run_cycle(state, coins, scan_batches=args.scan_batches)
        except Exception as e:  # noqa: BLE001
            log(f"Dongu hatasi: {e}")
            save_state(state_path, state)
            return 1
        save_state(state_path, state)
        log(f"Tek dongu bitti. state.json yazildi: {state_path}")
        log(f"  Taranan: {len(state['universe']['scanned_this_cycle'])} coin, "
            f"acik: {len(state['open_positions'])}, bakiye: ${state['balance']:,.2f}, "
            f"equity: ${state['equity']:,.2f}")
        return 0

    # 7/24 dongu
    last_refresh = time.time()
    while True:
        try:
            if time.time() - last_refresh > UNIVERSE_REFRESH_MINUTES * 60:
                coins = refresh_universe(state)
                last_refresh = time.time()
            run_cycle(state, coins, scan_batches=1)
            save_state(state_path, state)
        except KeyboardInterrupt:
            log("Durduruluyor (Ctrl+C). state.json kaydedildi.")
            save_state(state_path, state)
            return 0
        except Exception as e:  # noqa: BLE001
            log(f"Dongu hatasi (devam ediliyor): {e}")
            try:
                save_state(state_path, state)
            except Exception:  # noqa: BLE001
                pass
        time.sleep(args.interval)


if __name__ == "__main__":
    sys.exit(main())
