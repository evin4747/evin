#!/usr/bin/env python3
"""EVİN G20V — OKX paper-trading botu (sanal / paper only)
================================================================
- Gercek para YOK, API key YOK, gercek emir YOK.
- Sadece OKX public API'den market verisi okur, sanal islem acar/kapatir.
- Sonuclari state_g20v.json dosyasina yazar (canli botun state.json'una
  DOKUNMAZ — ileri test, canli sistemden ayri kosar).

Strateji G20V (backtest9.py, 4 pencerede en iyi aday):
- 1H kırılım: kapanış, önceki 50 mumun en yükseğini kırarsa LONG,
  en düşüğünü kırarsa SHORT.
- 4H trend onayı: 4H EMA9/EMA21 yönü sinyal yönüyle aynı olmalı.
- Hacim onayı: kırılım mumu hacmi >= son 20 mumun ortalama hacminin 1,5 katı.
- 4H ADX(14): LONG >= 35, SHORT >= 17,5 olmalı
  (2026-12-18 testleri: LONG ADX35 ve SHORT ADX17,5, ikisi de
  4/4 pencerede bazdan iyi; SHORT komsular 15/20 de bazdan iyi).
- Günlük kapılar (BTC 1D, son tamamlanmış günden — ileriye bakma yok):
  ADX(14) >= 20 VE ATR(14) > önceki 20 günün ATR ortancası x 0,9
  (VOL_GATE_FACTOR; 2026-12-15 kapı yumuşatma testiyle Patron kararı).
  Kapı kapalıysa hiç yeni işlem açılmaz; açık pozisyonlar yönetilmeye
  devam eder. Kapı değeri tanımsız/eksikse kapalı sayılır (güvenli mod).
  Not: OKX bar="1D" mumu 16:00 UTC'de açılır (UTC+8 günü); kapı kararı
  bu kapanışla değişir. Backtestler de aynı 1D mumunu kullandı, yani
  canlı/backtest tutarlılığı var; 1Dutc'ye geçmek ikisini de değiştirir.
- Ek giriş filtreleri (canlıda var, ilk backtestlerde yoktu):
  spread > %0,20 ise girme; anlık ticker fiyatı sinyal kapanışından
  0,5 ATR'den fazla saptıysa girme; giriş, sinyal mumu kapanışından
  en fazla 25 dakika içinde olmalı; aynı 1H mumundan ikinci giriş yok
  (pozisyon stop olsa bile).
- Cikis (Patron karari 2026-12-24): STOP YOK, tam kar hedefi YOK;
  fiyat giristen lehte +5 ATR'ye (giris anindaki 1H ATR) dokunursa
  pozisyonun %50'si o seviyeden kapanir (kismi kar), kalan %50
  60 saat dolunca veya likidasyonda kapanir. Kismi kar bir kez olur.
  Boyutlandirma 1,5 ATR hareketi ~$20 olacak sekilde aynen kalir
  (boyut referansi; kayip $20 ile sinirli degildir).
- Max tutma 60 saat (Patron karari 2026-12-19 stopsuz60 denemesi).
- Boyut referansi: 1,5 ATR hareketi ~$20 (bu STOP/RISK DEGILDIR;
  stop yok, tek islem kaybi likidasyonda marja kadar buyuyebilir),
  kaldirac 1,5x, max 30 acik pozisyon,
  işlem ücreti varsayımı gidiş-dönüş %0,10, başlangıç $10.000.
- Günlük zarar limiti YOK.

Backtest sonuçları (10 coin, 90'ar gün, slippage yok) — DİKKAT: eski
konfigürasyona ait (10 coin evren, kapı faktörü 1,0, ek giriş
filtreleri yok); güncel kuralları (tüm kripto evreni, kapı x0,9,
spread/sapma/tazelik filtreleri) yansıtmaz:
  P1 ayı 2026-09-11→12-10: +$4.391 | P2 boğa 2026-06-02→08-30: -$1.026
  P3 ayı 2026-01-01→03-31: +$5.313 | OOS yavaş ayı 2025-09→11: -$368
  4 pencere toplamı +$8.310. 4 pencerenin 2'sinde negatif — strateji
  sağlam değil, ileri test (paper) kararı Patron'un.
Evren uyarısı: likidite testinde tüm evren -$22.869, top-20 +$3.302
çıkmıştı; buna rağmen Patron kararıyla (2026-12-13) tüm kripto evreni
taranıyor. Bu bilinçli bir karar, unutulmuş filtre değil.

Canli bot.py'den farklar (bilincli, backtest sadakati icin):
- EMA kesişimi + momentum sinyali YOK; sinyal 1H kırılımdır.
- BTC 5m trend, MTF 15m/1h, order book, funding, OI FILTRELERI YOK
  (backtestte yoktular; eklenirse backtest sonucu gecersiz olur).
  2026-12-10: trend_15m/ob/funding/OI verisi panele YAZILIYOR ama
  filtre olarak KULLANILMIYOR — sadece 39 modulun gercek veriyle
  oy vermesi icin (Patron'un istegi). Alim-satim karari degismedi.
- Stop YOK, tam kar hedefi yok; +5 ATR'de %50 kismi kar.
  Max tutma 60 saat.
- Sinyal/trend donusuyle kapanis YOK; cikis kismi kar sonrasi
  likidasyon / 60 saat.
- Evren (Patron tasarimi 2026-12-13): OKX siniflandirmasiyla (instCategory
  == "1") tum kripto USDT-SWAP coinleri, hacim siniri yok. Kripto-disi
  perplar (hisse/ETF/emtia; bloklist yedek) izleme listesinde kalir.
  Acik pozisyonlar evren filtresine takilmaz, yonetilmeye devam eder.
- Stop takibi canlı fiyatla (1m mum + ticker): 1H mumunun high/low'u
  zaten 1m uçlarını kapsadığı için backtestteki 1H kontrolüyle aynı
  uçları yakalar; sadece daha erken tepki verir.
- Tur basina en fazla 10 yeni islem, en fazla 30 acik pozisyon.

Calistirma:
    python3 bot_g20v.py --once --scan-batches 1 --state /tmp/state_g20v_test.json
    python3 bot_g20v.py                            # 7/24 dongu (30 sn aralikla)
Durdurma: Ctrl+C
"""

from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import signal
import statistics
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import requests

BASE_URL = "https://www.okx.com"
TIMEOUT = 10

# --- Sabitler ---------------------------------------------------------
START_BALANCE = 10_000.0
LEVERAGE = 1.5                 # Patron karari 2026-12-31: 3x -> 1,5x (marjin = notional / LEVERAGE)
DAILY_MAX_LOSS_PCT = 0.0       # %0 = günlük limit YOK (Patron 2026-12-08: "günlük limit yok hep çalışsın")
MAX_OPEN_POSITIONS = 30  # Patron karari 2026-12-14: 20'den 30'a cikarildi
MAX_HOLD_MINUTES = 3600        # Patron karari 2026-12-19: stopsuz 60 saat paper denemesi
FEE_RATE_ROUNDTRIP = 0.001     # %0,10

BAR = "1H"                     # sinyal zaman dilimi (backtest9: 1H)
BAR_4H = "4H"                  # trend + ADX zaman dilimi
CANDLE_LIMIT = 100

# --- G20V strateji sabitleri (backtest9.py ile ayni) ---
BREAKOUT_N = 50                # kırılım penceresi (mum) — 2026-12-18 testi: 20 yerine 50, 4/4 pencerede bazdan iyi
ATR_N = 14
ATR_MULT = 1.5                 # stop mesafesi = ATR x 1,5
ADX_MIN_LONG = 35.0            # 4H ADX(14) LONG >= 35 (2026-12-18 testi)
ADX_MIN_SHORT = 17.5           # 4H ADX(14) SHORT >= 17,5 (2026-12-18 komsu testi)
VOL_MULT = 1.5                 # kırılım mumu hacmi >= 1,5x ort. hacim
WARMUP_BARS = 60               # sinyal icin en az mum sayisi (50 mum kirilim + tampon)
GATE_ADX_MIN = 20.0            # BTC 1D ADX(14) >= 20
VOL_GATE_MEDIAN_DAYS = 20      # BTC 1D ATR ortancasi penceresi (gun)
GATES_ENABLED = False          # Patron karari 2026-12-31: kapilar kaldirildi, giris engellenmez
INVERT_SIGNALS = True          # Patron karari 2027-01-01: iki sinyal de ters acilir
VOL_GATE_FACTOR = 0.9          # volatilite kapisi: BTC 1D ATR > ortanca x 0,9 (2026-12-15 testi)
STATE_FILENAME = "state_g20v.json"

# --- Patron tasarimi: butun coinler, stop yok, kismi kar ------------
# Patron'un karari: butun kripto coinler analiz edilsin, kac islem
# olursa olsun. Stop yok, tam kar hedefi yok (2026-12-16/19);
# +5 ATR'de %50 kismi kar (2026-12-24), kalan 60 saat/likidasyon.
# Pozisyon limiti: max 30 acik pozisyon (Patron 2026-12-14), tur basina
# en fazla 10 yeni giris, toplam marjin equity'yi gecemez.
# Boyutlandirma (backtest_patron1 sonrasi A tipi): notional, 1.5
# ATR'lik hareket ~$20 edecek sekilde secilir (ATR_RISK_USD=20).
# DIKKAT (2026-12-24 duzeltme): $20 bir STOP/RISK siniri DEGILDIR,
# sadece boyut referansidir. Stop olmadigi icin tek islem kaybi
# likidasyonda marja kadar buyur (or. ATR %1 ise notional ~$1.250,
# likidasyon kaybi ~$410; ATR %0,5 ise ~$770).
TP_ENABLED = False  # tam kar hedefi yok; yerine kismi kar (asagida)
TP_USD = 50.0       # yalnizca TP yeniden acilirsa kullanilacak referans
PARTIAL_ATR = 5.0   # Patron karari 2026-12-24: +5 ATR lehte dokunusta
PARTIAL_FRAC = 0.5  # pozisyonun %50'si kapanir, kalan 60sa kosar
# Test (2026-12-24): +5 ATR %50 toplam +$21.093 (baz +$21.850'in
# $757 altinda, 2/4 pencere) ama maxDD %56,7->%37,5, boga
# -$5.151->-$2.694. Kanitlanmis ustunluk degil, risk tercihi.
SL_USD = 20.0  # yalnizca boyutlandirma referansi; stop YOK (2026-12-19)
STOP_ENABLED = False  # -$20 stop kaldirildi, stopsuz 60sa denemesi
LIQ_PCT = 0.661  # 1,5x izole marj: ~%66,1 ters harekette likidasyon (Patron karari 2026-12-31)
FUNDING_RATE_8H = 0.0001  # 8 saatte bir %0,01 aleyhe (muhafazakar model)
FUNDING_INTERVAL_MIN = 480
ATR_RISK_USD = 20.0  # boyut referansi: 1.5 ATR hareket ~$20 (STOP/RISK DEGIL)
MAX_ENTRIES_PER_RUN = 10
STATE_VERSION = "v3-patron"

# Giris tazeligi (2026-12-12 duzeltme paketi): kirilim sinyali son
# kapanmis 1H mumuna bagli ve bot saatte ~6 kez calisiyor. Sinyal o
# saat boyunca LONG/SHORT kaliyor; pozisyon kapanirsa ayni mumun
# sinyaliyle yeniden girilebiliyor ve giris kirilimdan 57 dk sonra
# (fiyat coktan kacmisken) olabiliyordu — backtest bunu yapmiyordu.
# Cozum: yeni giris sadece sinyal mumu kapanisindan en fazla
# ENTRY_MAX_AGE_MIN dakika icinde acilir; ayrica sembol basina
# "bu candle_ts ile girdim" kaydi (state["entered_candles"]) tutulur,
# ayni mumla ikinci giris (pozisyon kapansa bile) engellenir.
# Sinir 25 dk: cron :07/:17'de calisiyor + GitHub gecikmesi olabilir;
# 15 dk cok sikiydi (:17 turu hic giremiyor, :07 gecikirse o saat
# tamamen kaciyordu). 25 dk iki turu da kapsar.
ENTRY_MAX_AGE_MIN = 25  # Patron karari 2026-12-14: 24 saat tutmada genis pencere gereksiz, 25 dk
CANDLE_1H_MS = 3_600_000       # 1H mum suresi (ms); candle_ts = mum acilis zamani

# Evren / tarama
TRADABLE_MIN_VOL_USDT_24H = 0.0  # Patron: butun kripto coinler, hacim siniri yok
NEW_LISTING_DAYS = 7
BATCH_SIZE = 600  # tum evren tek grupta taranir (Patron tasarimi: butun coinler)
LOOP_INTERVAL = 30             # saniye
UNIVERSE_REFRESH_MINUTES = 60

# --- Evren (Patron tasarimi 2026-12-13) --------------------------------
# Tum kripto USDT-SWAP coinleri taranir (UNIVERSE_TOP_N = 0, hacim
# siniri yok); kripto-disi urunler OKX siniflandirmasi + bloklist ile
# disarida kalir. (Eski top-20 likidite filtresi Patron karariyla
# kaldirildi.)
# NON_CRYPTO_BLOCKLIST: backtest_liq1_result.json
# p*_universe.non_crypto_blocked birlesimi (147 sembol) — hisse/ETF/
# emtia/forex perpetual'lari. Bloklistteki coinler izleme listesine
# duser, yeni giris alamaz. ACIK POZISYONLAR bu filtreye takilmaz:
# run_cycle() acik pozisyonlari evrenden bagimsiz yonetir
# (likidasyon/kismi kar/60sa); bloklanan coinlerdeki pozisyonlar da
# yonetilmeye devam eder, silinmez, terk edilmez, zorla kapatilmaz.
UNIVERSE_TOP_N = 0  # 0 = sinir yok, butun kripto coinler (Patron tasarimi 2026-12-13)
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
    "GPRO-USDT-SWAP", "HIMS-USDT-SWAP", "HOOD-USDT-SWAP",
    "HPE-USDT-SWAP", "HYUNDAI-USDT-SWAP", "IBM-USDT-SWAP", "INTC-USDT-SWAP",
    "IONQ-USDT-SWAP", "IREN-USDT-SWAP", "ISRG-USDT-SWAP", "IWM-USDT-SWAP",
    "JNJ-USDT-SWAP", "JP225-USDT-SWAP", "KIOXIA-USDT-SWAP", "KLAC-USDT-SWAP",
    "KO-USDT-SWAP", "KR200-USDT-SWAP", "LLY-USDT-SWAP", "LRCX-USDT-SWAP",
    "LUNR-USDT-SWAP", "MARA-USDT-SWAP", "META-USDT-SWAP", "MRK-USDT-SWAP",
    "MRNA-USDT-SWAP", "MRVL-USDT-SWAP", "MSFT-USDT-SWAP", "MSTR-USDT-SWAP",
    "MU-USDT-SWAP", "NBIS-USDT-SWAP", "NET-USDT-SWAP", "NFLX-USDT-SWAP",
    "NG-USDT-SWAP", "NOK-USDT-SWAP", "NOW-USDT-SWAP", "NVDA-USDT-SWAP",
    "NVDL-USDT-SWAP", "OKTA-USDT-SWAP", "ON-USDT-SWAP",
    "OPENAI-USDT-SWAP", "ORCL-USDT-SWAP", "OSCR-USDT-SWAP", "OUST-USDT-SWAP",
    "PLTR-USDT-SWAP", "POPMART-USDT-SWAP", "PYPL-USDT-SWAP", "QCOM-USDT-SWAP",
    "QQQ-USDT-SWAP", "RDDT-USDT-SWAP", "RDW-USDT-SWAP", "RIOT-USDT-SWAP",
    "RIVN-USDT-SWAP", "RKLB-USDT-SWAP", "ROK-USDT-SWAP", "SAMSUNG-USDT-SWAP",
    "SHEIN-USDT-SWAP", "SHOP-USDT-SWAP", "SKHY-USDT-SWAP", "SKHYNIX-USDT-SWAP",
    "SMCI-USDT-SWAP", "SMH-USDT-SWAP", "SNDK-USDT-SWAP", "SNOW-USDT-SWAP",
    "SOFTBANK-USDT-SWAP", "SONY-USDT-SWAP", "SOXL-USDT-SWAP", "SOXS-USDT-SWAP",
    "SPY-USDT-SWAP", "SQQQ-USDT-SWAP", "TER-USDT-SWAP",
    "TMF-USDT-SWAP", "TQQQ-USDT-SWAP", "TSEM-USDT-SWAP", "TSLA-USDT-SWAP",
    "TSLL-USDT-SWAP", "TSM-USDT-SWAP", "TTMI-USDT-SWAP", "TTWO-USDT-SWAP",
    "TWLO-USDT-SWAP", "UNH-USDT-SWAP", "URNM-USDT-SWAP", "US100-USDT-SWAP",
    "US500-USDT-SWAP", "USO-USDT-SWAP", "UVXY-USDT-SWAP", "WDC-USDT-SWAP",
    "WMT-USDT-SWAP", "XAG-USDT-SWAP", "XAU-USDT-SWAP", "XBI-USDT-SWAP",
    "XCU-USDT-SWAP", "XIAOMI-USDT-SWAP", "XLE-USDT-SWAP", "XOM-USDT-SWAP",
    "XPD-USDT-SWAP", "XPT-USDT-SWAP", "ZHIPU-USDT-SWAP", "ZHONGJI-USDT-SWAP",
    "ZM-USDT-SWAP",
})

# STABLECOIN_BLOCKLIST (2026-12-19 denetim): sabit/peg'li coinlerde
# kirlim sinyali anlamsizdir; ATR cok kucuk oldugu icin pozisyon
# boyutu sisirilir (USDC LONG: $17.210 notional, stop mesafesi
# %0,016) ve gurultu stopu neredeyse kacinilmazdir. 2026-12-18'de
# USDC'de gercekten pozisyon acildi. Bu coinler izleme listesine
# duser, yeni giris alamaz; acik pozisyon yonetimi degismez.
STABLECOIN_BLOCKLIST = frozenset({
    "USDC-USDT-SWAP", "DAI-USDT-SWAP", "FDUSD-USDT-SWAP",
    "TUSD-USDT-SWAP", "USDD-USDT-SWAP", "PYUSD-USDT-SWAP",
    "USDE-USDT-SWAP", "USD1-USDT-SWAP", "BUSD-USDT-SWAP",
    "GUSD-USDT-SWAP", "FRAX-USDT-SWAP", "LUSD-USDT-SWAP",
    "SUSD-USDT-SWAP", "EURC-USDT-SWAP", "EURT-USDT-SWAP",
    "XAUT-USDT-SWAP", "PAXG-USDT-SWAP", "USDG-USDT-SWAP",
    "RLUSD-USDT-SWAP", "USDS-USDT-SWAP", "GHO-USDT-SWAP",
    "CRVUSD-USDT-SWAP", "USTC-USDT-SWAP", "SUSDE-USDT-SWAP",
})


# Sinyal filtreleri — sadece YENI pozisyon acarken uygulanir.
# Acik pozisyon yonetimi (SL / max sure) degismez; sinyal/trend
# donusuyle kapanis yoktur (kaldirildi).


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _finite(v) -> bool:
    """Sayi ve sonlu mu (NaN/Infinity/bool degil)?"""
    return (isinstance(v, (int, float)) and not isinstance(v, bool)
            and math.isfinite(v))


def _safe_int(v, default=0) -> int:
    try:
        return int(v) if _finite(v) else default
    except (TypeError, ValueError, OverflowError):
        return default


def _safe_float(v, default=None):
    return float(v) if _finite(v) else default


def _round_sig(v: float, sig: int = 10) -> float:
    """Cok kucuk fiyatlari 8 ondalikta sifira yuvarlamadan sakla."""
    if v == 0 or not math.isfinite(v):
        return v
    return round(v, max(8, sig - 1 - int(math.floor(math.log10(abs(v))))))


def log(msg: str) -> None:
    print(f"[{datetime.now(timezone.utc).strftime('%H:%M:%S')}Z] {msg}", flush=True)


# --- OKX public API ----------------------------------------------------
# Rubik (OI / long-short / taker) endpoint'leri OKX'te hiz sinirli.
# 8 paralel iscide 20 coin x 3 cagri 429 uretiyor, bu yuzden
# oi_change_pct / long_short / taker doluluk orani dusuyordu. Cozum:
# endpoint basina en az RUBIK_MIN_INTERVAL sn aralik (yuva kilit
# altinda rezerve edilir, bekleme kilit disinda yapilir) + 429'da
# bir kez tekrar. Rubik-disi istekler etkilenmez.
RUBIK_MIN_INTERVAL = 0.45
_RUBIK_LOCK = threading.Lock()
_RUBIK_NEXT: dict[str, float] = {}


def _rubik_throttle(path: str) -> None:
    """Bu rubik endpoint'i icin bir sonraki istek yuvasini rezerve et
    ve gerekirse yuvaya kadar bekle. Kilit sadece rezervasyon
    sirasinda tutulur, beklerken tutulmaz (thread-safe)."""
    with _RUBIK_LOCK:
        now = time.time()
        slot = max(now, _RUBIK_NEXT.get(path, 0.0))
        _RUBIK_NEXT[path] = slot + RUBIK_MIN_INTERVAL
    if slot > now:
        time.sleep(slot - now)


# Tum evren taramasinda mum istekleri paralel gider; OKX public limiti
# (IP basina ~20 istek/2sn) asilmamasi icin candles istekleri arasinda
# en az 0.11 sn aralik birakilir (saniyede ~9 istek).
CANDLES_MIN_INTERVAL = 0.11
_CANDLES_LOCK = threading.Lock()
_CANDLES_NEXT = [0.0]


def _candles_throttle() -> None:
    with _CANDLES_LOCK:
        now = time.time()
        slot = max(now, _CANDLES_NEXT[0])
        _CANDLES_NEXT[0] = slot + CANDLES_MIN_INTERVAL
    if slot > now:
        time.sleep(slot - now)


def okx_get(path: str, params: dict | None = None) -> dict:
    """OKX public GET. API key gerekmez.

    Gecici hatalarda (429, 5xx, zaman asimi/baglanti) en fazla 3 deneme,
    artan bekleme (1 sn, 2 sn). Diger 4xx ve OKX is hatalarinda
    (code != "0") yeniden deneme yok, exception firlatilir."""
    url = BASE_URL + path
    is_rubik = path.startswith("/api/v5/rubik/")
    is_candles = path == "/api/v5/market/candles"
    last_exc: Exception | None = None
    for attempt in range(3):
        if is_rubik:
            _rubik_throttle(path)
        elif is_candles:
            _candles_throttle()
        try:
            r = requests.get(url, params=params or {}, timeout=TIMEOUT)
        except (requests.Timeout, requests.ConnectionError) as e:
            last_exc = e
            if attempt < 2:
                time.sleep(1.0 * (attempt + 1))
                continue
            raise
        if r.status_code == 429 or r.status_code >= 500:
            if attempt < 2:
                time.sleep(1.0 * (attempt + 1))
                continue
        r.raise_for_status()
        data = r.json()
        if data.get("code") != "0":
            raise RuntimeError(
                f"OKX hatasi {path}: {data.get('msg')} (code={data.get('code')})")
        return data
    raise last_exc or RuntimeError(f"OKX istegi basarisiz: {path}")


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
    # 2026-12-13 denetim: sabit bloklist yetmiyor. Hacim siniri kalkinca
    # dusuk hacimli hisse/ETF perplari (TEAM, KUAISHOU, TENCENT, PANW,
    # JPM...) evrene girdi, ikisi islem bile acti. OKX instruments
    # cevabinda instCategory var: "1" = Crypto, digerleri hisse/emtia/
    # forex vb. (OKX API changelog 2026-02-12). Artik sadece
    # instCategory == "1" isleme uygun; bloklist yedek olarak kalir.
    # Alan hic gelmezse (API degisikligi) eski bloklist davranisina
    # donulur, evren bosalmaz.
    has_category = any(str(x.get("instCategory") or "") for x in inst)
    tickers = okx_get("/api/v5/market/tickers", {"instType": "SWAP"})["data"]

    now_ms = int(time.time() * 1000)
    coins: list[dict] = []
    _seen_inst: set[str] = set()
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
        if not (math.isfinite(last) and math.isfinite(vol_ccy)) or last <= 0:
            continue
        if inst_id in _seen_inst:
            continue  # ayni sembol iki kez gelirse evren ciflenmesin
        _seen_inst.add(inst_id)
        vol_usdt = last * vol_ccy
        info = inst_by_id.get(inst_id, {})
        state = info.get("state", "")
        list_time = info.get("listTime")
        age_days: float | None = None
        # listTime yoksa/bozuksa guvenli taraf: yeni listelenmis say,
        # 7 gun filtresi sessizce atlanmasin.
        newly_listed = True
        if list_time:
            try:
                age_days = (now_ms - int(list_time)) / 86_400_000
                # Gelecek tarihli listTime bozuk veridir; coin kalici
                # "yeni" sayilip evrenden dusmesin, yasi 0 sayilir ama
                # 7 gun filtresi yine uygulanir.
                newly_listed = age_days < NEW_LISTING_DAYS
            except (TypeError, ValueError):
                age_days = None
                newly_listed = True
        inst_category = str(info.get("instCategory") or "")
        liquid = (
            state == "live"
            and vol_usdt >= TRADABLE_MIN_VOL_USDT_24H
            and not newly_listed
            and (not has_category or inst_category == "1")
        )
        coins.append({
            "symbol": symbol,
            "instId": inst_id,
            "price": last,
            "vol_usdt_24h": round(vol_usdt, 2),
            "state": state,
            "inst_category": inst_category,
            "age_days": round(age_days, 1) if age_days is not None else None,
            "newly_listed": newly_listed,
            "liquid": liquid,
        })
    coins.sort(key=lambda c: c["vol_usdt_24h"], reverse=True)
    # Patron tasarimi (2026-12-13): butun kripto coinler isleme uygun
    # (hacim siniri yok; 7 gunden yeni listeleme haric). Kripto-disi
    # urunler OKX siniflandirmasi + bloklist ile disarida kalir.
    for c in coins:
        if (c["instId"] in NON_CRYPTO_BLOCKLIST
                or c["instId"] in STABLECOIN_BLOCKLIST):
            c["liquid"] = False
    if UNIVERSE_TOP_N > 0:
        # Hacim siralamasinda ilk UNIVERSE_TOP_N likit coin isleme uygun;
        # geri kalani izleme listesine duser. 0 = sinir yok (Patron).
        _kept = 0
        for c in coins:  # coins hacme gore sirali
            if c["liquid"]:
                _kept += 1
                if _kept > UNIVERSE_TOP_N:
                    c["liquid"] = False
    return coins



def fetch_ticker(inst_id: str) -> dict:
    """Guncel ticker fiyatini ve 24s verisini al."""
    data = okx_get("/api/v5/market/ticker", {"instId": inst_id})["data"]
    if not data:
        raise RuntimeError(f"Ticker verisi bos: {inst_id}")
    item = data[0]
    last = float(item.get("last") or 0)
    if not math.isfinite(last) or last <= 0:
        raise RuntimeError(f"Gecersiz ticker fiyati: {inst_id}")
    bid = float(item.get("bidPx") or 0)
    ask = float(item.get("askPx") or 0)
    return {"last": last,
            "bid": bid if math.isfinite(bid) and bid > 0 else 0.0,
            "ask": ask if math.isfinite(ask) and ask > 0 else 0.0}

def fetch_candles(inst_id: str, limit: int = CANDLE_LIMIT, bar: str = BAR) -> list[dict]:
    """Mumlar. OKX en yeniden eskiye doner; biz eskiye gore siralariz.
    bar: 5m / 15m / 1h gibi (15m ve 1h trend modulleri icin de kullanilir)."""
    data = okx_get("/api/v5/market/candles",
                   {"instId": inst_id, "bar": bar, "limit": str(limit)})["data"]
    candles = []
    for row in data:
        try:
            _vals = [float(row[i]) for i in range(1, 6)]
        except (TypeError, ValueError, IndexError):
            continue
        if not all(math.isfinite(v) for v in _vals):
            continue  # NaN/Infinity mum sinyale/pozisyona girmesin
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


# --- Ek modül verileri (trend_15m, orderbook, funding, OI) ---
# Her fonksiyon hata verirse None doner; o sembol icin ilgili modul
# BEKLIYOR kalir (sahte oy yok). Alim-satim mantigina hic dokunmazlar,
# sadece paneldeki moduller icin gercek veri saglarlar.
# trend_1h burada cekilmez: 1H mumlari taramada zaten cekildigi icin
# analyse() icinde ucretsiz hesaplanir.
# Cekim sadece o tur taranan batch'teki coinler icin, paralel (8 isci)
# yapilir — seri cekim tam taramayi 15 dakikanin ustune cikariyordu.
def fetch_trend(inst_id: str, bar: str) -> str | None:
    """15m EMA 9/21 yonu: YUKARI / ASAGI / YATAY (kapanmis mumlarla)."""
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


def fetch_open_interest_with_change(inst_id: str) -> tuple[float | None, float | None]:
    """OI ve degisim yuzdesini OKX'in kendi 5m OI gecmisinden ceker
    (rubik endpoint'i). 15m bu endpoint'te GECERSIZ (hata 51000);
    gecerli periyotlar: 5m, 1H, 1D. Basarisiz olursa public
    open-interest'e duser (oi + degisim None).
    NOT (2026-12-11 arastirma): oi_change_pct canli state'te ~%30
    dolu; endpoint saglam, kayip gecici — kume iki anlik goruntu
    arasinda donuyor (BTC birinde yok, digerinde var). Sebep: GitHub
    Actions paylasimli cikis IP'sinde OKX hiz siniri (429) / gecici
    hata. Bu yuzden rubik cagrisina 1 tekrar (0,5 sn bekleme) eklendi;
    yine olmazsa fallback calisir (oi + None)."""
    symbol = inst_id.replace("-USDT-SWAP", "")
    hist = None
    for attempt in range(2):
        try:
            hist = okx_get(
                "/api/v5/rubik/stat/contracts/open-interest-volume",
                {"ccy": symbol, "period": "5m"},
            )["data"]
            break
        except Exception:  # noqa: BLE001
            hist = None
            if attempt == 0:
                time.sleep(0.5)
    if hist and len(hist) >= 2:
        try:
            oi_now = float(hist[0][1])
            oi_prev = float(hist[1][1])
            if not (math.isfinite(oi_now) and math.isfinite(oi_prev)):
                raise ValueError("OI sonlu degil")
            oi_change = round((oi_now - oi_prev) / oi_prev * 100, 4) if oi_prev > 0 else None
            return oi_now, oi_change
        except (TypeError, ValueError, IndexError):
            pass  # bozuk OI: fallback'e dus, ek modul verisi kaybolmasin

    try:
        data = okx_get("/api/v5/public/open-interest", {"instId": inst_id})["data"][0]
        oi_val = float(data.get("oiCcy") or data.get("oi"))
        return (oi_val if math.isfinite(oi_val) else None), None
    except Exception:  # noqa: BLE001
        return None, None


def fetch_long_short_ratio(inst_id: str) -> float | None:
    """Long/short hesap orani (rubik, 5m): >1 = long hesaplar agirlikta.
    Son kayit alinir."""
    symbol = inst_id.replace("-USDT-SWAP", "")
    try:
        data = okx_get(
            "/api/v5/rubik/stat/contracts/long-short-account-ratio",
            {"ccy": symbol, "period": "5m"},
        )["data"]
        if data:
            return round(float(data[0][1]), 4)
    except Exception:  # noqa: BLE001
        pass
    return None


def fetch_taker_imbalance(inst_id: str) -> float | None:
    """Taker hacim dengesi (rubik, 5m): +1 alici agirlikli, -1 satici
    agirlikli. DOGRUSU: /api/v5/rubik/stat/taker-volume + instType=CONTRACTS
    (/contracts/ yolu 404, instType=SWAP 51000 hatasi veriyor)."""
    symbol = inst_id.replace("-USDT-SWAP", "")
    try:
        data = okx_get(
            "/api/v5/rubik/stat/taker-volume",
            {"ccy": symbol, "period": "5m", "instType": "CONTRACTS"},
        )["data"]
        if data:
            buy, sell = float(data[0][1]), float(data[0][2])
            tot = buy + sell
            if tot > 0:
                return round((buy - sell) / tot, 4)
    except Exception:  # noqa: BLE001
        pass
    return None


def fetch_extra(inst_id: str) -> dict:
    """Bir coin icin ek modul verisini tek yerden cek (trend_15m,
    orderbook, funding, open interest + degisimi, long/short orani,
    taker hacim dengesi). Her alt cagri kendi icinde guvenlidir;
    basarisiz olan alan None kalir."""
    def _safe(fn, fallback=None):
        # Bir ek alan patlarsa digerleri kaybolmaz (2026-12-24).
        try:
            return fn()
        except Exception:  # noqa: BLE001
            return fallback
    oi_now, oi_change = _safe(lambda: fetch_open_interest_with_change(inst_id),
                              (None, None))
    return {
        "trend_15m": _safe(lambda: fetch_trend(inst_id, "15m")),
        "ob_imbalance": _safe(lambda: fetch_orderbook_imbalance(inst_id)),
        "funding_rate": _safe(lambda: fetch_funding_rate(inst_id)),
        "oi": oi_now,
        "oi_change_pct": oi_change,
        "long_short_ratio": _safe(lambda: fetch_long_short_ratio(inst_id)),
        "taker_imbalance": _safe(lambda: fetch_taker_imbalance(inst_id)),
    }


# --- Indikatorler -------------------------------------------------------
def atr_series(highs: list[float], lows: list[float], closes: list[float],
                 n: int = ATR_N) -> list[float]:
    """Wilder ATR (backtest9.py ile ayni)."""
    tr = [highs[0] - lows[0]]
    for i in range(1, len(closes)):
        tr.append(max(highs[i] - lows[i],
                      abs(highs[i] - closes[i - 1]),
                      abs(lows[i] - closes[i - 1])))
    atr = [tr[0]]
    for i in range(1, len(tr)):
        atr.append((atr[-1] * (n - 1) + tr[i]) / n)
    return atr


def adx_series(highs: list[float], lows: list[float], closes: list[float],
               n: int = ATR_N) -> list[float | None]:
    """Wilder ADX(14) (backtest9.py ile ayni). Ilk 2n-2 mumda None."""
    tr = [highs[0] - lows[0]]
    pdm = [0.0]
    mdm = [0.0]
    for i in range(1, len(closes)):
        tr.append(max(highs[i] - lows[i],
                      abs(highs[i] - closes[i - 1]),
                      abs(lows[i] - closes[i - 1])))
        up = highs[i] - highs[i - 1]
        dn = lows[i - 1] - lows[i]
        pdm.append(up if up > dn and up > 0 else 0.0)
        mdm.append(dn if dn > up and dn > 0 else 0.0)

    def wilder(vals):
        o = [None] * len(vals)
        if len(vals) < n:
            return o
        s = sum(vals[:n])
        o[n - 1] = s
        for i in range(n, len(vals)):
            s = s - s / n + vals[i]
            o[i] = s
        return o

    str_ = wilder(tr)
    sp = wilder(pdm)
    sm = wilder(mdm)
    dx = [None] * len(closes)
    for i in range(len(closes)):
        if str_[i] is not None and str_[i] > 0:
            pdi = 100 * sp[i] / str_[i]
            mdi = 100 * sm[i] / str_[i]
            dx[i] = 100 * abs(pdi - mdi) / (pdi + mdi) if (pdi + mdi) > 0 else 0.0
    adx = [None] * len(closes)
    if len(closes) >= 2 * n - 1:
        # Duz (flat) seride dx None kalabilir; None'lar 0 sayilir,
        # yoksa sum() TypeError verir ve coin hic taranamaz.
        first = sum(v or 0.0 for v in dx[n - 1:2 * n - 1]) / n
        adx[2 * n - 2] = first
        for i in range(2 * n - 1, len(closes)):
            adx[i] = (adx[i - 1] * (n - 1) + (dx[i] or 0.0)) / n
    return adx


def fetch_daily_gates() -> dict:
    """BTC 1D kapilari: ADX(14) ve ATR(14) + onceki VOL_GATE_MEDIAN_DAYS
    gunun ATR ortancasi.
    Son tamamlanmis gunluk mumdan hesaplanir (ileriye bakma yok).
    Doner: {adx, atr, atr_median, adx_open, vol_open, open, updated_at}.
    Veri eksik/tanimsizsa kapilar KAPALI sayilir (Patron karari 2026-12-14:
    eksik veride yeni islem acilmaz; acik pozisyonlar yonetilmeye devam eder)."""
    candles = fetch_candles("BTC-USDT-SWAP", limit=100, bar="1D")
    if candles and not candles[-1].get("confirm", True):
        candles = candles[:-1]
    # Bayat 1D veri: son tamamlanmis gunluk mum 3 gunden eskiyse veri
    # guvenilmez; kapilar guvenli modda kapali (updated_at taze olsa da).
    if candles and (time.time() * 1000 - candles[-1]["ts"]) > 3 * 86_400_000:
        return {"adx": None, "atr": None, "atr_median": None,
                "adx_open": False, "vol_open": False,
                "open": not GATES_ENABLED,
                "gates_enabled": GATES_ENABLED,
                "updated_at": now_iso(),
                "reason": ("kapilar kaldirildi (Patron karari)" if not GATES_ENABLED
                           else "1D mum bayat, guvenli mod")}
    if len(candles) < 40:
        return {"adx": None, "atr": None, "atr_median": None,
                "adx_open": False, "vol_open": False,
                "open": not GATES_ENABLED,
                "gates_enabled": GATES_ENABLED,
                "updated_at": now_iso(),
                "reason": ("kapilar kaldirildi (Patron karari)" if not GATES_ENABLED
                           else "yetersiz 1D mum, guvenli mod")}
    highs = [c["high"] for c in candles]
    lows = [c["low"] for c in candles]
    closes = [c["close"] for c in candles]
    adx = adx_series(highs, lows, closes)
    atr = atr_series(highs, lows, closes)
    adx_v = adx[-1]
    atr_v = atr[-1]
    prev = [a for a in atr[-(VOL_GATE_MEDIAN_DAYS + 1):-1] if a is not None]
    median_v = (statistics.median(prev)
                if len(prev) >= VOL_GATE_MEDIAN_DAYS else None)
    adx_open = False if adx_v is None else adx_v >= GATE_ADX_MIN
    vol_open = False if (atr_v is None or median_v is None) else atr_v > median_v * VOL_GATE_FACTOR
    return {
        "adx": round(adx_v, 2) if adx_v is not None else None,
        "atr": round(atr_v, 2) if atr_v is not None else None,
        "atr_median": round(median_v, 2) if median_v is not None else None,
        "vol_gate_factor": VOL_GATE_FACTOR,
        "vol_gate_threshold": round(median_v * VOL_GATE_FACTOR, 2) if median_v is not None else None,
        "adx_open": adx_open,
        "vol_open": vol_open,
        "open": True if not GATES_ENABLED else bool(adx_open and vol_open),
        "gates_enabled": GATES_ENABLED,
        "updated_at": now_iso(),
        "reason": ("kapilar kaldirildi (Patron karari)" if not GATES_ENABLED
                   else ("kapilar acik" if (adx_open and vol_open)
                         else ("ADX kapisi kapali" if not adx_open
                               else "volatilite kapisi kapali"))),
    }


def ema(values: list[float], period: int) -> list[float]:
    if not values:
        return []
    k = 2 / (period + 1)
    out = [values[0]]
    for v in values[1:]:
        out.append(v * k + out[-1] * (1 - k))
    return out


def rsi_series(closes: list[float], n: int = 14) -> list[float | None]:
    """Wilder RSI(14). Ilk n mumda None."""
    out: list[float | None] = [None] * len(closes)
    if len(closes) <= n:
        return out
    gains = [max(closes[i] - closes[i - 1], 0.0) for i in range(1, len(closes))]
    losses = [max(closes[i - 1] - closes[i], 0.0) for i in range(1, len(closes))]
    avg_g = sum(gains[:n]) / n
    avg_l = sum(losses[:n]) / n
    out[n] = 100 - 100 / (1 + avg_g / avg_l) if avg_l > 0 else 100.0
    for i in range(n + 1, len(closes)):
        avg_g = (avg_g * (n - 1) + gains[i - 1]) / n
        avg_l = (avg_l * (n - 1) + losses[i - 1]) / n
        out[i] = 100 - 100 / (1 + avg_g / avg_l) if avg_l > 0 else 100.0
    return out


def macd_histogram(closes: list[float]) -> list[float | None]:
    """MACD histogram = MACD cizgisi (EMA12 - EMA26) - sinyal cizgisi (EMA9).
    Paneldeki macd modulune bu deger yazilir: pozitif = LONG, negatif = SHORT.
    Ilk 34 mum isinma sayilir (None)."""
    if len(closes) < 35:
        return [None] * len(closes)
    e12 = ema(closes, 12)
    e26 = ema(closes, 26)
    macd_line = [a - b for a, b in zip(e12, e26)]
    sig = ema(macd_line, 9)
    hist = [m - s for m, s in zip(macd_line, sig)]
    for i in range(min(34, len(hist))):
        hist[i] = None
    return hist


# --- Ek panel gostergeleri (2026-12-11 modul genisletme) -----------------
# Hepsi analyse() icindeki 1H/4H mumlardan hesaplanir: ek API cagrisi
# YOK, tarama suresi uzamaz. Alim-satim kararina etkisi YOK — sadece
# state'e yazilir, panel modulleri oy verir. Hesaplanamayan alan None
# kalir (ilgili modul BEKLIYOR gorunur, sahte oy yok).
# EKLEMEYEN: EMA50/EMA200 — 100 mumla EMA200 guvenilir hesaplanamaz
# (tohum agirligi ~%37); 200+ mum cekmek taramayi yavaslatirdi.
def stoch_rsi_last(closes: list[float], n: int = 14) -> float | None:
    """Stochastic RSI(14): son RSI'nin son 14 RSI icindeki konumu (0-100)."""
    rsi = [v for v in rsi_series(closes, n) if v is not None]
    if len(rsi) < n:
        return None
    window = rsi[-n:]
    lo, hi = min(window), max(window)
    if hi - lo <= 0:
        return 50.0
    return round((window[-1] - lo) / (hi - lo) * 100, 2)


def bollinger_last(closes: list[float], n: int = 20, k: float = 2.0):
    """Bollinger %B (bant ici konum 0-1) ve bant genisligi (SMA'ya oran)."""
    if len(closes) < n:
        return None, None
    m = sum(closes[-n:]) / n
    sd = (sum((v - m) ** 2 for v in closes[-n:]) / n) ** 0.5
    if sd <= 0:
        return 0.5, 0.0
    upper, lower = m + k * sd, m - k * sd
    pctb = (closes[-1] - lower) / (upper - lower)
    bw = (upper - lower) / m if m else 0.0
    return round(pctb, 4), round(bw, 4)


def cci_last(highs: list[float], lows: list[float], closes: list[float],
             n: int = 20) -> float | None:
    """CCI(20)."""
    if len(closes) < n:
        return None
    tp = [(h + l + c) / 3 for h, l, c in
          zip(highs[-n:], lows[-n:], closes[-n:])]
    sma = sum(tp) / n
    md = sum(abs(v - sma) for v in tp) / n
    if md <= 0:
        return 0.0
    return round((tp[-1] - sma) / (0.015 * md), 2)


def williams_r_last(highs: list[float], lows: list[float], closes: list[float],
                    n: int = 14) -> float | None:
    """Williams %R(14): -100..0."""
    if len(closes) < n:
        return None
    hh = max(highs[-n:])
    ll = min(lows[-n:])
    if hh - ll <= 0:
        return -50.0
    return round((hh - closes[-1]) / (hh - ll) * -100, 2)


def obv_slope_last(closes: list[float], vols: list[float], n: int = 5):
    """OBV'nin son n mumdaki degisimi (ham). Isaret yon verir."""
    if len(closes) < n + 1:
        return None
    obv = [vols[0]]
    for i in range(1, len(closes)):
        if closes[i] > closes[i - 1]:
            obv.append(obv[-1] + vols[i])
        elif closes[i] < closes[i - 1]:
            obv.append(obv[-1] - vols[i])
        else:
            obv.append(obv[-1])
    return round(obv[-1] - obv[-1 - n], 2)


def vwap_position(candles: list[dict]):
    """Gunluk VWAP: bugun 00:00 UTC'den beri 1H mumlarindan.
    Doner: (vwap_degeri, konum_yuzdesi) veya (None, None).
    Bugunden 3'ten az mum varsa guvenilmez sayilir."""
    if not candles:
        return None, None
    now = datetime.now(timezone.utc)
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    midnight_ms = int(midnight.timestamp() * 1000)
    pv = 0.0
    vv = 0.0
    cnt = 0
    for c in candles:
        if c.get("ts", 0) >= midnight_ms:
            tp = (c["high"] + c["low"] + c["close"]) / 3
            v = c.get("vol") or 0
            pv += tp * v
            vv += v
            cnt += 1
    if vv <= 0 or cnt < 3:
        return None, None
    vwap = pv / vv
    last = candles[-1]["close"]
    return (round(vwap, 8),
            round((last - vwap) / vwap * 100, 4) if vwap else None)


def ichimoku_score(highs: list[float], lows: list[float], closes: list[float]):
    """Ichimoku: +1 bulus (fiyat>kijun ve tenkan>kijun), -1 ayi, 0 kararsiz."""
    if len(closes) < 26:
        return None
    tenkan = (max(highs[-9:]) + min(lows[-9:])) / 2
    kijun = (max(highs[-26:]) + min(lows[-26:])) / 2
    last = closes[-1]
    if last > kijun and tenkan > kijun:
        return 1.0
    if last < kijun and tenkan < kijun:
        return -1.0
    return 0.0


def parabolic_sar_last(highs: list[float], lows: list[float], closes: list[float]):
    """Parabolic SAR (AF 0.02, max 0.20) son degeri."""
    n = len(closes)
    if n < 5:
        return None
    up = closes[1] >= closes[0]
    sar = lows[0] if up else highs[0]
    ep = highs[0] if up else lows[0]
    af = 0.02
    for i in range(1, n):
        prev_sar = sar
        sar = prev_sar + af * (ep - prev_sar)
        if up:
            sar = min(sar, lows[i - 1], lows[i - 2] if i >= 2 else lows[i - 1])
            if lows[i] < sar:
                up = False
                sar = ep
                ep = lows[i]
                af = 0.02
            else:
                if highs[i] > ep:
                    ep = highs[i]
                    af = min(af + 0.02, 0.20)
        else:
            sar = max(sar, highs[i - 1], highs[i - 2] if i >= 2 else highs[i - 1])
            if highs[i] > sar:
                up = True
                sar = ep
                ep = highs[i]
                af = 0.02
            else:
                if lows[i] < ep:
                    ep = lows[i]
                    af = min(af + 0.02, 0.20)
    return round(sar, 8)


def keltner_position(closes: list[float], highs: list[float], lows: list[float]):
    """Keltner konumu: (fiyat - EMA20) / (2*ATR10). >1 ust bant ustu,
    <-1 alt bant alti."""
    if len(closes) < 21:
        return None
    e20 = ema(closes, 20)[-1]
    atr10 = atr_series(highs, lows, closes, n=10)[-1]
    if not atr10:
        return None
    return round((closes[-1] - e20) / (2 * atr10), 4)


def donchian_position(highs: list[float], lows: list[float], closes: list[float],
                      n: int = 20) -> float | None:
    """Donchian konumu: son 20 mum araligindaki konum (0-1)."""
    if len(closes) < n:
        return None
    upper = max(highs[-n:])
    lower = min(lows[-n:])
    if upper - lower <= 0:
        return 0.5
    return round((closes[-1] - lower) / (upper - lower), 4)


def supertrend_last(highs: list[float], lows: list[float], closes: list[float],
                    n: int = 10, mult: float = 3.0):
    """Supertrend(10, 3) son degeri."""
    if len(closes) < n + 1:
        return None
    atr = atr_series(highs, lows, closes, n=n)
    hl2 = [(h + l) / 2 for h, l in zip(highs, lows)]
    fu = [None] * len(closes)
    fl = [None] * len(closes)
    st = [None] * len(closes)
    trend = [1] * len(closes)
    for i in range(len(closes)):
        upper = hl2[i] + mult * atr[i]
        lower = hl2[i] - mult * atr[i]
        if i == 0:
            fu[i], fl[i] = upper, lower
            st[i] = lower
            continue
        fu[i] = upper if (upper < fu[i - 1] or closes[i - 1] > fu[i - 1]) else fu[i - 1]
        fl[i] = lower if (lower > fl[i - 1] or closes[i - 1] < fl[i - 1]) else fl[i - 1]
        if closes[i] > fu[i - 1]:
            trend[i] = 1
        elif closes[i] < fl[i - 1]:
            trend[i] = -1
        else:
            trend[i] = trend[i - 1]
        st[i] = fl[i] if trend[i] == 1 else fu[i]
    return round(st[-1], 8) if st[-1] is not None else None


def analyse(candles: list[dict], candles_4h: list[dict],
            candles_15m: list[dict] | None = None) -> dict | None:
    """G20V sinyal analizi (backtest9.py simulate() ile ayni mantik).
    1H kapanis kirilimi + 4H trend + hacim + 4H ADX.
    Kapanmamis son mum kullanilmaz. Yeterli mum yoksa None.
    4H trend/ADX icin son kapanmis 4H mumu alinir (1H sinyal mumunun
    kapandigi saate kadar tamamlanmis olan)."""
    if candles and not candles[-1].get("confirm", True):
        candles = candles[:-1]
    if candles_4h and not candles_4h[-1].get("confirm", True):
        candles_4h = candles_4h[:-1]
    if len(candles) < WARMUP_BARS or len(candles_4h) < 30:
        return None
    closes = [c["close"] for c in candles]
    highs = [c["high"] for c in candles]
    lows = [c["low"] for c in candles]
    vols = [c["vol"] for c in candles]
    last = closes[-1]

    # Panel modulleri icin 1H gostergeler (sinyal kararina etkisi YOK —
    # sadece state'e yazilir; alim-satim karari asagidaki kirilim +
    # 4H trend + hacim + ADX kurallarindan ibarettir).
    e9_1h = ema(closes, 9)
    e21_1h = ema(closes, 21)
    ema9_v = e9_1h[-1]
    ema21_v = e21_1h[-1]
    mom_pct = ((closes[-1] - closes[-2]) / closes[-2] * 100) if closes[-2] else 0.0
    rsi_v = rsi_series(closes)[-1]
    macd_v = macd_histogram(closes)[-1]
    trend_1h_v = ("YUKARI" if ema9_v > ema21_v
                  else ("ASAGI" if ema9_v < ema21_v else "YATAY"))

    # Ek panel gostergeleri (2026-12-11 modul genisletme): sadece veri,
    # karar mantigina etkisi YOK.
    stoch_rsi_v = stoch_rsi_last(closes)
    boll_pctb_v, boll_bw_v = bollinger_last(closes)
    adx_1h_v = adx_series(highs, lows, closes)[-1]
    cci_v = cci_last(highs, lows, closes)
    willr_v = williams_r_last(highs, lows, closes)
    obv_slope_v = obv_slope_last(closes, vols)
    vwap_v, vwap_pos_v = vwap_position(candles)
    ichimoku_v = ichimoku_score(highs, lows, closes)
    sar_v = parabolic_sar_last(highs, lows, closes)
    keltner_v = keltner_position(closes, highs, lows)
    donchian_v = donchian_position(highs, lows, closes)
    supertrend_v = supertrend_last(highs, lows, closes)

    # Kirilim: onceki BREAKOUT_N (50) mumun en yuksegi / en dusugu
    hi = max(highs[-BREAKOUT_N - 1:-1])
    lo = min(lows[-BREAKOUT_N - 1:-1])
    breakout = "LONG" if last > hi else ("SHORT" if last < lo else "BEKLE")
    # Destek/direnc konumu: kirilim araligindaki yer (0-1)
    sr_pos_v = round((last - lo) / (hi - lo), 4) if hi > lo else 0.5

    # 4H trend + ADX (son kapanmis 4H mumu)
    c4c = [c["close"] for c in candles_4h]
    c4h = [c["high"] for c in candles_4h]
    c4l = [c["low"] for c in candles_4h]
    mom_4h_v = (round((c4c[-1] - c4c[-2]) / c4c[-2] * 100, 4)
                if len(c4c) >= 2 and c4c[-2] else None)
    e9_4 = ema(c4c, 9)
    e21_4 = ema(c4c, 21)
    trend_4h = "YUKARI" if e9_4[-1] > e21_4[-1] else "ASAGI"
    adx_4 = adx_series(c4h, c4l, c4c)
    adx_v = adx_4[-1]

    # Hacim onayi: kirilim mumu hacmi >= son 20 mumun ortalamasinin 1,5 kati
    avg_vol = sum(vols[-21:-1]) / 20
    vol_ratio = (vols[-1] / avg_vol) if avg_vol > 0 else 0.0

    # ATR stop mesafesi (1H)
    atr = atr_series(highs, lows, closes)
    atr_v = atr[-1]
    atr_mean20 = (sum(atr[-20:]) / len(atr[-20:])
                  if len(atr) >= 20 else None)
    atr_ratio_v = (round(atr_v / atr_mean20, 4)
                   if (atr_v and atr_mean20) else None)
    sl_dist = atr_v * ATR_MULT if atr_v else 0.0

    # Yon bazli 4H ADX esigi: LONG >= 35, SHORT >= 17,5 (2026-12-18)
    adx_min = ADX_MIN_LONG if breakout == "LONG" else ADX_MIN_SHORT
    signal = "BEKLE"
    reason = ""
    if breakout == "BEKLE":
        reason = f"kirlim yok (son kapanis {last:.4g}, {BREAKOUT_N} mum araligi {lo:.4g}-{hi:.4g})"
    elif breakout == "LONG" and trend_4h != "YUKARI":
        reason = "yukari kirlim ama 4H trend ASAGI"
    elif breakout == "SHORT" and trend_4h != "ASAGI":
        reason = "asagi kirlim ama 4H trend YUKARI"
    elif adx_v is None or adx_v < adx_min:
        reason = f"4H ADX dusuk ({adx_v if adx_v is not None else 'tanimsiz'} < {adx_min:g}, {breakout})"
    elif vol_ratio < VOL_MULT:
        reason = f"hacim onayi yok (x{vol_ratio:.2f} < {VOL_MULT}x)"
    elif sl_dist <= 0:
        reason = "ATR tanimsiz"
    else:
        signal = breakout
        reason = (f"{breakout} kirlim {last:.4g} > {hi:.4g} / < {lo:.4g}, "
                  f"4H trend {trend_4h}, ADX {adx_v:.1f}, hacim x{vol_ratio:.2f}, "
                  f"ATR x{ATR_MULT} stop")
    early_score = 0
    early_direction = None
    early_reason_parts = []
    try:
        # Erken aday katmani: 15m kapanmis mumlardan hesaplanir.
        # Yalnizca izleme/puanlama icindir; mevcut G20V giris kurallarini degistirmez.
        if candles_15m:
            c15 = [c for c in candles_15m if c.get("confirm", True)]
            if len(c15) >= 25:
                c15_close = [c["close"] for c in c15]
                c15_vol = [c["vol"] for c in c15]
                e9_15 = ema(c15_close, 9)[-1]
                e21_15 = ema(c15_close, 21)[-1]
                m15 = ((c15_close[-1] - c15_close[-2]) / c15_close[-2] * 100
                       if c15_close[-2] else 0.0)
                avg15 = sum(c15_vol[-21:-1]) / 20 if len(c15_vol) >= 21 else 0.0
                vr15 = c15_vol[-1] / avg15 if avg15 > 0 else 0.0
                # Erken aday, 1H kirilim seviyesine 0.5 ATR icinde yaklasmali.
                long_gap = (hi - last) / atr_v if atr_v and atr_v > 0 else 999.0
                short_gap = (last - lo) / atr_v if atr_v and atr_v > 0 else 999.0
                if trend_4h == "YUKARI" and e9_15 > e21_15 and m15 > 0 and long_gap >= -0.15 and long_gap <= 0.50:
                    early_direction = "LONG"
                    early_score += 25
                    early_reason_parts.append("4H/15m trend uyumlu")
                    early_score += 20 if long_gap <= 0.20 else 12
                    early_reason_parts.append(f"1H kirilima {long_gap:.2f} ATR")
                    early_score += 15 if m15 >= 0.25 else 8
                    early_reason_parts.append(f"15m momentum %{m15:.2f}")
                    early_score += 15 if vr15 >= 1.5 else (8 if vr15 >= 1.1 else 0)
                    early_reason_parts.append(f"15m hacim x{vr15:.2f}")
                elif trend_4h == "ASAGI" and e9_15 < e21_15 and m15 < 0 and short_gap >= -0.15 and short_gap <= 0.50:
                    early_direction = "SHORT"
                    early_score += 25
                    early_reason_parts.append("4H/15m trend uyumlu")
                    early_score += 20 if short_gap <= 0.20 else 12
                    early_reason_parts.append(f"1H kirilima {short_gap:.2f} ATR")
                    early_score += 15 if m15 <= -0.25 else 8
                    early_reason_parts.append(f"15m momentum %{m15:.2f}")
                    early_score += 15 if vr15 >= 1.5 else (8 if vr15 >= 1.1 else 0)
                    early_reason_parts.append(f"15m hacim x{vr15:.2f}")
                if early_direction:
                    early_score += 10 if (adx_v is not None and adx_v >= 20) else 0
                    early_score += 10 if (vol_ratio >= 1.0) else 0
                    early_score = min(95, early_score)
    except Exception:  # noqa: BLE001 - erken katman hatasi sinyali dusurmez
        early_score = 0
        early_direction = None
        early_reason_parts = []
    direction = "YUKARI" if trend_4h == "YUKARI" else "ASAGI"
    return {
        "price": last,
        "ema9": round(ema9_v, 8),
        "ema21": round(ema21_v, 8),
        "momentum_pct": round(mom_pct, 4),
        "rsi": round(rsi_v, 2) if rsi_v is not None else None,
        "macd": round(macd_v, 8) if macd_v is not None else None,
        "trend_1h": trend_1h_v,
        "stoch_rsi": stoch_rsi_v,
        "bollinger_pctb": boll_pctb_v,
        "bollinger_bw": boll_bw_v,
        "atr_value": round(atr_v, 6) if atr_v else None,
        "atr_ratio": atr_ratio_v,
        "adx_1h": round(adx_1h_v, 2) if adx_1h_v is not None else None,
        "cci": cci_v,
        "williams_r": willr_v,
        "obv_slope": obv_slope_v,
        "vwap": vwap_v,
        "vwap_pos": vwap_pos_v,
        "ichimoku": ichimoku_v,
        "sar": sar_v,
        "keltner_pos": keltner_v,
        "donchian_pos": donchian_v,
        "supertrend": supertrend_v,
        "momentum_4h": mom_4h_v,
        "sr_pos": sr_pos_v,
        "breakout_high": hi,
        "breakout_low": lo,
        "trend_4h": trend_4h,
        "adx_4h": round(adx_v, 2) if adx_v is not None else None,
        "atr": round(atr_v, 6) if atr_v else None,
        "sl_dist": round(sl_dist, 8) if sl_dist else None,
        "volume_ratio": round(vol_ratio, 4),
        "early_direction": early_direction if early_direction and early_score >= 55 else None,
        "early_score": int(early_score),
        "early_score_max": 95,
        "early_reason": "; ".join(early_reason_parts) if early_reason_parts else "Erken aday kosullari olusmadi",
        "direction": direction,
        "signal": signal,
        "reason": reason,
        "candle_ts": candles[-1]["ts"],
    }


# --- State ---------------------------------------------------------------
def default_state() -> dict:
    today = datetime.now(timezone.utc).date().isoformat()
    return {
        "version": STATE_VERSION,
        "mode": "paper",
        "exchange": "OKX",
        "market_type": "USDT perpetual (SWAP)",
        "timeframe": BAR,
        "strategy": "Patron tasarimi: butun kripto coinler, 1H kirlim (50 mum) + 4H trend + hacim 1,5x + 4H ADX LONG>=35/SHORT>=17,5 sinyali; STOP YOK, tam kar hedefi yok; +5 ATR lehte dokunusta %50 kismi kar (Patron karari 2026-12-24), kalan cikis likidasyon (~%66,1 ters, kayip marjla sinirli) veya 60 saat dolunca piyasa fiyatindan kapanis; max 30 pozisyon. BTC 1D kapilari kaldirildi (2026-12-31). Iki sinyal de ters acilir: LONG->SHORT, SHORT->LONG (Patron karari 2027-01-01). Sanal/paper.",
        "updated_at": now_iso(),
        "balance": START_BALANCE,
        "equity": START_BALANCE,
        "equity_history": [],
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
        # Tam islem gecmisi (son 2000 kapanis, en yeni basta);
        # recent_trades panel icin 50 ile sinirli kalir.
        "trades_history": [],
        # Fiyati alinamayan acik pozisyon sayaci (sessiz atlama yok).
        "price_missing": {"count": 0, "last_at": None, "last_symbol": None},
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
        # Giris kaydi: sembol -> giris yapilan sinyal mumunun candle_ts'i.
        # Ayni 1H mumuyla ikinci girisi engeller (pozisyon kapansa bile).
        # Eski kayitlar her tur budanir (2 saatten eski mum zaten
        # yas sinirina takilir, kayda gerek kalmaz).
        "entered_candles": {},
        # Kapanis yoneticisi (close_position modulu): her tur calisir,
        # kontrol edilen pozisyon sayisi + kapanis nedenleri gercek veridir.
        "close_manager": {"checked": 0, "closed": 0, "partials": 0, "reasons": {}, "updated_at": None},
        "market": [],
        "universe": {
            "total": 0,
            "live_usdt_swap": 0,
            "tradable": 0,
            "watchlist": 0,
            "top_n": UNIVERSE_TOP_N,
            "non_crypto_blocked": 0,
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
            "risk_per_trade_pct": SL_USD / START_BALANCE * 100,  # boyut referansi $20 / $10.000 = %0,2 (risk siniri degil)
            "risk_per_trade_usd": SL_USD,
            "max_leverage": LEVERAGE,
            "leverage": LEVERAGE,
            "stop_loss": "YOK (stopsuz 60sa denemesi)",
            "take_profit": "tam TP yok; +5 ATR'de %50 kismi kar (2026-12-24)",
            "tp_enabled": TP_ENABLED,
            "partial_atr": PARTIAL_ATR,
            "partial_frac": PARTIAL_FRAC,
            "stop_loss_usd": None,
            "stop_enabled": STOP_ENABLED,
            "liquidation_pct": LIQ_PCT * 100,
            "funding_rate_8h_pct": FUNDING_RATE_8H * 100,
            "take_profit_usd": TP_USD if TP_ENABLED else None,
            "breakout_bars": BREAKOUT_N,
            "adx_min_4h_long": ADX_MIN_LONG,
            "adx_min_4h_short": ADX_MIN_SHORT,
            "volume_mult": VOL_MULT,
            "gate_adx_min_1d": GATE_ADX_MIN,
            "vol_gate_median_days": VOL_GATE_MEDIAN_DAYS,
            "vol_gate_factor": VOL_GATE_FACTOR,
            "daily_max_loss_pct": DAILY_MAX_LOSS_PCT * 100,
            "max_open_positions": MAX_OPEN_POSITIONS,
            "max_hold_minutes": MAX_HOLD_MINUTES,
            "fee_roundtrip_pct": FEE_RATE_ROUNDTRIP * 100,
        },
        "feed": [],
    }


def _backup_state_file(path: Path, reason: str) -> None:
    """State sifirlanmadan once eski dosyayi zaman damgali yedege kopyala.
    Var olan yedeğin uzerine yazilmaz; sessiz veri kaybi olmasin."""
    try:
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        bak = path.with_name(f"{path.name}.bak-{ts}")
        n = 1
        while bak.exists():
            bak = path.with_name(f"{path.name}.bak-{ts}-{n}")
            n += 1
        shutil.copy2(path, bak)
        log(f"State yedeklendi ({reason}): {bak.name}")
    except Exception as e:  # noqa: BLE001
        log(f"State yedegi alinamadi ({reason}): {e}")


def load_state(path: Path) -> dict:
    if path.exists():
        try:
            with open(path, encoding="utf-8") as f:
                st = json.load(f)
            if st.get("version") != STATE_VERSION:
                # Yeni sayfa (Patron 2026-12-13): eski sistemin bakiyesi,
                # acik pozisyonlari ve sayaclari devralinmaz; $10.000
                # sanal bakiyeyle sifirdan baslanir.
                log(f"Surum degisti ({st.get('version')} -> {STATE_VERSION}): "
                    "yeni sayfa, state sifirlandi.")
                _backup_state_file(path, "surum degisikligi")
                return default_state()
            # Tip dogrulama: JSON gecerli ama alanlar bozuk tipteyse bot
            # her turda cokmesin; yedek alip guvenli varsayilana don.
            def _is_num(v):
                return _finite(v)
            if (not _is_num(st.get("balance")) or not _is_num(st.get("equity"))
                    or not isinstance(st.get("open_positions"), list)):
                log("state alan tipleri bozuk (balance/equity/open_positions), "
                    "yedek alınıp sıfırdan başlanıyor.")
                _backup_state_file(path, "bozuk alan tipleri")
                return default_state()
            # take_profit zorunlu degil: TP kapaliyken yeni pozisyonlarda
            # None olabilir; eski pozisyonlardaki sayisal deger korunur
            # ama TP_ENABLED=False iken tetiklemez.
            _req_num = ("entry", "qty", "notional", "margin",
                        "stop_loss", "opened_at_ms")
            _valid_pos = []
            for _p in st["open_positions"]:
                if (isinstance(_p, dict) and _p.get("symbol")
                        and _p.get("instId")
                        and _p.get("direction") in ("LONG", "SHORT")
                        and all(_is_num(_p.get(k)) and _p.get(k) > 0
                                for k in _req_num)):
                    _valid_pos.append(_p)
                else:
                    log(f"Bozuk pozisyon kaydı atlandı: {_p!r:.200}")
            st["open_positions"] = _valid_pos
            had_lifetime = isinstance(st.get("lifetime"), dict)
            had_history = isinstance(st.get("trades_history"), list)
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
                                 ("trades_history", []),
                                 ("signals", {}), ("entered_candles", {}),
                                 ("market", []), ("feed", [])):
                if not isinstance(st.get(key), type(default)):
                    st[key] = default.copy()
            if not isinstance(st.get("risk"), dict):
                st["risk"] = {}
            if not isinstance(st.get("price_missing"), dict):
                st["price_missing"] = {"count": 0, "last_at": None,
                                       "last_symbol": None}
            if not had_history:
                # Ilk yukseltme: eldeki recent_trades ile tohumla;
                # pencereden dusmus eski islemler bilinmiyor, uydurulmuyor.
                st["trades_history"] = list(st.get("recent_trades") or [])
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
            # Ic alan tipleri: bozuk tip her turda cokme dongusu
            # yaratmasin; sayisal alanlar guvenli degere cekilir.
            for _p in st["open_positions"]:
                # Kaldirac degisikligi (2026-12-20, 10x->3x): tasinan
                # pozisyonun marjini ve likidasyon fiyatini yeni
                # kaldirac'a gore yeniden hesapla; yoksa eski %9,5
                # seviyesi ve eski marjin state'te kalir.
                if _finite(_p.get("notional")) and _finite(_p.get("entry")) \
                        and _p.get("direction") in ("LONG", "SHORT"):
                    _p["margin"] = round(_p["notional"] / LEVERAGE, 2)
                    _p["leverage"] = LEVERAGE
                    _liq = _p["entry"] * (1 - LIQ_PCT) \
                        if _p["direction"] == "LONG" \
                        else _p["entry"] * (1 + LIQ_PCT)
                    _p["liquidation_price"] = _round_sig(_liq)
                    # Stop ileride geri gelirse bu blok onu sessizce
                    # silmesin: stop_loss yalnizca stopsuz duzende
                    # likidasyon fiyatina esitlenir.
                    if not STOP_ENABLED:
                        _p["stop_loss"] = _p["liquidation_price"]
                # Kismi kar alanlari (2026-12-24): eski pozisyonlarda
                # yok. Giris ATR'si kayitli degil; boyutlandirma
                # formulunden geri hesaplanir (notional, size_scale
                # oncesi degeriyle): 20/notional = 1,5*ATR/entry +
                # komisyon. Tavanlara takilmis pozisyonda tahmin
                # sapabilir; kaynak alani bunu acikca isaretler.
                if not isinstance(_p.get("partial_done"), bool):
                    _p["partial_done"] = False
                if not _finite(_p.get("partial_pnl")):
                    _p["partial_pnl"] = 0.0
                if not _finite(_p.get("orig_notional")) \
                        or _p.get("orig_notional", 0) <= 0:
                    _p["orig_notional"] = _p.get("notional")
                if not _finite(_p.get("orig_qty")) \
                        or _p.get("orig_qty", 0) <= 0:
                    _p["orig_qty"] = _p.get("qty")
                if not _finite(_p.get("orig_margin")) \
                        or _p.get("orig_margin", 0) <= 0:
                    _p["orig_margin"] = _p.get("margin")
                if not _p["partial_done"] and not _finite(_p.get("partial_price")):
                    _scale = _safe_float(_p.get("size_scale"), 1.0) or 1.0
                    _orig_notional = (_p["notional"] / _scale
                                      if _scale > 0 else _p["notional"])
                    _atr_est = None
                    if _orig_notional and _orig_notional > 0:
                        _cand = (_p["entry"]
                                 * (ATR_RISK_USD / _orig_notional
                                    - FEE_RATE_ROUNDTRIP) / ATR_MULT)
                        if _finite(_cand) and _cand > 0:
                            _atr_est = _cand
                    if _atr_est:
                        _mult = 1 if _p["direction"] == "LONG" else -1
                        _p["atr_entry"] = _round_sig(_atr_est)
                        _p["partial_price"] = _round_sig(
                            _p["entry"] + _mult * PARTIAL_ATR * _atr_est)
                        _p["partial_atr_source"] = "tahmini-boyut"
                    else:
                        _p["atr_entry"] = None
                        _p["partial_price"] = None
                        _p["partial_atr_source"] = "yok"
                # MFE/MAE kaydi eski pozisyonlarda yok; gecmis uc
                # hareket bilinmez, uydurulmaz. Sayac paket
                # yuklemesinden itibaren isler (excursion_since).
                for _k in ("mfe_pct", "mae_pct", "mfe_atr", "mae_atr"):
                    if not _finite(_p.get(_k)):
                        _p[_k] = 0.0
                if not isinstance(_p.get("excursion_since"), str):
                    _p["excursion_since"] = now_iso()
                if not _finite(_p.get("unrealized_pnl")):
                    _p["unrealized_pnl"] = 0.0
                if not _finite(_p.get("unrealized_pnl_pct")):
                    _p["unrealized_pnl_pct"] = 0.0
                if not _finite(_p.get("leverage")):
                    _p["leverage"] = LEVERAGE
                if not isinstance(_p.get("opened_at"), str):
                    _p["opened_at"] = now_iso()
            st["equity_history"] = [
                x for x in st.get("equity_history", [])
                if isinstance(x, dict) and _finite(x.get("equity"))]
            if not _finite(st.get("peak_equity")):
                st["peak_equity"] = None
            if not isinstance(st.get("metrics"), dict):
                st["metrics"] = {}
            for _k in ("max_drawdown", "max_drawdown_pct", "peak_equity",
                       "profit_factor", "avg_win", "avg_loss",
                       "gross_win", "gross_loss"):
                if st["metrics"].get(_k) is not None and not _finite(st["metrics"].get(_k)):
                    st["metrics"][_k] = None
            for _k in ("total_trades", "winning_trades", "losing_trades",
                       "long_trades", "short_trades"):
                st["lifetime"][_k] = _safe_int(st["lifetime"].get(_k))
            if not _finite(st["lifetime"].get("realized_pnl")):
                st["lifetime"]["realized_pnl"] = round(
                    float(st["balance"]) - START_BALANCE, 2)
            if not _finite(st.get("daily_start_equity")):
                st["daily_start_equity"] = st.get("equity", START_BALANCE)
            if not _finite(st.get("daily_pnl")):
                st["daily_pnl"] = 0.0
            st["universe"]["batch_index"] = _safe_int(
                st["universe"].get("batch_index"))
            st["universe"]["total_batches"] = _safe_int(
                st["universe"].get("total_batches"))
            st["signals"] = {k: v for k, v in st.get("signals", {}).items()
                             if isinstance(v, dict)}
            st["entered_candles"] = {
                k: _safe_int(v) for k, v in st.get("entered_candles", {}).items()
                if _safe_int(v) > 0}
            if not isinstance(st.get("gates"), dict):
                st["gates"] = {}
            if not isinstance(st.get("price_missing"), dict):
                st["price_missing"] = {"count": 0, "last_at": None,
                                       "last_symbol": None}
            st["price_missing"]["count"] = _safe_int(
                st["price_missing"].get("count"))
            st["risk"] = base["risk"]
            st["strategy"] = base["strategy"]
            st["timeframe"] = base["timeframe"]
            return st
        except Exception as e:  # noqa: BLE001
            log(f"state_g20v.json okunamadi ({e}), sifirdan baslaniyor.")
            _backup_state_file(path, "okunamayan state")
    return default_state()


def _json_safe(obj):
    """NaN/Infinity JSON'a gecersiz literal olarak yazilmasin
    (panel JSON.parse reddeder); sonlu olmayan sayilar None olur."""
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    if isinstance(obj, dict):
        return {k: _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_json_safe(v) for v in obj]
    return obj


def save_state(path: Path, state: dict) -> None:
    state["updated_at"] = now_iso()
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(_json_safe(state), f, ensure_ascii=False, indent=2,
                  allow_nan=False)
    os.replace(tmp, path)


def recalc_stats(state: dict) -> None:
    """Kapanan islemlerden istatistikleri yeniden hesapla.
    Toplam islem / kazanma orani OMURLUK sayactan gelir; recent_trades
    50 ile sinirli oldugu icin pencereden hesaplansaydi eski islemler
    kaybolurdu. trades_per_hour ve avg_hold_seconds tam gecmisten
    (trades_history) hesaplanir; yoksa recent_trades'e duser."""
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
    # son 1 saatteki islem + ortalama tutma: tam gecmisten (son 50
    # penceresi saatte 50'den cok kapanista eksik sayardi)
    hist = state.get("trades_history") or trades
    now_ms = int(time.time() * 1000)
    def _num(v):
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None
    state["trades_per_hour"] = sum(
        1 for t in hist if isinstance(t, dict)
        and _num(t.get("closed_at_ms")) is not None
        and 0 <= now_ms - _num(t["closed_at_ms"]) <= 3_600_000)
    holds = [_num(t.get("hold_seconds")) for t in hist if isinstance(t, dict)]
    holds = [h for h in holds if h and h > 0]
    state["avg_hold_seconds"] = round(sum(holds) / len(holds)) if holds else 0
    # toplam PnL = bakiye - baslangic + acik pozisyon gerceklesmemis PnL
    unreal = sum(_safe_float(p.get("unrealized_pnl"), 0.0)
                 for p in state.get("open_positions", [])
                 if isinstance(p, dict))
    state["equity"] = round(state["balance"] + unreal, 2)
    state["total_pnl"] = round(state["equity"] - START_BALANCE, 2)
    state["total_pnl_pct"] = round(state["total_pnl"] / START_BALANCE * 100, 2) if START_BALANCE else 0.0
    # Metrikler: trades_history (son 2000 kapanis) uzerinden.
    hist_pnls = [float(t["pnl"]) for t in state.get("trades_history", [])
                 if isinstance(t, dict) and _finite(t.get("pnl"))]
    gross_win = sum(x for x in hist_pnls if x > 0)
    gross_loss = -sum(x for x in hist_pnls if x < 0)
    win_pnls = [x for x in hist_pnls if x > 0]
    loss_pnls = [x for x in hist_pnls if x < 0]
    _prev_dd = (state.get("metrics") or {}).get("max_drawdown")
    _prev_dd_pct = (state.get("metrics") or {}).get("max_drawdown_pct")
    state["metrics"] = {
        # Kayip yoksa profit factor tanimsiz -> None (JSON'da inf yok)
        "profit_factor": (round(gross_win / gross_loss, 3)
                          if gross_loss > 0 else None),
        "avg_win": round(sum(win_pnls) / len(win_pnls), 2) if win_pnls else 0.0,
        "avg_loss": round(sum(loss_pnls) / len(loss_pnls), 2) if loss_pnls else 0.0,
        "gross_win": round(gross_win, 2),
        "gross_loss": round(gross_loss, 2),
        "trades_in_metrics": len(hist_pnls),
        "updated_at": now_iso(),
    }
    # Max drawdown: baslangictan beri tepe (peak_equity) ayrica tutulur;
    # equity_history son 500 turla sinirli oldugu icin tek basina yetmez.
    eq_vals = [float(x["equity"]) for x in state.get("equity_history", [])
               if isinstance(x, dict) and _finite(x.get("equity"))]
    _prev_peak = state.get("peak_equity")
    peak = max(([float(_prev_peak)] if _finite(_prev_peak) else [])
               + eq_vals + [state["equity"]])
    state["peak_equity"] = round(peak, 2)
    max_dd = 0.0
    max_dd_pct = 0.0
    _run_peak = None
    for v in eq_vals:
        _run_peak = v if _run_peak is None else max(_run_peak, v)
        dd = _run_peak - v
        if dd > max_dd:
            max_dd = dd
            max_dd_pct = dd / _run_peak * 100 if _run_peak else 0.0
    # Tepeden guncel equity'ye dusus ve onceki kayitli deger de hesaba katilir
    # (metrik pencere kaydıkca kuculmesin).
    _dd_now = peak - state["equity"]
    if _dd_now > max_dd:
        max_dd = _dd_now
        max_dd_pct = _dd_now / peak * 100 if peak else 0.0
    if _finite(_prev_dd) and float(_prev_dd) > max_dd:
        max_dd = float(_prev_dd)
        max_dd_pct = (float(_prev_dd_pct) if _finite(_prev_dd_pct)
                      else (max_dd / peak * 100 if peak else 0.0))
    state["metrics"]["max_drawdown"] = round(max_dd, 2)
    state["metrics"]["max_drawdown_pct"] = round(max_dd_pct, 2)
    state["metrics"]["peak_equity"] = round(peak, 2)


def check_daily_reset(state: dict) -> None:
    today = datetime.now(timezone.utc).date().isoformat()
    if state.get("daily_date") != today:
        state["daily_date"] = today
        state["daily_start_equity"] = state.get("equity", START_BALANCE)
        state["daily_pnl"] = 0.0
        state["daily_loss_limit_hit"] = False
        log(f"Yeni gun ({today}); gunluk baslangic equity: {state['daily_start_equity']}")


# --- Pozisyon yonetimi ----------------------------------------------------
def entry_guard(state: dict, symbol: str, sig: dict,
                now_ms: int | None = None) -> tuple[bool, str]:
    """Yeni giris tazelik kontrolu (2026-12-12 duzeltme paketi).

    Sinyal son kapanmis 1H mumuna bagli; bot saatte ~6 kez calistigi
    icin ayni sinyal saat boyunca gecerli gorunur. Iki kural:
      1) Yas siniri: giris, sinyal mumu kapanisindan en fazla
         ENTRY_MAX_AGE_MIN dakika icinde acilabilir. Daha eskiyse
         fiyat coktan kacmistir (backtest kirilim kapanisinda girer).
      2) Ayni mumla ikinci giris yok: state["entered_candles"]'da
         sembol icin bu candle_ts kayitliysa (pozisyon kapansa bile)
         tekrar girilmez.
    Donus: (izin_var_mi, sebep). candle_ts yoksa giris engellenir
    (analyse() her zaman yazar; yoksa tazelik dogrulanamaz)."""
    candle_ts = sig.get("candle_ts")
    if not candle_ts:
        return False, "candle_ts yok, sinyal tazeligi dogrulanamadi"
    try:
        candle_ts = int(candle_ts)
    except (TypeError, ValueError, OverflowError):
        return False, f"candle_ts gecersiz ({candle_ts!r})"
    if now_ms is None:
        now_ms = int(time.time() * 1000)
    close_ms = candle_ts + CANDLE_1H_MS
    age_min = (now_ms - close_ms) / 60_000
    if age_min < -1:
        return False, "sinyal mumu gelecekte (kapanmamis/bozuk veri)"
    if age_min > ENTRY_MAX_AGE_MIN:
        return False, (f"sinyal mumu eski (kapanistan {age_min:.0f} dk gecti, "
                       f"sinir {ENTRY_MAX_AGE_MIN} dk)")
    # Patron karari (2026-12-14): ayni mumla ikinci giris yok
    # (pozisyon kapansa bile). Stop sonrasi ayni sinyalle yeniden
    # girmek kayip serisini ucret odeyerek uzatir.
    entered = state.get("entered_candles") or {}
    if _safe_int(entered.get(symbol)) == candle_ts:
        return False, "bu 1H mumuyla zaten giris yapildi (tekrar giris engellendi)"
    if any(p["symbol"] == symbol for p in state.get("open_positions", [])):
        return False, "bu sembolde zaten acik pozisyon var"
    return True, ""


def open_position(state: dict, symbol: str, inst_id: str, signal: dict) -> dict | None:
    equity = _safe_float(state.get("equity"), START_BALANCE)
    entry = signal["price"]
    sl_dist = signal.get("sl_dist") or 0.0
    if not _finite(entry) or not _finite(sl_dist) or sl_dist <= 0 or entry <= 0:
        log(f"  {symbol}: ATR stop mesafesi yok, islem acilmadi.")
        return None
    if equity <= 0:
        log(f"  {symbol}: equity <= 0 (${equity:,.2f}), islem acilmadi.")
        return None
    # Patron tasarimi A boyutlandirma: notional, 1.5 ATR'lik hareket
    # ~ATR_RISK_USD ($20) edecek sekilde secilir (boyut referansi;
    # stop yok, tam kar hedefi yok, +5 ATR'de %50 kismi kar).
    effective_risk_pct = sl_dist / entry + FEE_RATE_ROUNDTRIP
    notional = ATR_RISK_USD / effective_risk_pct
    # Notional tavani: komisyon SL_USD'yi yemesin, marjin tek pozisyonda
    # equity'nin yarisini gecmesin.
    notional = min(notional, equity * LEVERAGE * 0.5)
    # Komisyon tavani: notional'i fee < SL_USD-1 olacak sekilde
    # sinirlar (giris atlanmaz, pozisyon kuculur). Bu bir stop/risk
    # siniri degildir; kayip likidasyonda marja kadar buyuyebilir.
    notional = min(notional, (SL_USD - 1.0) / FEE_RATE_ROUNDTRIP)
    margin = notional / LEVERAGE
    # toplam marjin kullanimi equity'yi gecmesin.
    # A boyutlandirma: notional 1,5 ATR = $20 olacak sekilde secilir;
    # toplam marjin equity'yi gecemez (max 30 pozisyon siniri ayrica var).
    used_margin = sum(p.get("margin", 0) for p in state["open_positions"])
    # Kismi marjin: bos marjin istenen boyuta yetmiyorsa islem tamamen
    # reddedilmez; pozisyon kalan marjine gore orantili kuculur ve
    # stop $ hedefi de ayni oranda kuculur.
    # Olcek %25'in altina inerse (risk <$5) anlamsiz boyut sayilir,
    # islem acilmaz.
    size_scale = 1.0
    free_margin = equity * 1.00 - used_margin
    if margin > free_margin:
        size_scale = free_margin / margin if margin > 0 else 0.0
        if size_scale < 0.25:
            log(f"  {symbol}: bos marjin cok az "
                f"(${free_margin:,.0f}), islem acilmadi.")
            return None
        notional *= size_scale
        margin = notional / LEVERAGE
        log(f"  {symbol}: marjin kismi, pozisyon %{size_scale * 100:.0f} "
            f"boyutla aciliyor (notional=${notional:,.0f}).")
    signal_direction = signal["signal"]  # LONG / SHORT
    # Patron karari 2027-01-01: iki sinyal de ters acilir
    # (LONG->SHORT, SHORT->LONG). Acik pozisyonlar etkilenmez.
    direction = ("SHORT" if signal_direction == "LONG" else "LONG") \
        if INVERT_SIGNALS else signal_direction
    # Stop fiyati NET -$20 verecek sekilde: kapanis PnL'i brut -
    # komisyon oldugu icin brut stop komisyon kadar kaydirilir.
    fee = notional * FEE_RATE_ROUNDTRIP
    # Kucultulmus boyutta stop $ hedefi orantili kuculur.
    tp_usd = TP_USD * size_scale if TP_ENABLED else None
    sl_usd = None  # stop yok
    if direction == "LONG":
        sl = entry * (1 - LIQ_PCT)
    else:
        sl = entry * (1 + LIQ_PCT)
    if margin < 0.01 or sl <= 0 or not math.isfinite(sl):
        log(f"  {symbol}: boyut/stop anlamsiz (marjin=${margin:.4f}, "
            f"SL={sl}); islem acilmadi.")
        return None
    if TP_ENABLED:
        tp_pct = (tp_usd + fee) / notional
        tp = entry * (1 + tp_pct) if direction == "LONG" else entry * (1 - tp_pct)
    else:
        tp = None
    qty = notional / entry
    # Kismi kar seviyesi: giris anindaki 1H ATR (sl_dist = 1,5 ATR).
    atr_entry = sl_dist / ATR_MULT
    _mult = 1 if direction == "LONG" else -1
    partial_price = entry + _mult * PARTIAL_ATR * atr_entry
    pos = {
        "symbol": symbol,
        "instId": inst_id,
        "direction": direction,
        "entry": _round_sig(entry),
        "qty": round(qty, 6),
        "notional": round(notional, 2),
        "margin": round(margin, 2),
        "leverage": LEVERAGE,
        "stop_loss": _round_sig(sl),
        "take_profit": _round_sig(tp) if tp is not None else None,
        "opened_at": now_iso(),
        "opened_at_ms": int(time.time() * 1000),
        "current_price": _round_sig(entry),
        "unrealized_pnl": 0.0,
        "unrealized_pnl_pct": 0.0,
        "tp_usd": round(tp_usd, 2) if tp_usd is not None else None,
        "sl_usd": None,
        "liquidation_price": _round_sig(sl),
        "funding_paid": 0.0,
        "funding_periods": 0,
        "size_scale": round(size_scale, 4),
        "atr_entry": _round_sig(atr_entry),
        "partial_price": _round_sig(partial_price),
        "partial_done": False,
        "partial_pnl": 0.0,
        "partial_at": None,
        "partial_atr_source": "giris",
        "orig_notional": round(notional, 2),
        "orig_qty": round(qty, 6),
        "orig_margin": round(margin, 2),
        # Hata olcumu (2026-12-24): bot kendi kendine ogrenmez;
        # giris kosullari ve lehte/aleyhte en uc hareket kaydedilir
        # ki kayip desenleri sonradan olculebilsin. Yeni yasak
        # kurali degil, sadece kayit.
        "entry_adx_4h": signal.get("adx_4h"),
        "entry_volume_ratio": signal.get("volume_ratio"),
        "entry_breakout_dist_atr": (
            round(((entry - signal["breakout_high"]) / atr_entry
                   if signal_direction == "LONG"
                   else (signal["breakout_low"] - entry) / atr_entry), 4)
            if atr_entry > 0 and _finite(signal.get("breakout_high"))
            and _finite(signal.get("breakout_low")) else None),
        "mfe_pct": 0.0,
        "mae_pct": 0.0,
        "mfe_atr": 0.0,
        "mae_atr": 0.0,
        "excursion_since": now_iso(),
    }
    state["open_positions"].append(pos)
    log(f"  ACILDI {symbol} {direction} giris={entry} qty={qty:.4f} "
        f"notional=${notional:,.0f} marjin=${margin:,.0f} LIK={sl:.4g} "
        f"KISMI={partial_price:.4g} (+5 ATR %50)")
    return pos


def partial_close(state: dict, pos: dict) -> float:
    """+5 ATR seviyesinde pozisyonun %50'sini kapat (bir kez).

    Kapanan yari seviye fiyatindan islenir (backtestle ayni);
    komisyon kapanan notional uzerinden kesilir, kalan yarinin
    komisyonu tam kapanista kesilir (toplam yine %0,10).
    Gerceklesen kismi PnL bakiyeye hemen islenir; omurluk sayac
    artmaz (islem henuz kapanmadi), tam kapanis PnL'ine eklenir.
    Donus: gerceklesen kismi PnL."""
    entry = pos["entry"]
    mult = 1 if pos["direction"] == "LONG" else -1
    level = pos["partial_price"]
    closed_notional = pos["notional"] * PARTIAL_FRAC
    gross = (level - entry) / entry * mult * closed_notional
    fee = closed_notional * FEE_RATE_ROUNDTRIP
    pnl = round(gross - fee, 2)
    # Atomik: once hesap, sonra bakiye + pozisyon birlikte guncellenir.
    _new_balance = round(float(state["balance"]) + pnl, 2)
    _daily = state.get("daily_pnl", 0.0)
    if state.get("daily_date") == datetime.now(timezone.utc).date().isoformat():
        _daily = round((_safe_float(_daily, 0.0)) + pnl, 2)
    state["balance"] = _new_balance
    state["daily_pnl"] = _daily
    pos["notional"] = round(pos["notional"] - closed_notional, 2)
    pos["qty"] = round(pos["qty"] * (1 - PARTIAL_FRAC), 6)
    pos["margin"] = round(pos["notional"] / LEVERAGE, 2)
    pos["partial_done"] = True
    pos["partial_pnl"] = pnl
    pos["partial_at"] = now_iso()
    log(f"  KISMI KAR {pos['symbol']} {pos['direction']} seviye={level} "
        f"%{PARTIAL_FRAC * 100:.0f} kapandi PnL=${pnl:,.2f}; "
        f"kalan notional=${pos['notional']:,.2f}")
    return pnl


def close_position(state: dict, pos: dict, exit_price: float, reason: str) -> dict:
    entry = pos["entry"]
    direction_mult = 1 if pos["direction"] == "LONG" else -1
    gross = (exit_price - entry) / entry * direction_mult * pos["notional"]
    fee = pos["notional"] * FEE_RATE_ROUNDTRIP
    funding = _safe_float(pos.get("funding_paid"), 0.0)
    # Kalan yarinin sonucu; likidasyonda kayip kalan marjla sinirli,
    # once alinmis kismi kar bu tavandan etkilenmez.
    rest_pnl = gross - fee - funding
    if reason == "LIKIDASYON":
        rest_pnl = max(rest_pnl, -_safe_float(pos.get("margin"), 0.0))
    partial_pnl = _safe_float(pos.get("partial_pnl"), 0.0) \
        if pos.get("partial_done") else 0.0
    pnl = rest_pnl + partial_pnl
    # Atomik kapanis: once her sey hesaplanir; bakiye en son islenir.
    # Eksik alan/bozuk sayac hata verirse bakiye tekrar tekrar
    # islenmez, pozisyon da yarim kapanmis kalmaz.
    hold_s = max(0, int((time.time() * 1000 - pos["opened_at_ms"]) / 1000))
    trade = {
        "symbol": pos["symbol"],
        "direction": pos["direction"],
        "entry": entry,
        "exit": round(exit_price, 8),
        "qty": _safe_float(pos.get("orig_qty"), pos["qty"]),
        "notional": _safe_float(pos.get("orig_notional"), pos["notional"]),
        "leverage": pos.get("leverage", LEVERAGE),
        "pnl": round(pnl, 2),
        "pnl_pct": round(pnl / _safe_float(pos.get("orig_margin"), pos["margin"]) * 100, 2) if _safe_float(pos.get("orig_margin"), pos["margin"]) else 0.0,
        "reason": reason,
        "opened_at": pos.get("opened_at") or now_iso(),
        "closed_at": now_iso(),
        "closed_at_ms": int(time.time() * 1000),
        "hold_seconds": hold_s,
        "funding_paid": round(funding, 2),
        "partial_done": bool(pos.get("partial_done")),
        "partial_price": pos.get("partial_price"),
        "partial_pnl": round(partial_pnl, 2),
        "partial_at": pos.get("partial_at"),
        "atr_entry": pos.get("atr_entry"),
        "entry_adx_4h": pos.get("entry_adx_4h"),
        "entry_volume_ratio": pos.get("entry_volume_ratio"),
        "entry_breakout_dist_atr": pos.get("entry_breakout_dist_atr"),
        "mfe_pct": pos.get("mfe_pct"),
        "mae_pct": pos.get("mae_pct"),
        "mfe_atr": pos.get("mfe_atr"),
        "mae_atr": pos.get("mae_atr"),
    }
    lt = state.get("lifetime") if isinstance(state.get("lifetime"), dict) else {}
    _lt_new = {
        "total_trades": _safe_int(lt.get("total_trades")) + 1,
        "winning_trades": _safe_int(lt.get("winning_trades")) + (1 if pnl > 0 else 0),
        "losing_trades": _safe_int(lt.get("losing_trades")) + (0 if pnl > 0 else 1),
        "long_trades": _safe_int(lt.get("long_trades")) + (1 if pos["direction"] == "LONG" else 0),
        "short_trades": _safe_int(lt.get("short_trades")) + (0 if pos["direction"] == "LONG" else 1),
        "realized_pnl": round((_safe_float(lt.get("realized_pnl"), 0.0)) + pnl, 2),
    }
    # Kismi kar bakiyeye/gunluk PnL'e partial_close aninda islendi;
    # burada yalnizca kalan yarinin sonucu eklenir (cift sayim yok).
    # Omurluk realized_pnl ise toplam PnL'i bir kez alir (yukarida).
    _new_balance = round(float(state["balance"]) + rest_pnl, 2)
    _daily = state.get("daily_pnl", 0.0)
    if state.get("daily_date") == datetime.now(timezone.utc).date().isoformat():
        _daily = round((_safe_float(_daily, 0.0)) + rest_pnl, 2)
    # Buradan sonra hata verebilecek hesap yok; hepsi birlikte uygulanir.
    state["balance"] = _new_balance
    state["lifetime"] = _lt_new
    state["daily_pnl"] = _daily
    state["recent_trades"].insert(0, trade)
    state["recent_trades"] = state["recent_trades"][:50]
    # Tam gecmis: son 2000 kapanis saklanir (ileri test analizi icin).
    history = state.setdefault("trades_history", [])
    history.insert(0, trade)
    state["trades_history"] = history[:2000]
    state["open_positions"] = [p for p in state["open_positions"] if p is not pos]
    log(f"  KAPANDI {pos['symbol']} {pos['direction']} cikis={exit_price} "
        f"PnL=${pnl:,.2f} ({reason}, {hold_s}s)")
    return trade


def manage_open_positions(state: dict, price_by_inst: dict[str, dict]) -> None:
    """Acik pozisyonlari likidasyon, kismi kar ve max sure (60 saat)
    ile kontrol et. (STOP/tam TP yok; +5 ATR'de %50 kismi kar,
    Patron karari 2026-12-24. TP_ENABLED=False iken eski
    pozisyonlardaki take_profit degeri korunur ama tetiklemez.)
    Kontrol edilen pozisyon sayisi + kapanis nedenleri state['close_manager']
    alanina yazilir; paneldeki close_position modulu bu gercek veriden
    beslenir (sahte oy yok)."""
    checked = 0
    closed = 0
    partials = 0
    price_missing_run = 0
    reasons: dict[str, int] = {}
    for pos in list(state["open_positions"]):
        info = price_by_inst.get(pos["instId"])
        if not info:
            # Fiyat yoksa pozisyon bu tur kontrol edilemez; sessizce
            # atlama yerine sayac + son zaman state'e yazilir, loglanir.
            price_missing_run += 1
            pm = state.setdefault("price_missing", {"count": 0})
            pm["count"] = _safe_int(pm.get("count")) + 1
            pm["last_at"] = now_iso()
            pm["last_symbol"] = pos.get("symbol")
            _age_min = (time.time() * 1000 - pos["opened_at_ms"]) / 60_000
            if _age_min >= MAX_HOLD_MINUTES:
                # Fiyat yokken kapanis fiyati uydurulmaz; ama 60 saat
                # asimi gorunur isaretlenir (panel uyarisi + log).
                pos["overdue_no_price"] = True
                log(f"  {pos.get('symbol')}: 60 saat doldu ama fiyat yok; "
                    f"pozisyon fiyat gelince ilk turda kapanacak.")
            log(f"  {pos.get('symbol')}: fiyat yok, pozisyon bu tur "
                f"kontrol edilemedi (toplam {pm['count']}).")
            continue
        checked += 1
        # Eski (stoplu) pozisyonlari likidasyon modeline tasi.
        if not _finite(pos.get("liquidation_price")):
            _liq = pos["entry"] * (1 - LIQ_PCT) if pos["direction"] == "LONG" else pos["entry"] * (1 + LIQ_PCT)
            pos["liquidation_price"] = _round_sig(_liq)
            pos["stop_loss"] = pos["liquidation_price"]
            pos.setdefault("funding_paid", 0.0)
            pos.setdefault("funding_periods", 0)
        # Funding: 8 saatte bir %0,01 aleyhe tahakkuk.
        _age_min_f = (time.time() * 1000 - pos["opened_at_ms"]) / 60_000
        _due = int(_age_min_f // FUNDING_INTERVAL_MIN)
        _done = _safe_int(pos.get("funding_periods"))
        if _due > _done:
            pos["funding_paid"] = round(_safe_float(pos.get("funding_paid"), 0.0) + (_due - _done) * pos["notional"] * FUNDING_RATE_8H, 4)
            pos["funding_periods"] = _due

        def _close(p, exit_price, reason):
            nonlocal closed
            close_position(state, p, exit_price, reason)
            closed += 1
            reasons[reason] = reasons.get(reason, 0) + 1

        last = info["last"]
        high = info["high"]
        low = info["low"]
        pos.pop("overdue_no_price", None)
        pos["current_price"] = _round_sig(last)
        mult = 1 if pos["direction"] == "LONG" else -1
        # Kapanista kesilecek komisyon dusulur; equity iyimser gorunmesin.
        pos["unrealized_pnl"] = round(
            (last - pos["entry"]) / pos["entry"] * mult * pos["notional"]
            - pos["notional"] * FEE_RATE_ROUNDTRIP
            - _safe_float(pos.get("funding_paid"), 0.0), 2)
        pos["unrealized_pnl_pct"] = round(pos["unrealized_pnl"] / pos["margin"] * 100, 2) if pos["margin"] else 0.0
        # MFE/MAE: acikken gorulen en lehte / en aleyhte hareket
        # (1m mum uclari + anlik fiyat). Sadece olcum kaydi; cikis
        # kararini degistirmez.
        if pos["direction"] == "LONG":
            _fav = (high - pos["entry"]) / pos["entry"] * 100
            _adv = (pos["entry"] - low) / pos["entry"] * 100
        else:
            _fav = (pos["entry"] - low) / pos["entry"] * 100
            _adv = (high - pos["entry"]) / pos["entry"] * 100
        pos["mfe_pct"] = round(max(_safe_float(pos.get("mfe_pct"), 0.0), _fav), 4)
        pos["mae_pct"] = round(max(_safe_float(pos.get("mae_pct"), 0.0), _adv), 4)
        _atr_e = _safe_float(pos.get("atr_entry"), 0.0)
        if _atr_e and _atr_e > 0:
            pos["mfe_atr"] = round(pos["mfe_pct"] / 100 * pos["entry"] / _atr_e, 4)
            pos["mae_atr"] = round(pos["mae_pct"] / 100 * pos["entry"] / _atr_e, 4)

        # Likidasyon + kismi kar — 1m mumlar kronolojik islenir.
        # Ayni mumda ikisi de dokunulmussa muhafazakar likidasyon
        # onceligi (backtestte de likidasyon once kontrol edilir).
        # Kismi kar dokunusu pozisyonu kapatmaz: yari kapanir,
        # sonraki mumlarda kalan yari likidasyon icin izlenmeye
        # devam eder. TP_ENABLED=False ise eski TP hic kontrol edilmez.
        _hit = None
        _tp_price = pos.get("take_profit")
        _tp_on = TP_ENABLED and _tp_price is not None
        _partial_price = pos.get("partial_price") \
            if not pos.get("partial_done") else None
        if not _finite(_partial_price):
            _partial_price = None
        for _c in info.get("candles") or []:
            if pos["direction"] == "LONG":
                _sl = _c["low"] <= pos["stop_loss"]
                _tp = _tp_on and _c["high"] >= _tp_price
                _pp = _partial_price is not None and _c["high"] >= _partial_price
            else:
                _sl = _c["high"] >= pos["stop_loss"]
                _tp = _tp_on and _c["low"] <= _tp_price
                _pp = _partial_price is not None and _c["low"] <= _partial_price
            if _sl and (_tp or _pp):
                log(f"  {pos.get('symbol')}: ayni 1m mumda likidasyon + "
                    f"lehte seviye dokunusu; muhafazakar likidasyon onceligi.")
                _hit = "LIKIDASYON"
                break
            if _sl:
                _hit = "LIKIDASYON"
                break
            if _tp:
                _hit = "TAKE-PROFIT"
                break
            if _pp:
                partial_close(state, pos)
                partials += 1
                _partial_price = None
                # Kalan yari icin gerceklesmemis PnL'i tazele.
                pos["unrealized_pnl"] = round(
                    (last - pos["entry"]) / pos["entry"] * mult * pos["notional"]
                    - pos["notional"] * FEE_RATE_ROUNDTRIP
                    - _safe_float(pos.get("funding_paid"), 0.0), 2)
                pos["unrealized_pnl_pct"] = round(
                    pos["unrealized_pnl"] / pos["margin"] * 100, 2) \
                    if pos["margin"] else 0.0
        if _hit is None:
            # Mumlarda dokunus yoksa ticker araligiyla bak (anlik fiyat
            # seviyeyi gectiyse); sira bilinmedigi icin likidasyon
            # yine once gelir. Kismi kar bu tur alindiysa
            # _partial_price None oldugundan tekrar tetiklenmez.
            if pos["direction"] == "LONG":
                if low <= pos["stop_loss"]:
                    _hit = "LIKIDASYON"
                elif _tp_on and high >= _tp_price:
                    _hit = "TAKE-PROFIT"
                elif _partial_price is not None and high >= _partial_price:
                    partial_close(state, pos)
                    partials += 1
            else:
                if high >= pos["stop_loss"]:
                    _hit = "LIKIDASYON"
                elif _tp_on and low <= _tp_price:
                    _hit = "TAKE-PROFIT"
                elif _partial_price is not None and low <= _partial_price:
                    partial_close(state, pos)
                    partials += 1
        if _hit == "LIKIDASYON":
            _close(pos, pos["stop_loss"], "LIKIDASYON")
            continue
        if _hit == "TAKE-PROFIT":
            _close(pos, _tp_price, "TAKE-PROFIT")
            continue
        # Max tutma suresi: kismi kar bu tur alindiysa bile kalan
        # yari 60 saat dolmussa ayni turda kapanir (backtest sirasi).
        age_min = (time.time() * 1000 - pos["opened_at_ms"]) / 60_000
        if age_min >= MAX_HOLD_MINUTES:
            _close(pos, last, "MAX SURE (60sa)")

    # Kapanis yoneticisi bu tur calisti: gercek sayilari kaydet.
    state["close_manager"] = {"checked": checked, "closed": closed,
                              "partials": partials,
                              "price_missing": price_missing_run,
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
    u["top_n"] = UNIVERSE_TOP_N
    u["non_crypto_blocked"] = len([c for c in coins
                                   if c["instId"] in NON_CRYPTO_BLOCKLIST
                                   or (c.get("inst_category")
                                       and c["inst_category"] != "1")])
    u["tradable_min_vol_usdt_24h"] = TRADABLE_MIN_VOL_USDT_24H
    u["last_refresh"] = now_iso()
    n_batches = math.ceil(len(tradable) / max(BATCH_SIZE, 1)) if tradable else 0
    u["total_batches"] = n_batches
    # full_sweep_minutes_est run_cycle'da olculen gercek tarama
    # suresidir; burada kaba tahminle ezilmez. Henuz olcum yoksa
    # (ilk tur) grup sayisina dayali kaba tahmin yazilir.
    if n_batches and not u.get("full_sweep_minutes_est"):
        u["full_sweep_minutes_est"] = round(n_batches * LOOP_INTERVAL / 60, 1)
    log(f"Evren yenilendi: {len(coins)} USDT-SWAP ({len(live)} live), "
        f"likit/isleme uygun: {len(tradable)} (butun kripto coinler), "
        f"bloklanan kripto-disi: {u['non_crypto_blocked']}, izleme: {len(watchlist)}, "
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
            "breakout_high": s.get("breakout_high"),
            "breakout_low": s.get("breakout_low"),
            "trend_4h": s.get("trend_4h"),
            "adx_4h": s.get("adx_4h"),
            "atr": s.get("atr"),
            "volume_ratio": s.get("volume_ratio"),
            "ema9": s.get("ema9"),
            "ema21": s.get("ema21"),
            "momentum_pct": s.get("momentum_pct"),
            "rsi": s.get("rsi"),
            "macd": s.get("macd"),
            "trend_1h": s.get("trend_1h"),
            "direction": s.get("direction", "-"),
            "signal": s.get("signal", "IZLEME" if not c["liquid"] else "HENÜZ_TARANMADI"),
            "filtered": bool(s.get("filtered")),
            "filter_reason": s.get("filter_reason"),
            "stale": bool(s.get("stale") or s.get("taranamadi")),
            "scanned_at": s.get("scanned_at"),
        })
    return out


def fetch_open_position_prices(state: dict) -> dict[str, dict]:
    """Acik pozisyonlarin anlik fiyatini + 1m high/low araligini cek.

    Evren taramasindan bagimsizdir: evren cekimi basarisiz olsa bile
    likidasyon/kismi kar/60sa kontrolu bu fiyatlarla yapilir. Fiyati alinamayan
    pozisyon price_by_inst'a girmez; manage_open_positions sayacla
    kaydeder (price_missing)."""
    price_by_inst: dict[str, dict] = {}
    open_ids = list(dict.fromkeys(p["instId"] for p in state["open_positions"]))
    for inst_id in open_ids:
        ticker = None
        for _attempt in range(3):
            try:
                ticker = fetch_ticker(inst_id)
                break
            except Exception as e:  # noqa: BLE001
                log(f"  Pozisyon fiyati deneme {_attempt + 1}/3 basarisiz {inst_id}: {e}")
                time.sleep(1.0)
        try:
            if ticker is None:
                raise RuntimeError("ticker 3 denemede de alinamadi")
            # SL dokunusu icin 1m mum araligi pozisyon yasina gore
            # olceklenir: sadece son 20 dk bakilirsa cron gecikmesinde
            # (GitHub cron'u 10-20 dk gecikebiliyor) aradaki dokunuslar
            # kaciyordu. Limit = pozisyon yasi + 30 dk tampon, en az 20,
            # en cok 300 (OKX /market/candles ust siniri). Pozisyon
            # oncesi mumlar asagidaki post_entry filtresine takilir,
            # genis aralik yanlis kapanmaya yol acmaz.
            opened_ms = min(int(p.get("opened_at_ms", 0))
                            for p in state["open_positions"] if p["instId"] == inst_id)
            age_min = max(0.0, (time.time() * 1000 - opened_ms) / 60_000)
            candle_limit = min(300, max(20, int(age_min) + 30))
            candles = fetch_candles(inst_id, limit=candle_limit, bar="1m")
            # Yalnizca pozisyon acildiktan sonra baslayan 1m mumlari SL kontrolune kat.
            # Mumun bir kismi pozisyon oncesine aitse eski high/low ile yanlis kapanma olmasin.
            post_entry = [c for c in candles if c["ts"] >= opened_ms]
            # Acilis dakikasindaki mum: mum acilis oncesi fiyatlari da
            # icerebilir; high/low ile yanlis kapanis olmasin diye bu
            # kismi mumda yalnizca kapanis degeri degerlendirilir.
            # Boylece acilis sonrasi ayni dakikadaki dokunus kacmaz.
            partial = [c for c in candles
                       if c["ts"] < opened_ms < c["ts"] + 60_000]
            seq = ([{"ts": c["ts"], "high": c["close"], "low": c["close"]}
                    for c in partial]
                   + [{"ts": c["ts"], "high": c["high"], "low": c["low"]}
                      for c in post_entry])
            # Uzun kesinti boslugu (2026-12-24): pozisyon 270 dk'dan
            # eskiyse 300x1m penceresi acilisa yetmez; daha eski
            # likidasyon/kismi kar dokunuslari 15m mumlarla doldurulur
            # (300x15m = 75 saat > 60 saat max tutma). Sadece 1m
            # penceresinden once biten 15m mumlar eklenir (cakisma yok);
            # acilisi iceren 15m mumda yalniz kapanis degerlendirilir
            # (acilis oncesi high/low yanlis tetik yapmasin). 15m
            # cekimi patlarsa 1m ile devam edilir, pozisyon kor kalmaz.
            if age_min > 270:
                try:
                    first_1m_ts = min([c["ts"] for c in candles],
                                      default=None)
                    for c in fetch_candles(inst_id, limit=300, bar="15m"):
                        if first_1m_ts is not None and c["ts"] + 900_000 > first_1m_ts:
                            continue
                        if c["ts"] >= opened_ms:
                            seq.append({"ts": c["ts"], "high": c["high"],
                                        "low": c["low"]})
                        elif c["ts"] < opened_ms < c["ts"] + 900_000:
                            seq.append({"ts": c["ts"], "high": c["close"],
                                        "low": c["close"]})
                except Exception as e:  # noqa: BLE001
                    log(f"  {inst_id}: 15m bosluk doldurma alinamadi ({e}); "
                        f"1m penceresiyle devam.")
            seq.sort(key=lambda c: c["ts"])
            high = max([ticker["last"]] + [c["high"] for c in seq])
            low = min([ticker["last"]] + [c["low"] for c in seq])
            price_by_inst[inst_id] = {"last": ticker["last"], "high": high,
                                      "low": low, "candles": seq}
            time.sleep(0.10)
        except Exception as e:  # noqa: BLE001
            if ticker is not None:
                # Mum cekimi patlasa bile ticker ile likidasyon/60sa kontrolu
                # yapilir; pozisyon tamamen kor kalmaz.
                log(f"  {inst_id}: mum alinamadi ({e}); ticker fiyatiyla "
                    f"kontrol edilecek.")
                price_by_inst[inst_id] = {"last": ticker["last"],
                                          "high": ticker["last"],
                                          "low": ticker["last"],
                                          "candles": []}
            else:
                log(f"  Pozisyon fiyati alinamadi {inst_id}: {e}")

    return price_by_inst


def manage_positions_only(state: dict) -> None:
    """Evren cekilemediginde: sadece acik pozisyonlari yonet.

    Yeni giris acilmaz, tarama yapilmaz; likidasyon/kismi kar/60sa,
    istatistik ve equity gecmisi guncellenir. State kaydini cagiran
    yapar."""
    check_daily_reset(state)
    price_by_inst = fetch_open_position_prices(state)
    manage_open_positions(state, price_by_inst)
    recalc_stats(state)
    _eh = state.get("equity_history") or []
    _eh.append({"t": now_iso(), "equity": state.get("equity", START_BALANCE)})
    state["equity_history"] = _eh[-500:]
    daily_start = state.get("daily_start_equity", START_BALANCE)
    state["daily_pnl"] = round(state.get("equity", START_BALANCE) - daily_start, 2)
    log(f"Evren yok: sadece pozisyon yonetimi yapildi "
        f"(acik: {len(state['open_positions'])}, equity: ${state['equity']:,.2f})")


def _mark_unscanned(state: dict, symbol: str, open_ids: list,
                    why: str) -> None:
    """Taranamayan coinin eski sinyali panelde guncel gorunmesin:
    kayit BEKLE + taranamadi olarak isaretlenir. Acik pozisyon
    coinlerinin kaydi korunur (dokunulmaz)."""
    rec = state.get("signals", {}).get(symbol)
    if rec is None:
        return
    if any(p["symbol"] == symbol for p in state.get("open_positions", [])):
        return
    rec["signal"] = "BEKLE"
    rec["taranamadi"] = True
    rec["stale"] = True
    rec["filtered"] = True
    rec["filter_reason"] = f"TARANAMADI: {why}"


def run_cycle(state: dict, coins: list[dict], scan_batches: int = 1) -> list[dict]:
    """Bir dongu: acik pozisyonlari kontrol et + siradaki grup(lar)i tara."""
    check_daily_reset(state)
    tradable = [c for c in coins if c["liquid"]]

    # 1) Acik pozisyonlarin fiyatini her kosulda cek; tradable bos olsa da yonet.
    price_by_inst = fetch_open_position_prices(state)
    open_ids = list(dict.fromkeys(p["instId"] for p in state["open_positions"]))

    # 1b) Pozisyon yonetimi taramadan ONCE: SL kontrolu, fiyatlar
    # cekildikten dakikalar sonra bayat veriyle yapilmasin.
    manage_open_positions(state, price_by_inst)

    # Gunluk kapilar (BTC 1D ADX + ATR ortanca): 30 dakikada bir tazele.
    gates = state.get("gates") if isinstance(state.get("gates"), dict) else {}
    try:
        _last = gates.get("updated_at")
        _age_min = 9999
        if _last:
            try:
                _dt = datetime.fromisoformat(str(_last).replace("Z", "+00:00"))
                if _dt.tzinfo is None:
                    _dt = _dt.replace(tzinfo=timezone.utc)
                _age_min = (datetime.now(timezone.utc) - _dt).total_seconds() / 60
            except (TypeError, ValueError):
                _age_min = 9999  # bozuk damga: tazele, donma
            if _age_min < 0:
                _age_min = 9999  # gelecek damga: tazele, donma
        if ((_age_min > 30)
                or (gates.get("vol_gate_factor") != VOL_GATE_FACTOR)
                or (gates.get("gates_enabled") != GATES_ENABLED)
                or ((not gates.get("open"))
                    and (gates.get("updated_at") is None))):
            gates = fetch_daily_gates()
            state["gates"] = gates
            log(f"Kapilar: BTC 1D ADX={gates.get('adx')} ATR={gates.get('atr')} "
                f"ortanca={gates.get('atr_median')} -> {'ACIK' if gates.get('open') else 'KAPALI'} "
                f"({gates.get('reason')})")
    except Exception as e:  # noqa: BLE001
        # Bayat kapı verisiyle islem acma: mevcut deger 26 saatten
        # eskiyse (veya zaman damgasi yoksa) kapilar kapali sayilir
        # (guvenli mod); taze ise onceki deger kullanilir.
        _gate_age_min = None
        _g_last = gates.get("updated_at")
        if _g_last:
            try:
                _gdt = datetime.fromisoformat(str(_g_last).replace("Z", "+00:00"))
                if _gdt.tzinfo is None:
                    _gdt = _gdt.replace(tzinfo=timezone.utc)
                _gate_age_min = (datetime.now(timezone.utc) - _gdt).total_seconds() / 60
                if _gate_age_min < 0:
                    _gate_age_min = None
            except Exception:  # noqa: BLE001
                _gate_age_min = None
        if _gate_age_min is None or _gate_age_min > 26 * 60:
            log(f"Kapilar alinamadi: {e}; onceki deger bayat/yok "
                f"(yas: {_gate_age_min} dk), kapilar KAPALI (guvenli mod).")
            gates = {**gates, "open": False, "adx_open": False,
                     "vol_open": False, "stale": True,
                     "reason": "kapi verisi bayat/alınamadi, guvenli mod"}
        else:
            log(f"Kapilar alinamadi: {e} (onceki deger kullaniliyor, "
                f"yas: {_gate_age_min:.0f} dk)")
    gates_open = True if not GATES_ENABLED else bool(gates.get("open", False))

    # 2) Siradaki grup(lar)i tara
    u = state["universe"]
    total_batches = u.get("total_batches") or math.ceil(len(tradable) / BATCH_SIZE)
    scanned: list[str] = []
    scanned_inst: dict[str, str] = {}
    _scan_t0 = time.time()
    new_signals = 0
    for _ in range(max(scan_batches, 1) if total_batches else 0):
        batch_idx = _safe_int(u.get("batch_index")) % total_batches
        batch = tradable[batch_idx * BATCH_SIZE:(batch_idx + 1) * BATCH_SIZE]
        log(f"Tarama grubu {batch_idx + 1}/{total_batches} ({len(batch)} coin): "
            + ", ".join(c["symbol"] for c in batch[:8])
            + ("..." if len(batch) > 8 else ""))
        def _scan_coin(coin: dict):
            candles = fetch_candles(coin["instId"], bar=BAR)
            candles_4h = fetch_candles(coin["instId"], bar=BAR_4H)
            try:
                candles_15m = fetch_candles(coin["instId"], bar="15m", limit=60)
            except Exception:  # noqa: BLE001 - 15m hatasi coini taranamadi yapmaz
                candles_15m = []
            info = analyse(candles, candles_4h, candles_15m)
            return coin, candles, info

        # Tum evren paralel taranir (12 isci; candles throttle OKX
        # limitini korur). Seri tarama 300+ coinde turu cok uzatiyordu.
        with ThreadPoolExecutor(max_workers=12) as ex:
            futures = {ex.submit(_scan_coin, coin): coin for coin in batch}
            for fut in futures:
                coin = futures[fut]
                try:
                    coin, candles, info = fut.result()
                except Exception as e:  # noqa: BLE001
                    log(f"  {coin['symbol']} taranamadi: {e}")
                    _mark_unscanned(state, coin["symbol"], open_ids, str(e))
                    continue
                if info is None:
                    _mark_unscanned(state, coin["symbol"], open_ids,
                                    "analiz verisi yok")
                    continue
                # Not: tarama fiyatlari price_by_inst'a yazilmaz; pozisyon
                # yonetimi taramadan once fetch_open_position_prices ile
                # yapilir, bu veri kullanilmiyordu (olu kod kaldirildi).
                state["signals"][coin["symbol"]] = {
                    **info,
                    "instId": coin["instId"],
                    "vol_usdt_24h": coin["vol_usdt_24h"],
                    "scanned_at": now_iso(),
                }
                scanned.append(coin["symbol"])
                scanned_inst[coin["symbol"]] = coin["instId"]
                new_signals += 1
        u["batch_index"] = (batch_idx + 1) % total_batches
        if u["batch_index"] == 0:
            u["last_full_sweep_at"] = now_iso()
    # --- Ek modul verileri: sadece bu tur taranan coinler, PARALEL ---
    # Seri cekim tam taramayi 15 dakikanin ustune cikariyordu;
    # 8 paralel isciyle ayni veri saniyeler icinde cekilir.
    # Sinyal / SL / pozisyon mantigina dokunulmaz; hata veren
    # alan None kalir (ilgili modul BEKLIYOR gorunur).
    if scanned:
        # Ek veriler (rubik vb.) tum evrene cekilirse 429 + sure patlar;
        # sadece hacimde ilk 30 + acik pozisyon + LONG/SHORT sinyal
        # veren coinler icin cekilir (panel modulleri bunlardan beslenir).
        extra_syms = list(dict.fromkeys(
            scanned[:30]
            + [p["symbol"] for p in state["open_positions"]
               if p["symbol"] in scanned_inst]
            + [s for s in scanned
               if state["signals"].get(s, {}).get("signal") in ("LONG", "SHORT")]
        ))

        def _extra(sym: str) -> tuple[str, dict]:
            try:
                return sym, fetch_extra(scanned_inst[sym])
            except Exception:  # noqa: BLE001
                return sym, {}

        with ThreadPoolExecutor(max_workers=8) as ex:
            for sym, extra in ex.map(_extra, extra_syms):
                if extra:
                    state["signals"].setdefault(sym, {}).update(extra)
    # Bayat sinyal temizligi: state["signals"] evrenden dusmus coinleri
    # tutmaya devam ederse panel modul oylari bayat kayitlardan
    # hesaplanir. Her turda sinyaller tum kripto evreni (tradable) +
    # acik pozisyon sembolleriyle sinirlanir. Acik pozisyon
    # sembollerinin kaydi korunur (panelde pozisyon coinleri
    # gorunmeye devam etsin diye).
    # Patron tasarimi: taranan butun coinlerin sinyali state'de kalir
    # (panelde tarama sayisi ve modul oylari gercek evreni gostersin).
    keep_syms = {c["symbol"] for c in tradable}
    keep_syms |= {p["symbol"] for p in state["open_positions"]}
    state["signals"] = {s: v for s, v in state.get("signals", {}).items()
                        if s in keep_syms}
    # Giris kaydi budama: 2 saatten eski mum zaten yas sinirina
    # takilir; kaydi tutmaya gerek yok, state sismesin.
    entered = state.setdefault("entered_candles", {})
    cutoff_ms = int(time.time() * 1000) - 2 * CANDLE_1H_MS
    def _ts_ok(ts):
        try:
            return int(ts or 0) >= cutoff_ms
        except (TypeError, ValueError, OverflowError):
            return False
    state["entered_candles"] = {s: ts for s, ts in entered.items()
                                if _ts_ok(ts)}
    u["scanned_this_cycle"] = scanned
    u["scanned_coins"] = len(scanned)
    if scanned:
        # Olculen tarama suresi (tahmin yerine gercek deger). Bu tur
        # scan_batches grup tarandi; tam tarama suresi grup sayisiyla
        # olceklenir (tek grupta olculen degerin aynisi).
        _groups = max(min(scan_batches, total_batches), 1) if total_batches else 1
        u["full_sweep_minutes_est"] = round(
            (time.time() - _scan_t0) / 60 * (total_batches / _groups), 1)

    # 3) Pozisyonlar yukarida (1b) yonetildi.
    # 4) Yeni islem ac (sadece bu dongude taranan sinyal veren coinlerden)
    #    Gunluk zarar limiti YOK (Patron karari 2026-12-08): bot zararda da
    #    olsa durmadan calisir, yeni islem acmaya devam eder.
    state["daily_loss_limit_hit"] = False
    gate_blocked = 0
    # Boyutlandirma bayat equity ile yapilmasin: bu tur kapananlar
    # bakiyeye islendi, girislerden once equity tazelenir.
    recalc_stats(state)

    def _mark_limit_full(syms, why):
        # Limit dolunca kalan LONG/SHORT sinyaller panelde aktif sinyal
        # gorunmesin; filtered + neden ile isaretlenir.
        for _s in syms:
            _sig = state["signals"].get(_s, {})
            if _sig.get("signal") in ("LONG", "SHORT") and not any(
                    p["symbol"] == _s for p in state["open_positions"]):
                _sig["filtered"] = True
                _sig["filter_reason"] = f"LİMİT DOLU: {why}"

    if len(state["open_positions"]) < MAX_OPEN_POSITIONS:
        opened = 0
        for _idx, sym in enumerate(scanned):
            if len(state["open_positions"]) >= MAX_OPEN_POSITIONS or opened >= MAX_ENTRIES_PER_RUN:
                _mark_limit_full(
                    scanned[_idx:],
                    f"tur basina {MAX_ENTRIES_PER_RUN} giris / "
                    f"max {MAX_OPEN_POSITIONS} pozisyon")
                break
            sig = state["signals"].get(sym, {})
            if sig.get("signal") not in ("LONG", "SHORT"):
                continue
            if any(p["symbol"] == sym for p in state["open_positions"]):
                continue
            # Giris tazeligi: sinyal mumu kapanisindan 25 dk gectiyse
            # veya bu mumla zaten girildiyse girme (ayni sinyalden
            # tekrar giris / gec giris engeli).
            guard_ok, guard_why = entry_guard(state, sym, sig)
            if not guard_ok:
                sig["filtered"] = True
                sig["filter_reason"] = f"GIRIS TAZELIGI: {guard_why}"
                log(f"  {sym} {sig['signal']} engellendi: {guard_why}")
                continue
            # Gunluk kapilar — sadece yeni islem acarken. Kapi kapaliysa
            # sinyal engellenir (filtered / filter_reason ile isaretlenir);
            # acik pozisyonlar yonetilmeye devam eder.
            if not gates_open:
                why = f"KAPI KAPALI: {gates.get('reason')} (BTC 1D ADX={gates.get('adx')}, ATR={gates.get('atr')} / ortanca={gates.get('atr_median')})"
                sig["filtered"] = True
                sig["filter_reason"] = why
                gate_blocked += 1
                log(f"  {sym} {sig['signal']} engellendi: {why}")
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
                    atr_v = sig.get("atr") or 0
                    if atr_v > 0 and abs(ticker["last"] - sig["price"]) > 0.5 * atr_v:
                        sig["filtered"] = True
                        sig["filter_reason"] = (
                            f"Giris fiyati sinyalden cok saptı "
                            f"({ticker['last']:.4g} vs {sig['price']:.4g}, "
                            f"0.5 ATR={0.5 * atr_v:.4g})")
                        log(f"  {sym} filtrelendi: {sig['filter_reason']}")
                        continue
                    entry_sig = dict(sig)
                    entry_sig["price"] = ticker["last"]
                    if open_position(state, sym, coin["instId"], entry_sig):
                        opened += 1
                        # Bu mumla girildi: pozisyon kapansa bile ayni
                        # 1H sinyalinden ikinci giris yapilmasin.
                        state.setdefault("entered_candles", {})[sym] = int(sig["candle_ts"])
                except Exception as e:  # noqa: BLE001
                    log(f"  {sym}: guncel giris fiyati alinamadi, islem acilmadi: {e}")
        if opened == 0:
            log("  Bu grupta yeni islem sinyali yok (veya zaten acik).")
    else:
        log(f"  Max acik pozisyon ({MAX_OPEN_POSITIONS}) dolu.")
        _mark_limit_full(scanned, f"max {MAX_OPEN_POSITIONS} pozisyon")
    # Kapi sayaci (gercek sayilar; state_g20v.json'da seffaf tutulur)
    state["gates_blocked"] = {"gate_blocked": gate_blocked, "updated_at": now_iso()}
    state["gates"] = gates

    recalc_stats(state)
    # Equity gecmisi (panel grafigi icin, son 500 tur)
    _eh = state.get("equity_history") or []
    _eh.append({"t": now_iso(), "equity": state.get("equity", START_BALANCE)})
    state["equity_history"] = _eh[-500:]
    # gunluk PnL: equity bazli (gerceklesen + gerceklesmemis), gun basina gore
    # (sadece bilgi icin tutulur, limit yok — yeni islem acmayi durdurmaz)
    daily_start = state.get("daily_start_equity", START_BALANCE)
    state["daily_pnl"] = round(state.get("equity", START_BALANCE) - daily_start, 2)
    # feed satiri
    feed_items = []
    for sym in scanned[:6]:
        s = state["signals"].get(sym, {})
        _fp = s.get("price") or 0
        _fp_s = f"{_fp:,.2f}" if _finite(_fp) and _fp >= 100 else f"{_fp:.4g}"
        feed_items.append(f"{sym} {s.get('signal', '-')} @ {_fp_s} "
                          f"4H {s.get('trend_4h', '-')} ADX {s.get('adx_4h', '-')}")
    if state["open_positions"]:
        feed_items.append(f"ACIK: {len(state['open_positions'])} pozisyon, "
                          f"PnL ${sum(p.get('unrealized_pnl', 0) for p in state['open_positions']):,.2f}")
    state["feed"] = feed_items
    state["market"] = build_market(state, coins)
    return coins


_LOCK_FH = None
_SIG_STATE: dict = {}
_SIG_STATE_PATH: Path | None = None


def _acquire_lock(state_path: Path) -> bool:
    """Cift ornek kilidi: ayni state'e iki surec yazmasin."""
    global _LOCK_FH
    try:
        import fcntl
    except ImportError:
        return True  # fcntl yoksa (Windows) kilitsiz devam
    lock_path = state_path.with_suffix(".lock")
    fh = open(lock_path, "a+")
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fh.close()
        log(f"Baska bir EVIN ornegi calisiyor (kilit: {lock_path}); cikiliyor.")
        return False
    _LOCK_FH = fh  # surec boyunca acik tutulur, kilit boyle korunur
    return True


def _sigterm_handler(signum, frame):  # noqa: ARG001
    log("SIGTERM alindi; state kaydedilip cikiliyor.")
    if _SIG_STATE and _SIG_STATE_PATH is not None:
        try:
            save_state(_SIG_STATE_PATH, _SIG_STATE)
        except Exception as e:  # noqa: BLE001
            log(f"SIGTERM state kaydi basarisiz: {e}")
    raise SystemExit(0)


def main() -> int:
    global BATCH_SIZE
    ap = argparse.ArgumentParser(description="EVİN — OKX paper bot")
    ap.add_argument("--state", default=None, help="state_g20v.json yolu (varsayilan: script yanindaki state_g20v.json)")
    ap.add_argument("--once", action="store_true", help="Tek dongu yap, cik")
    ap.add_argument("--scan-batches", type=int, default=1, help="Tek dongude taranacak grup sayisi (varsayilan 1)")
    ap.add_argument("--interval", type=int, default=LOOP_INTERVAL, help="Dongu arasi saniye (varsayilan 30)")
    ap.add_argument("--batch-size", type=int, default=BATCH_SIZE, help=f"Grup basina coin sayisi (varsayilan {BATCH_SIZE})")
    args = ap.parse_args()

    if args.batch_size < 1:
        ap.error("--batch-size en az 1 olmalidir")
    if args.interval < 1:
        ap.error("--interval en az 1 saniye olmalidir")
    if args.scan_batches < 1:
        ap.error("--scan-batches en az 1 olmalidir")
    BATCH_SIZE = args.batch_size

    script_dir = Path(__file__).resolve().parent
    state_path = Path(args.state) if args.state else script_dir / STATE_FILENAME

    if not _acquire_lock(state_path):
        return 1
    signal.signal(signal.SIGTERM, _sigterm_handler)

    log("EVİN G20V baslatiliyor — PAPER ONLY, gercek para yok, API key yok.")
    log("DİKKAT: state_g20v.json yazar; canli botun state.json'una dokunmaz.")
    state = load_state(state_path)
    global _SIG_STATE, _SIG_STATE_PATH
    _SIG_STATE = state
    _SIG_STATE_PATH = state_path
    log(f"Sanal bakiye: ${state['balance']:,.2f} | Acik pozisyon: {len(state['open_positions'])} "
        f"| Toplam islem: {state.get('total_trades', 0)}")

    universe_ok = True
    try:
        coins = refresh_universe(state)
    except Exception as e:  # noqa: BLE001
        universe_ok = False
        # Evren yok diye acik pozisyonlar yonetimsiz kalmasin:
        # fiyatlari cekip likidasyon/kismi kar/60sa kontrolu yap, kaydet.
        log(f"Evren cekilemedi: {e} — pozisyon yonetimi yine de yapiliyor.")
        coins = []
        try:
            manage_positions_only(state)
        except Exception as e2:  # noqa: BLE001
            log(f"Pozisyon yonetimi de basarisiz: {e2}")
        save_state(state_path, state)
        if args.once:
            # Hata gizlenmesin: pozisyonlar yonetildi ama evren cekilemedi.
            log("Tek dongu (evrensiz) bitti; yeni giris acilmadi. Cikis kodu 1.")
            return 1
    else:
        save_state(state_path, state)

    if args.once:
        try:
            run_cycle(state, coins, scan_batches=args.scan_batches)
        except Exception as e:  # noqa: BLE001
            log(f"Dongu hatasi: {e}")
            save_state(state_path, state)
            return 1
        save_state(state_path, state)
        log(f"Tek dongu bitti. {STATE_FILENAME} yazildi: {state_path}")
        log(f"  Taranan: {len(state['universe']['scanned_this_cycle'])} coin, "
            f"acik: {len(state['open_positions'])}, bakiye: ${state['balance']:,.2f}, "
            f"equity: ${state['equity']:,.2f}")
        return 0

    # 7/24 dongu. Acilis evreni cekilemediyse last_refresh=0: bir sonraki
    # turda hemen tekrar denenir, 60 dakika bos evrenle calisilmaz.
    last_refresh = time.time() if universe_ok else 0.0
    while True:
        try:
            if time.time() - last_refresh > UNIVERSE_REFRESH_MINUTES * 60:
                try:
                    coins = refresh_universe(state)
                    last_refresh = time.time()
                except Exception as e:  # noqa: BLE001
                    last_refresh = 0.0  # sonraki turda tekrar dene
                    log(f"Evren yenilenemedi: {e} — bu tur sadece "
                        f"pozisyon yonetimi yapiliyor.")
                    manage_positions_only(state)
                    save_state(state_path, state)
                    time.sleep(args.interval)
                    continue
            run_cycle(state, coins, scan_batches=1)
            save_state(state_path, state)
        except KeyboardInterrupt:
            log("Durduruluyor (Ctrl+C). state_g20v.json kaydedildi.")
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
