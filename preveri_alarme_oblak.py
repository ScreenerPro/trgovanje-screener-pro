import json
import os
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from zoneinfo import ZoneInfo
import ccxt
import numpy as np
import pandas as pd

DATOTEKA_ZGODOVINA = "zgodovina_alarmov.json"
DATOTEKA_ALARMI = "alarmi_seznam.json"
DATOTEKA_POROCILO_STANJE = "zadnje_jutranje_porocilo.txt"
DATOTEKA_POSNETEK = "trzni_posnetek.json"
TV_LAYOUT_ID = "vdOKtUbh"


def tv_link(simbol_usdt):
    return f"https://tradingview.com{TV_LAYOUT_ID}/?symbol=MEXC:{simbol_usdt}.P"


def mexc_link(simbol_usdt):
    par_podcrtaj = simbol_usdt.replace("USDT", "_USDT")
    return f"https://mexc.com{par_podcrtaj}"


def nalozi_json(pot, privzeto):
    if os.path.exists(pot):
        try:
            with open(pot, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return privzeto


def shrani_json(pot, vsebina, kompakten=False):
    with open(pot, "w", encoding="utf-8") as f:
        if kompakten:
            json.dump(vsebina, f, ensure_ascii=False, separators=(",", ":"))
        else:
            json.dump(vsebina, f, ensure_ascii=False, indent=2)


def je_delnica_ali_index(sim):
    s = sim.upper().replace("/USDT:USDT", "").replace("USDT", "")
    return s.endswith("STOCK") or s in {"SPX", "NDX", "US30", "US500", "NAS100", "XAU", "XAG", "GOLD", "SILVER"}


def izracunaj_indikatorje_tf(ohlcv):
    if not ohlcv or len(ohlcv) < 60:
        return None
    c = pd.Series([float(r[4]) for r in ohlcv])
    v = pd.Series([float(r[5]) for r in ohlcv])
    cena = float(c.iloc[-1])
    cena_prej = float(c.iloc[-2])
    sprememba_pct = ((cena - cena_prej) / cena_prej) * 100.0 if cena_prej > 0 else 0.0

    pol, cel, kor = 10, 21, 4
    u_pol, u_cel, u_kor = np.arange(1, pol + 1), np.arange(1, cel + 1), np.arange(1, kor + 1)
    w_pol = c.rolling(pol).apply(lambda x: np.dot(x, u_pol) / u_pol.sum(), raw=True)
    w_cel = c.rolling(cel).apply(lambda x: np.dot(x, u_cel) / u_cel.sum(), raw=True)
    h21_s = (2 * w_pol - w_cel).rolling(kor).apply(lambda x: np.dot(x, u_kor) / u_kor.sum(), raw=True)
    h21, h21_p = float(h21_s.iloc[-1]), float(h21_s.iloc[-2])
    e21 = float(c.ewm(span=21, adjust=False).mean().iloc[-1])
    e50 = float(c.ewm(span=50, adjust=False).mean().iloc[-1])

    snop = [h21, e21, e50]
    sq = ((max(snop) - min(snop)) / min(snop)) * 100.0 if min(snop) > 0 else 99.0
    preboj = (sq <= 2.5) and (h21 > e50) and (h21 > h21_p) and (cena > h21)

    avg_v = float(v.iloc[-21:-1].mean())
    rvol = float(v.iloc[-1]) / avg_v if avg_v > 0 else 0.0

    delta = c.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    rsi_s = 100 - (100 / (1 + rs))
    rsi = float(rsi_s.iloc[-1])
    rsi_ma = float(rsi_s.rolling(14).mean().iloc[-1])

    min_r = rsi_s.rolling(14).min()
    max_r = rsi_s.rolling(14).max()
    stoch = ((rsi_s - min_r) / (max_r - min_r).replace(0, np.nan)) * 100.0
    sk = float(stoch.rolling(3).mean().iloc[-1])
    sd = float(stoch.rolling(3).mean().rolling(3).mean().iloc[-1])

    return {
        "cena": cena,
        "chg_pct": round(sprememba_pct, 2),
        "rvol": round(rvol, 2),
        "sq_pct": round(sq, 2),
        "preboj": bool(preboj),
        "trend_gor": bool(h21 > e50 and cena > h21),
        "rsi": round(rsi, 1),
        "rsi_ma": round(rsi_ma, 1),
        "stoch_k": round(sk, 1),
        "stoch_d": round(sd, 1),
        "stoch_k_nad_d": bool(sk > sd),
        "rsi_nad_ma": bool(rsi > rsi_ma)
    }


def pridobi_fear_and_greed():
    urls = [
        "https://alternative.me",
        "https://alternative.me"
    ]
    for url in urls:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=10) as r:
                raw = json.loads(r.read().decode("utf-8"))
                fg_data = raw["data"][0]
                return f"{fg_data['value']}/100 ({fg_data['value_classification']})"
        except Exception:
            continue
    return "API zacasno nedosegljiv"


def poslji_gmail_webhook(webhook_url, prejemnik, zadeva, sporocilo):
    if not webhook_url or not prejemnik:
        print("Manjka GMAIL_WEBHOOK_URL ali GMAIL_TO v GitHub Secrets!")
        return False
    try:
        podatki = json.dumps({"to": prejemnik.strip(), "subject": zadeva, "body": sporocilo}, ensure_ascii=True).encode("utf-8")
        req = urllib.request.Request(webhook_url.strip(), data=podatki, headers={"Content-Type": "application/json; charset=utf-8"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            odgovor = resp.read().decode("utf-8", errors="ignore")
            print(f"Gmail WebApp status: {resp.status} | Odgovor: {odgovor[:150]}")
            return resp.status == 200
    except Exception as e:
        print("Napaka Gmail webhook:", e)
        return False
        def sestavi_in_poslji_jutranje_porocilo(tickers, posnetek_seznam, webhook_url, gmail_to, zdaj_slo_dt):
    danes_str = zdaj_slo_dt.strftime("%Y-%m-%d")
    zadnji_datum = ""
    if os.path.exists(DATOTEKA_POROCILO_STANJE):
        try:
            with open(DATOTEKA_POROCILO_STANJE, "r", encoding="utf-8") as f:
                zadnji_datum = f.read().strip()
        except Exception:
            pass

    if (zdaj_slo_dt.hour, zdaj_slo_dt.minute) < (5, 30) or zadnji_datum == danes_str:
        return

    fg_txt = pridobi_fear_and_greed()

    glavni = []
    for k in ["BTC/USDT:USDT", "ETH/USDT:USDT", "SOL/USDT:USDT", "BNB/USDT:USDT", "XRP/USDT:USDT"]:
        t = tickers.get(k)
        if t:
            s_clean = k.replace("/USDT:USDT", "USDT")
            c = float(t.get("last") or 0)
            pct = float(t.get("percentage") or 0)
            glavni.append(f"  * {k.replace('/USDT:USDT', '')}: ${c:,.2f} ({pct:+.2f}% 24h) | TV: {tv_link(s_clean)}")

    kripto_trgi = []
    for sim, t in tickers.items():
        if sim.endswith("/USDT:USDT") and not je_delnica_ali_index(sim):
            vol = float(t.get("quoteVolume") or 0)
            if vol >= 5_000_000:
                kripto_trgi.append((sim.replace("/USDT:USDT", "USDT"), float(t.get("last") or 0), float(t.get("percentage") or 0), vol))

    top_rast = sorted(kripto_trgi, key=lambda x: x[2], reverse=True)[:5]
    top_padec = sorted(kripto_trgi, key=lambda x: x[2])[:5]

    preboji_1h = [x for x in posnetek_seznam if x["1h"]["preboj"] or (x["1h"]["sq_pct"] <= 1.8 and x["1h"]["trend_gor"])][:6]
    preboji_4h = [x for x in posnetek_seznam if x["4h"] and (x["4h"]["preboj"] or (x["4h"]["sq_pct"] <= 2.2 and x["4h"]["trend_gor"]))][:6]
    visok_rvol = sorted([x for x in posnetek_seznam if x["1h"]["rvol"] >= 2.5], key=lambda x: x["1h"]["rvol"], reverse=True)[:6]
    odboji_dno = sorted(
        [x for x in posnetek_seznam if x["1h"]["rsi"] <= 35 and x["1h"]["stoch_k_nad_d"]],
        key=lambda x: x["1h"]["rsi"]
    )[:6]

    vrstice = [
        f"============================================================",
        f"JUTRANJE KRIPTO POROCILO - SUPER SCREENER PRO",
        f"Datum in ura: {zdaj_slo_dt.strftime('%d.%m.%Y ob %H:%M')} (Ljubljana)",
        f"Fear & Greed Indeks: {fg_txt}",
        f"============================================================\n",
        "1. GLAVNI KRIPTO TRGI (24h):",
        *glavni,
        "\n2. TOP 5 RASTI NA MEXC FUTURES (Volumen > 5M $):"
    ]
    for s, c, p, v in top_rast:
        vrstice.append(f"  + {s}: ${c} ({p:+.2f}%) | Vol: {v/1e6:.1f}M $ | TV: {tv_link(s)}")

    vrstice.append("\n3. TOP 5 PADCEV NA MEXC FUTURES (Volumen > 5M $):")
    for s, c, p, v in top_padec:
        vrstice.append(f"  - {s}: ${c} ({p:+.2f}%) | Vol: {v/1e6:.1f}M $ | TV: {tv_link(s)}")

    vrstice.append("\n4. STISNJENOST & PREBOJI (1H HMA-EMA Squeeze <= 1.8% + Trend Gor):")
    if preboji_1h:
        for x in preboji_1h:
            i1 = x["1h"]
            vrstice.append(f"  * {x['kovanec']}: ${x['cena']} | Sq 1H: {i1['sq_pct']}% | RVOL: {i1['rvol']}x | RSI: {i1['rsi']} | TV: {tv_link(x['kovanec'])}")
    else:
        vrstice.append("  (Trenutno ni 1H prebojev iz ozke stisnjenosti)")

    vrstice.append("\n5. SIRSI TREND & STISNJENOST (4H Squeeze <= 2.2% + Trend Gor):")
    if preboji_4h:
        for x in preboji_4h:
            i4 = x["4h"]
            vrstice.append(f"  * {x['kovanec']}: ${x['cena']} | Sq 4H: {i4['sq_pct']}% | RVOL 4H: {i4['rvol']}x | RSI 4H: {i4['rsi']} | TV: {tv_link(x['kovanec'])}")
    else:
        vrstice.append("  (Trenutno ni 4H stisnjenosti v trendu navzgor)")

    vrstice.append("\n6. NENADNI SKOKI VOLUMNA (1H RVOL >= 2.5x):")
    if visok_rvol:
        for x in visok_rvol:
            i1 = x["1h"]
            vrstice.append(f"  * {x['kovanec']}: ${x['cena']} ({i1['chg_pct']:+.2f}% 1H) | RVOL: {i1['rvol']}x | Vol 24h: {x['vol_24h']/1e6:.1f}M $ | TV: {tv_link(x['kovanec'])}")
    else:
        vrstice.append("  (Trenutno ni ekstremnih 1H RVOL skokov)")

    vrstice.append("\n7. PREPRODAJA & STOCH K > D OBRAT NA DNU (1H RSI <= 35 + Stoch K > D):")
    if odboji_dno:
        for x in odboji_dno:
            i1 = x["1h"]
            vrstice.append(f"  * {x['kovanec']}: ${x['cena']} | RSI 1H: {i1['rsi']} | Stoch K/D: {i1['stoch_k']}/{i1['stoch_d']} | TV: {tv_link(x['kovanec'])}")
    else:
        vrstice.append("  (Trenutno ni kovancev z RSI <= 35 in Stoch K > D)")

    if poslji_gmail_webhook(webhook_url, gmail_to, f"Dnevno Kripto Porocilo ({zdaj_slo_dt.strftime('%d.%m.%Y')})", "\n".join(vrstice)):
        with open(DATOTEKA_POROCILO_STANJE, "w", encoding="utf-8") as f:
            f.write(danes_str)
        print("Jutranje dnevno porocilo uspesno poslano na Gmail!")


def obdelaj_par(par, ticker_info):
    try:
        ex_lok = ccxt.mexc({"options": {"defaultType": "swap"}})
        ohlcv_1h = ex_lok.fetch_ohlcv(par, timeframe="1h", limit=70)
        ind_1h = izracunaj_indikatorje_tf(ohlcv_1h)
        if not ind_1h:
            return None
        ohlcv_4h = ex_lok.fetch_ohlcv(par, timeframe="4h", limit=70)
        ind_4h = izracunaj_indikatorje_tf(ohlcv_4h)
        kovanec = par.replace("/USDT:USDT", "USDT")
        return {
            "kovanec": kovanec,
            "cena": ind_1h["cena"],
            "vol_24h": round(float(ticker_info.get("quoteVolume") or 0), 0),
            "chg_24h": round(float(ticker_info.get("percentage") or 0), 2),
            "1h": ind_1h,
            "4h": ind_4h
        }
    except Exception:
        return None


def main():
    webhook_url = os.environ.get("GMAIL_WEBHOOK_URL", "").strip()
    gmail_to = os.environ.get("GMAIL_TO", "").strip()
    zdaj_slo_dt = datetime.now(ZoneInfo("Europe/Ljubljana"))
    zdaj_slo = zdaj_slo_dt.strftime("%d.%m.%Y %H:%M:%S")

    ex = ccxt.mexc({"options": {"defaultType": "swap"}})
    tickers = ex.fetch_tickers()

    kandidati = []
    for sim, t in tickers.items():
        if sim.endswith("/USDT:USDT") and not je_delnica_ali_index(sim):
            vol = float(t.get("quoteVolume") or 0)
            if vol >= 2_000_000:
                kandidati.append((sim, t, vol))

    kandidati.sort(key=lambda x: x[2], reverse=True)
    top_kandidati = kandidati[:100]

    posnetek_seznam = []
    with ThreadPoolExecutor(max_workers=10) as pool:
        futures = [pool.submit(obdelaj_par, sim, t) for sim, t, _ in top_kandidati]
        for fut in as_completed(futures):
            rez = fut.result()
            if rez:
                posnetek_seznam.append(rez)

    posnetek_seznam.sort(key=lambda x: x["vol_24h"], reverse=True)
    shrani_json(DATOTEKA_POSNETEK, {"posodobljeno": zdaj_slo, "kovanci": posnetek_seznam}, kompakten=True)

    sestavi_in_poslji_jutranje_porocilo(tickers, posnetek_seznam, webhook_url, gmail_to, zdaj_slo_dt)

    aktivni_alarmi = nalozi_json(DATOTEKA_ALARMI, [])
    zgodovina = nalozi_json(DATOTEKA_ZGODOVINA, [])
    zadetki = []

    for item in posnetek_seznam[:80]:
        kovanec = item["kovanec"]
        ind = item["1h"]
        for al in aktivni_alarmi:
            if ind["chg_pct"] < float(al.get("min_cena_pct", 0)):
                continue
            if ind["rvol"] < float(al.get("min_rvol", 0)):
                continue
            if al.get("samo_preboj") and not ind["preboj"]:
                continue
            if al.get("stoch_k_nad_d") and not ind["stoch_k_nad_d"]:
                continue
            if al.get("rsi_nad_ma") and not ind["rsi_nad_ma"]:
                continue

            nedavno = any(
                (z.get("Kovanec") == kovanec or z.get("kovanec") == kovanec)
                and (z.get("Alarm") == al.get("ime") or z.get("alarm") == al.get("ime"))
                for z in zgodovina[:40]
            )
            if nedavno:
                continue

            tv_url = tv_link(kovanec)
            mexc_url = mexc_link(kovanec)
            zapis = {
                "Čas": zdaj_slo,
                "Alarm": f"{al.get('ime')} (Oblak)",
                "Kovanec": kovanec,
                "Cena ($)": ind["cena"],
                "Premik %": ind["chg_pct"],
                "RVOL 1H": ind["rvol"]
            }
            zgodovina.insert(0, zapis)
            zadetki.append((zapis, tv_url, mexc_url))

    if zadetki:
        shrani_json(DATOTEKA_ZGODOVINA, zgodovina[:300])
        vrstice_mail = [f"[ALARM] SPROZENI OBVESTILNI ALARMI ({zdaj_slo}):\n"]
        for z, tv, mx in zadetki:
            vrstice_mail.append(
                f"* {z['Kovanec']} | Alarm: {z['Alarm']}\n"
                f"  Cena: ${z['Cena ($)']} | 1H: {z['Premik %']:+.2f}% | RVOL: {z['RVOL 1H']}x\n"
                f"  TV Graf: {tv}  |  MEXC Futures: {mx}\n"
            )
        poslji_gmail_webhook(
            webhook_url,
            gmail_to,
            f"Super Screener - Alarm ({len(zadetki)} zadetkov)",
            "\n".join(vrstice_mail)
        )
        print(f"Poslanih {len(zadetki)} zadetkov na Gmail in shranjenih v zgodovino.")
    else:
        print("Brez novih zadetkov v tem ciklu.")


if __name__ == "__main__":
    main()

