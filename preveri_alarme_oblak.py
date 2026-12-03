import json
import os
import urllib.request
from datetime import datetime, timedelta
import ccxt
import numpy as np
import pandas as pd

DATOTEKA_ZGODOVINA = "zgodovina_alarmov.json"
DATOTEKA_ALARMI = "alarmi_seznam.json"
TV_LAYOUT_ID = "vdOKtUbh"


def nalozi_json(pot, privzeto):
    if os.path.exists(pot):
        try:
            with open(pot, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return privzeto


def shrani_json(pot, vsebina):
    with open(pot, "w", encoding="utf-8") as f:
        json.dump(vsebina, f, ensure_ascii=False, indent=2)


def izracunaj_indikatorje_1h(ohlcv):
    if not ohlcv or len(ohlcv) < 60:
        return None
    c = pd.Series([float(r[4]) for r in ohlcv])
    v = pd.Series([float(r[5]) for r in ohlcv])
    cena = float(c.iloc[-1])
    cena_1h_nazaj = float(c.iloc[-2])
    sprememba_1h = ((cena - cena_1h_nazaj) / cena_1h_nazaj) * 100.0 if cena_1h_nazaj > 0 else 0.0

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
        "cena_1h_pct": round(sprememba_1h, 2),
        "rvol": round(rvol, 2),
        "preboj": preboj,
        "stoch_k_nad_d": sk > sd,
        "rsi_nad_ma": rsi > rsi_ma
    }


def poslji_gmail_webhook(webhook_url, prejemnik, zadeva, sporocilo):
    if not webhook_url or not prejemnik:
        print("Manjka GMAIL_WEBHOOK_URL ali GMAIL_TO v GitHub Secrets!")
        return False
    try:
        podatki = json.dumps({"to": prejemnik.strip(), "subject": zadeva, "body": sporocilo}).encode("utf-8")
        req = urllib.request.Request(webhook_url.strip(), data=podatki, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            odgovor = resp.read().decode("utf-8", errors="ignore")
            print(f"Gmail WebApp status: {resp.status} | Odgovor: {odgovor[:150]}")
            return resp.status == 200
    except Exception as e:
        print("Napaka Gmail webhook:", e)
        return False


def main():
    webhook_url = os.environ.get("GMAIL_WEBHOOK_URL", "").strip()
    gmail_to = os.environ.get("GMAIL_TO", "").strip()
    alarmi = nalozi_json(DATOTEKA_ALARMI, [
        {"ime": "Pump +5% & RVOL", "aktiven": True, "min_cena_pct": 5.0, "min_rvol": 1.5, "samo_preboj": False, "stoch_k_nad_d": True, "rsi_nad_ma": True},
        {"ime": "Squeeze Preboj 1H", "aktiven": True, "min_cena_pct": 1.0, "min_rvol": 1.2, "samo_preboj": True, "stoch_k_nad_d": False, "rsi_nad_ma": True}
    ])
    aktivni_alarmi = [a for a in alarmi if a.get("aktiven", True)]
    if not aktivni_alarmi:
        print("Ni aktivnih alarmov.")
        return

    ex = ccxt.mexc({"options": {"defaultType": "swap"}})
    tickers = ex.fetch_tickers()
    kandidati = []
    for sim, t in tickers.items():
        if sim.endswith("/USDT:USDT"):
            vol = float(t.get("quoteVolume") or 0)
            if vol >= 3_000_000:
                kandidati.append((sim, vol))
    kandidati.sort(key=lambda x: x[1], reverse=True)
    top_pari = [x[0] for x in kandidati[:80]]

    zgodovina = nalozi_json(DATOTEKA_ZGODOVINA, [])
    # Slovenski čas (CET = UTC+1)
    zdaj_slo = (datetime.utcnow() + timedelta(hours=1)).strftime("%d.%m.%Y %H:%M:%S")
    zadetki = []

    for par in top_pari:
        try:
            ohlcv = ex.fetch_ohlcv(par, timeframe="1h", limit=70)
            ind = izracunaj_indikatorje_1h(ohlcv)
            if not ind:
                continue
            kovanec = par.replace("/USDT:USDT", "USDT")
            for al in aktivni_alarmi:
                if ind["cena_1h_pct"] < float(al.get("min_cena_pct", 0)):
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

                tv_url = f"https://tradingview.com{TV_LAYOUT_ID}/?symbol=MEXC:{kovanec}.P"
                mexc_url = f"https://mexc.com{kovanec.replace('USDT', '_USDT')}"
                zapis = {
                    "Čas": zdaj_slo,
                    "Alarm": f"{al.get('ime')} (Oblak)",
                    "Kovanec": kovanec,
                    "Cena ($)": ind["cena"],
                    "Premik %": ind["cena_1h_pct"],
                    "RVOL 1H": ind["rvol"]
                }
                zgodovina.insert(0, zapis)
                zadetki.append((zapis, tv_url, mexc_url))
        except Exception:
            continue

    if zadetki:
        shrani_json(DATOTEKA_ZGODOVINA, zgodovina[:300])
        vrstice_mail = [f"🚨 SPROŽENI OBVESTILNI ALARMI ({zdaj_slo}):\n"]
        for z, tv, mx in zadetki:
            vrstice_mail.append(
                f"• {z['Kovanec']} | Alarm: {z['Alarm']}\n"
                f"  Cena: ${z['Cena ($)']} | 1H: {z['Premik %']:+.2f}% | RVOL: {z['RVOL 1H']}x\n"
                f"  📈 TradingView: {tv}  |  ⚡ MEXC Futures: {mx}\n"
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
