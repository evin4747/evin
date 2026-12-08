# EVİN — OKX Paper Trading Botu

> **PAPER / SANAL — Gerçek para yoktur.**
> Bu bot gerçek para ile işlem yapmaz, API key istemez, gerçek emir göndermez.
> Sadece OKX public API'den market verisi okur ve sanal bakiye ile işlem simüle eder.
> Bu proje yatırım tavsiyesi değildir.

## Ne yapar?

- OKX'teki **tüm USDT perpetual (SWAP)** sembollerini dinamik olarak tarar.
- 24 saatlik USDT hacmine göre sıralar; likit olanlara öncelik verir.
- **5 dakikalık** mumlarda **EMA 9 / EMA 21 + momentum + hacim** onayıyla sinyal üretir.
- Sinyal yukarıysa **LONG**, aşağıysa **SHORT** açar — çift yönlüdür, sadece yükselişte işlem yapmaz.
- Sonuçları `state.json` dosyasına yazar; `index.html` paneli bu dosyayı okuyup gösterir.

## Ayarlar (v2)

| Ayar | Değer |
|---|---|
| Borsa | OKX, public API (key yok) |
| Evren | Tüm USDT-SWAP, dinamik (testte 544 canlı sembol görüldü) |
| Likit eşiği | 24s USDT hacmi ≥ 1.000.000 USDT, durumu `live`, en az 7 gündür listede |
| Zaman dilimi | 5 dakika |
| Strateji | EMA 9/21 kesişimi + momentum (5 mum) + hacim onayı |
| Sanal bakiye | 10.000 USDT |
| İşlem başına risk | %1 |
| Kaldıraç | 5x (max 5x) |
| Stop-loss / Take-profit | %1,0 / %2,0 (2:1) |
| Günlük max zarar | %3 — dolunca o gün yeni işlem açılmaz |
| Max açık pozisyon | 5 (marjin tavanı equity'nin %100'ü; bu ayarlarla bir pozisyon ~$2.000 marjin ister, pratikte 4–5 pozisyon açılır) |
| Max tutma süresi | 120 dakika |
| İşlem ücreti varsayımı | Gidiş-dönüş toplam %0,10 (notional üzerinden) |
| Tarama | Grup başına 20 coin, 30 saniyede bir grup; tam tarama ~6–12 dk (likit sayısına göre) |

### Evren ve kademeli tarama neden böyle?

OKX'te ~544 canlı USDT-SWAP var. Hepsini aynı anda her 5 dakikada çekmek rate limit'e takılır.
Bu yüzden bot:

1. Evreni saatte bir yeniler (`/public/instruments` + `/market/tickers`, sadece 2 istek).
2. Likit coinleri 24s USDT hacmine göre sıralar.
3. Her döngüde (30 sn) sadece **bir grubu (20 coin)** tarar; gruplar sırayla döner.
4. Açık pozisyonların fiyatını her döngüde ayrıca kontrol eder — risk yönetimi grup sırasını beklemez.
5. Düşük hacimli ve yeni listelenmiş coinlere işlem açmaz; onları sadece izleme listesinde gösterir.

Panelde kaç coin tarandığı, kaçının likit kabul edildiği, hangi grupta olunduğu ve tam taramanın kaç dakika sürdüğü görünür.

**USDT hacmi notu:** OKX'te `volCcy24h` baz varlık cinsindendir. Ham `volCcy24h` ile sıralamak SATS/PEPE gibi düşük fiyatlı coinleri yanlışlıkla en üste çıkarır. Bot, USDT karşılığı olarak `last × volCcy24h` kullanır. Bu hesapla testte BTC ~11,1 milyar USDT, ETH ~6,9 milyar USDT, medyan coin ~676 bin USDT çıktı.

## Dosyalar

```
kripto-bot-v2/
├── bot.py        # Motor: evren, tarama, sinyal, sanal pozisyon, state.json yazma
├── index.html    # Koyu temalı panel (state.json okur, 10 sn'de yenilenir)
├── state.json    # Botun ürettiği canlı durum (örnek/test çıktısı)
└── README.md     # Bu dosya
```

## Nasıl çalıştırılır?

Gereken: Python 3.10+ ve `requests` paketi.

```bash
cd ~/workspace/kripto-bot-v2

# 1) Tek seferlik test — evreni çeker, 3 grup (60 coin) tarar, state.json yazar
python3 bot.py --once --scan-batches 3

# 2) Sürekli çalıştırma (7/24 gibi) — 30 sn'de bir grup tarar
python3 bot.py

# İsteğe bağlı:
python3 bot.py --interval 30 --batch-size 20
python3 bot.py --once --scan-batches 1   # sadece 1 grup (20 coin)
```

### Paneli açma

`index.html` dosyası `state.json`'u `fetch` ile okur. `file://` ile açınca bazı tarayıcılar bunu engeller, o yüzden bir sunucudan açın:

```bash
cd ~/workspace/kripto-bot-v2
python3 -m http.server 8000
# Tarayıcıda: http://localhost:8000/
```

Panel 10 saniyede bir yenilenir. Bot çalışmıyorsa panel eski `state.json`'u gösterir; "Son güncelleme" saatine bakın.

## Nasıl durdurulur?

- Sürekli çalışan botta terminalde **Ctrl+C** yapın. Bot kapanmadan önce `state.json`'u kaydeder.
- Paneli kapatmak için tarayıcı sekmesini kapatmanız yeterli.

## state.json içinde ne var?

- `balance` / `equity` / `total_pnl` / `total_pnl_pct`
- `win_rate`, `total_trades`, `winning_trades`, `losing_trades`
- `long_trades` / `short_trades` / `both_directions_pct`
- `trades_per_hour`, `avg_hold_seconds`
- `daily_pnl`, `daily_loss_limit_hit`, `daily_start_equity`
- `open_positions[]` — yön, giriş, miktar, marjin, kaldıraç, SL/TP, gerçekleşmemiş PnL
- `recent_trades[]` — kapanan işlemler, trade tape (en yeni en başta, max 50)
- `signals{}` — taranan coin başına EMA, momentum, hacim, sinyal, gerekçe
- `market[]` — tüm evren: fiyat, 24s USDT hacim, likit mi, sinyal
- `universe{}` — toplam / canlı / likit / izleme sayıları, grup bilgisi, son yenileme
- `risk{}` — risk ayarları
- `feed[]` — üstteki canlı feed satırı için metinler

## Test sonucu (2026-12-08, bu makinede)

- `python3 -m py_compile bot.py` — **OK**, sözdizimi hatası yok.
- OKX public endpoint testi — **OK**:
  - `GET /api/v5/market/candles?instId=BTC-USDT-SWAP&bar=5m` → HTTP 200, `code: 0`, 5 mum döndü.
  - `GET /api/v5/public/instruments?instType=SWAP` → HTTP 200, 559 SWAP, 544 USDT-SWAP (canlı).
  - `GET /api/v5/market/tickers?instType=SWAP` → HTTP 200, 547 USDT ticker.
  - Likit eşiği (≥1M USDT / 24s) ile ~233 coin işleme uygun, ~311 coin izleme listesinde.
- `python3 bot.py --once --scan-batches 3` — çalıştırıldı, `state.json` oluştu.
  Son durum (birkaç döngü sonrası): 180 coin tarandı, 38 aktif sinyal (21 LONG / 17 SHORT) üretildi,
  4 sanal pozisyon açık (MUBARAK LONG, UNITREE SHORT, DGAI SHORT, STX SHORT).
  Açık pozisyonların gerçekleşmemiş PnL'i equity'ye yansıdı (equity $10.000 → $9.936, toplam PnL -$63,61; henüz kapanan işlem yok, bakiye $10.000).
  Panel HTTP testi: `python3 -m http.server` ile `index.html` HTTP 200, `state.json` HTTP 200 döndü.
  (Kesin sayılar için `state.json` içindeki `universe` ve `signals` alanlarına bakın; bot her çalışmada canlı OKX verisini çeker, sayılar değişir.)
- Testte bulunan ve düzeltilen hata: Sinyal hesabı ilk başta henüz kapanmamış mumu kullanıyordu; o mumun hacmi eksik olduğu için hacim onayı sistematik olarak geçemiyor ve 60 coin'in tamamı BEKLE çıkıyordu. Düzeltme: sinyal hesabında sadece kapanmış mumlar kullanılır (OKX `confirm` alanı). Düzeltmeden sonra sinyaller gelmeye başladı.

> Not: Test çıktısındaki PnL / işlem sayısı, o anki canlı piyasa verisine göre oluşur. Bot uydurma veri yazmaz; sinyal yoksa işlem açmaz, pozisyon 0 kalır. Bu normaldir.

## v2'de eksik kalanlar / bilerek yapılmayanlar

- **Gerçek emir yok:** Bilerek yok. Gerçek paraya geçiş ayrı bir karar ve ayrı bir güvenlik incelemesi ister.
- **Backtest yok:** v2 sadece canlı paper trading yapar; geçmiş veriyle strateji testi eklenmedi.
- **Bildirim yok:** Telegram/e-posta uyarısı yok.
- **Kalıcı veritabanı yok:** Geçmiş sadece `state.json` içindeki son 50 işlemdir; bot yeniden başlasa bile dosya korunur ama uzun geçmiş tutulmaz.
- **Tam tarama 5 dakikadan uzun sürebilir:** Likit coin ~233 ise 12 grup × 30 sn ≈ 6 dk. Bu, rate limit'e takılmamak için bilinçli bir tercihtir; sinyal gecikmesi olabilir.
- **Hisse/emtia perpetual'ları:** OKX USDT-SWAP listesinde SOXL, NVDA, XAU gibi hisse/emtia sembolleri de vardır; evren "tüm USDT-SWAP" olarak alındığı için onlar da listeye girer. Sadece kripto istenirse evrenden ayrıca filtrelemek gerekir.
- **Likidasyon simülasyonu yok:** Paper hesapta marjin çağrısı / likidasyon modellenmez; SL ile çıkıldığı varsayılır.
- **Çok düşük fiyatlı coinlerde yuvarlama:** SATS gibi coinlerde fiyat çok küçük olduğu için panelde 6 ondalık gösterilir; yine de hassasiyet sınırlıdır.
