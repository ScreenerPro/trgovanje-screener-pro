import asyncio
import json
import os
os.makedirs(".streamlit", exist_ok=True)
with open(os.path.join(".streamlit", "config.toml"), "w", encoding="utf-8") as _f:
    _f.write('[theme]\nbase = "dark"\nprimaryColor = "#2E8B57"\n')
import smtplib
import time
import urllib.request
from datetime import datetime
from email.message import EmailMessage
import ccxt.async_support as ccxt
import numpy as np
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

import struct, zlib
def _ustvari_zeleno_ikono_png(pot):
    s = 64
    raw = bytearray()
    for y in range(s):
        raw.append(0)
        for x in range(s):
            r_sum = g_sum = b_sum = a_sum = 0
            for sy in (0.125, 0.375, 0.625, 0.875):
                for sx in (0.125, 0.375, 0.625, 0.875):
                    px = (x + sx - 32.0) / 30.0
                    py = (32.0 - (y + sy)) / 30.0
                    d_krog = (px * px + py * py) ** 0.5
                    if d_krog > 1.0:
                        continue
                    # Zrcaljenje okoli diagonale y = x za popolno simetrijo 45-stopinjske puscice
                    u = (px + py) * 0.70710678
                    v = abs(px - py) * 0.70710678
                    # Glava puscice ali steblo
                    je_glava = (0.04 <= u <= 0.62) and (v <= (0.62 - u) * 0.88)
                    je_steblo = (-0.54 <= u <= 0.12) and (v <= 0.145)
                    if je_glava or je_steblo:
                        r_sum += 46; g_sum += 224; b_sum += 112; a_sum += 255
                    elif d_krog >= 0.88:
                        r_sum += 76; g_sum += 185; b_sum += 118; a_sum += 255
                    else:
                        r_sum += 4; g_sum += 43; b_sum += 24; a_sum += 255
            raw.extend((r_sum // 16, g_sum // 16, b_sum // 16, a_sum // 16))
    def _chk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    png = b"\x89PNG\r\n\x1a\n" + _chk(b"IHDR", struct.pack(">IIBBBBB", s, s, 8, 6, 0, 0, 0)) + _chk(b"IDAT", zlib.compress(bytes(raw))) + _chk(b"IEND", b"")
    with open(pot, "wb") as f_p:
        f_p.write(png)

_ico_png = os.path.join(".streamlit", "ikona.png")
_ustvari_zeleno_ikono_png(_ico_png)
st.set_page_config(page_title="Super Screener PRO", page_icon=_ico_png, layout="wide")

st.markdown("""
<style>
html, body, [class*="css"] {
    font-size: 17.5px !important;
}
[data-testid="stDataFrame"] * {
    font-size: 15.5px !important;
}
input[type="text"] {
    color: #facc15 !important;
    font-weight: 700 !important;
}
</style>
""", unsafe_allow_html=True)

HMA_HITRA, HMA_SREDNJA = 9, 21
EMA_HITRA, EMA_SREDNJA, EMA_MAKRO = 21, 50, 200
MAX_SQUEEZE_PCT = 2.5
TV_LAYOUT_ID = "vdOKtUbh"
DATOTEKA_NASTAVITVE = "alarmi_nastavitve.json"
CMC_API_KEY = "3d8c0da135374f01ae07aa92882eedf1"

ZNANE_DELNICE = {
    "AAPLUSDT", "TSLAUSDT", "NVDAUSDT", "MSFTUSDT", "AMZNUSDT", "GOOGLUSDT",
    "METAUSDT", "NFLXUSDT", "AMDUSDT", "COINUSDT", "MSTRUSDT", "SPYUSDT",
    "QQQUSDT", "PLTRUSDT", "INTCUSDT", "GMEUSDT", "AMCUSDT", "BABAUSDT",
    "HOODUSDT", "ARMUSDT", "SMCIUSDT", "BAUSDT", "DISUSDT", "NKEUSDT",
    "NVDAXUSDT", "TSLAXUSDT", "AAPLXUSDT", "MSTRXUSDT", "COINXUSDT", "SPYXUSDT"
}


def nalozi_nastavitve():
    if os.path.exists(DATOTEKA_NASTAVITVE):
        try:
            with open(DATOTEKA_NASTAVITVE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {
        "tg_token": "", "tg_chat_id": "",
        "gmail_user": "", "gmail_app_pass": "", "gmail_to": "",
        "zvok_vklopljen": True, "avto_osvezi_min": 0,
        "alarmi": [
            {"ime": "Pump +5% & RVOL", "aktiven": True, "tf_cena": "Cena 1h %", "min_cena_pct": 5.0, "min_rvol": 1.5, "samo_preboj": False, "stoch_k_nad_d": True, "rsi_nad_ma": True},
            {"ime": "Squeeze Preboj 1H", "aktiven": True, "tf_cena": "Cena 1h %", "min_cena_pct": 1.0, "min_rvol": 1.2, "samo_preboj": True, "stoch_k_nad_d": False, "rsi_nad_ma": True},
        ]
    }


def shrani_nastavitve(cfg):
    with open(DATOTEKA_NASTAVITVE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)

def pridobi_cmc_podatke():
    cache_file = "cmc_uradni_cache_v4.json"
    if os.path.exists(cache_file) and (time.time() - os.path.getmtime(cache_file)) < 21600:
        try:
            with open(cache_file, "r", encoding="utf-8") as f:
                pod = json.load(f)
                if len(pod) > 200:
                    return pod
        except Exception:
            pass

    rezultat = {}
    # 1. Poskus: Uradni CMC Pro API (če je vnešen veljaven ključ)
    if CMC_API_KEY and len(str(CMC_API_KEY).strip()) > 10:
        try:
            url = "https://coinmarketcap.com"
            req = urllib.request.Request(url, headers={"X-CMC_PRO_API_KEY": str(CMC_API_KEY).strip(), "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                for item in data.get("data", []):
                    sim = str(item.get("symbol", "")).upper()
                    slug = str(item.get("slug", ""))
                    rank = item.get("cmc_rank") or 999999
                    mcap = (item.get("quote", {}).get("USD", {}).get("market_cap")) or 0
                    raw_date = str(item.get("date_added") or "")
                    lansiran = raw_date[:10].replace("-", " / ") if len(raw_date) >= 10 else "—"
                    if sim and slug and (sim not in rezultat or rank < rezultat[sim]["rank"]):
                        rezultat[sim] = {"slug": slug, "rank": int(rank), "mcap": round(float(mcap) / 1e6, 2), "lansiran": lansiran}
        except Exception:
            pass

    # 2. Zanesljiv vir brez ključa: CoinGecko top 1.500 kovancev (Rank + Market Cap)
    if len(rezultat) < 200:
        for stran in range(1, 7):
            try:
                url_cg = "".join(["https:", "//", "api.coingecko", ".com/api/v3/coins/markets?vs_currency=usd&order=market_cap_desc&per_page=250&page=", str(stran), "&sparkline=false"])
                req_cg = urllib.request.Request(url_cg, headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req_cg, timeout=12) as resp_cg:
                    seznam = json.loads(resp_cg.read().decode("utf-8"))
                    if not isinstance(seznam, list) or not seznam:
                        break
                    for item in seznam:
                        sim = str(item.get("symbol", "")).upper()
                        slug = str(item.get("id", ""))
                        rank = item.get("market_cap_rank") or 999999
                        mcap = item.get("market_cap") or 0
                        if sim and (sim not in rezultat or rank < rezultat[sim]["rank"]):
                            rezultat[sim] = {
                                "slug": slug,
                                "rank": int(rank),
                                "mcap": round(float(mcap) / 1e6, 2),
                                "lansiran": "—"
                            }
                time.sleep(0.35)
            except Exception:
                break

    if len(rezultat) > 200:
        try:
            with open(cache_file, "w", encoding="utf-8") as f:
                json.dump(rezultat, f)
        except Exception:
            pass
    return rezultat

def doloci_tip_sredstva(simbol, info_dict=None):
    if simbol in ZNANE_DELNICE:
        return "STOCK"
    if simbol.endswith(("XUSDT", "ONUSDT")) and len(simbol) >= 8:
        if simbol[:-5] + "USDT" in ZNANE_DELNICE:
            return "STOCK"
    if info_dict:
        skupaj = (str(info_dict.get("underlyingType", "")) + str(info_dict.get("underlyingSubType", "")) + str(info_dict.get("conceptPlate", ""))).upper()
        if any(k in skupaj for k in ("EQUITY", "STOCK", "TRADFI", "INDEX", "COMMODITY", "ETF")):
            return "STOCK"
    return "CRYPTO"


def izracunaj_pct(nova, stara):
    if nova is None or stara is None or stara <= 0:
        return None
    return round(((nova - stara) / stara) * 100.0, 2)


def izracunaj_rvol(volumni, perioda=20):
    if not volumni or len(volumni) < perioda + 2:
        return None
    povp = np.mean(volumni[-(perioda + 2):-2])
    return round(float(volumni[-2] / povp), 2) if povp > 0 else None


def izracunaj_rsi_in_stoch(serija, rsi_len=14, stoch_len=14, k_smooth=3, d_smooth=3, ma_len=14):
    if len(serija) < rsi_len + stoch_len + 5:
        return None, None, None, None
    delta = serija.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / rsi_len, min_periods=rsi_len, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / rsi_len, min_periods=rsi_len, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100.0 - (100.0 / (1.0 + rs))
    rsi_ma = rsi.rolling(ma_len).mean()

    min_rsi = rsi.rolling(stoch_len).min()
    max_rsi = rsi.rolling(stoch_len).max()
    razpon = (max_rsi - min_rsi).replace(0, np.nan)
    raw_k = ((rsi - min_rsi) / razpon) * 100.0
    k_line = raw_k.rolling(k_smooth).mean()
    d_line = k_line.rolling(d_smooth).mean()

    r_val = round(float(rsi.iloc[-1]), 1) if not np.isnan(rsi.iloc[-1]) else None
    rma_val = round(float(rsi_ma.iloc[-1]), 1) if not np.isnan(rsi_ma.iloc[-1]) else None
    k_val = round(float(k_line.iloc[-1]), 1) if not np.isnan(k_line.iloc[-1]) else None
    d_val = round(float(d_line.iloc[-1]), 1) if not np.isnan(d_line.iloc[-1]) else None
    return r_val, rma_val, k_val, d_val


def izracunaj_hma_serija(serija, perioda):
    if len(serija) < perioda + 2:
        return pd.Series([np.nan] * len(serija))
    pol = max(1, int(perioda / 2))
    koren = max(1, int(np.sqrt(perioda)))
    u_pol, u_cel, u_kor = np.arange(1, pol + 1), np.arange(1, perioda + 1), np.arange(1, koren + 1)
    w_pol = serija.rolling(pol).apply(lambda x: np.dot(x, u_pol) / u_pol.sum(), raw=True)
    w_cel = serija.rolling(perioda).apply(lambda x: np.dot(x, u_cel) / u_cel.sum(), raw=True)
    return (2 * w_pol - w_cel).rolling(koren).apply(lambda x: np.dot(x, u_kor) / u_kor.sum(), raw=True)


def izracunaj_order_tekst(cena, h21, e21, e50, e200):
    pari = [("P", cena), ("H21", h21), ("E21", e21), ("E50", e50), ("E200", e200)]
    veljavni = [(ime, val) for ime, val in pari if val is not None and not np.isnan(val)]
    if not veljavni:
        return "—"
    veljavni.sort(key=lambda par: par[1], reverse=True)
    return " > ".join(ime for ime, _ in veljavni)


def prestej_svecke(odprte, zaprte):
    if not odprte or not zaprte or len(odprte) != len(zaprte):
        return 0
    st = 0
    for o, c in zip(reversed(odprte), reversed(zaprte)):
        if c > o and st >= 0:
            st += 1
        elif c < o and st <= 0:
            st -= 1
        else:
            break
    return st


def izracunaj_dnevni_vwap_pct(svecke_ohlcv):
    if not svecke_ohlcv:
        return None
    zadnji_ts = svecke_ohlcv[-1][0]
    zacetek_dneva_ms = (int(zadnji_ts) // 86_400_000) * 86_400_000
    vsota_pv, vsota_v = 0.0, 0.0
    zadnja_cena = float(svecke_ohlcv[-1][4])
    for row in svecke_ohlcv:
        if int(row[0]) >= zacetek_dneva_ms:
            h, l, c, v = float(row[2]), float(row[3]), float(row[4]), float(row[5])
            tp = (h + l + c) / 3.0
            vsota_pv += tp * v
            vsota_v += v
    if vsota_v <= 0:
        return None
    vwap = vsota_pv / vsota_v
    return round(((zadnja_cena - vwap) / vwap) * 100.0, 2) if vwap > 0 else None

def analiziraj_tf(cene, volumni=None, z_oscilatorji=False):
    if len(cene) < 25:
        return {"order": "—", "vwma_struktura": "—", "squeeze": None, "squeeze_hma_ma": None, "preboj": 0, "cena": np.nan, "cena_p": np.nan, "hma9": np.nan, "hma9_p": np.nan, "hma21": np.nan, "hma21_p": np.nan, "ema21": np.nan, "ema21_p": np.nan, "ema50": np.nan, "ema50_p": np.nan, "ema200": np.nan, "ema200_p": np.nan, "vwma21": np.nan, "vwma21_p": np.nan, "h21_nad_vw_e50": False, "rvol": None, "rsi": None, "rsi_ma": None, "stoch_k": None, "stoch_d": None}
    s = pd.Series(cene, dtype=float)
    cena = float(s.iloc[-1])
    cena_p = float(s.iloc[-2]) if len(s) >= 2 else np.nan
    h9_s = izracunaj_hma_serija(s, HMA_HITRA)
    h21_s = izracunaj_hma_serija(s, HMA_SREDNJA)
    e21_s = s.ewm(span=EMA_HITRA, adjust=False).mean()
    e50_s = s.ewm(span=EMA_SREDNJA, adjust=False).mean() if len(s) >= 40 else pd.Series([np.nan] * len(s))
    e200_s = s.ewm(span=EMA_MAKRO, adjust=False).mean() if len(s) >= 180 else pd.Series([np.nan] * len(s))

    h9, h9_p = float(h9_s.iloc[-1]), (float(h9_s.iloc[-2]) if len(h9_s) >= 2 else np.nan)
    h21, h21_p = float(h21_s.iloc[-1]), (float(h21_s.iloc[-2]) if len(h21_s) >= 2 else np.nan)
    e21, e21_p = float(e21_s.iloc[-1]), (float(e21_s.iloc[-2]) if len(e21_s) >= 2 else np.nan)
    e50, e50_p = float(e50_s.iloc[-1]), (float(e50_s.iloc[-2]) if len(e50_s) >= 2 else np.nan)
    e200, e200_p = float(e200_s.iloc[-1]), (float(e200_s.iloc[-2]) if len(e200_s) >= 2 else np.nan)

    vwma21, vwma21_p = np.nan, np.nan
    if volumni is not None and len(volumni) >= 21:
        vs = pd.Series(volumni[-21:], dtype=float)
        cs = pd.Series(cene[-21:], dtype=float)
        v_sum = float(vs.sum())
        if v_sum > 0:
            vwma21 = float((cs * vs).sum() / v_sum)
        if len(volumni) >= 22:
            vs_p = pd.Series(volumni[-22:-1], dtype=float)
            cs_p = pd.Series(cene[-22:-1], dtype=float)
            v_sum_p = float(vs_p.sum())
            if v_sum_p > 0:
                vwma21_p = float((cs_p * vs_p).sum() / v_sum_p)

    vw_par = [("P", cena)]
    for ozn, val in (("VW21", vwma21), ("H21", h21), ("E21", e21), ("E50", e50)):
        if not np.isnan(val):
            vw_par.append((ozn, float(val)))
    vw_par.sort(key=lambda x: x[1], reverse=True)
    vwma_struktura = " > ".join([x[0] for x in vw_par]) if not np.isnan(vwma21) else "—"

    h21_nad_vw_e50 = bool((not np.isnan(h21)) and (not np.isnan(vwma21)) and (not np.isnan(e50)) and (h21 > vwma21) and (h21 > e50))
    snop = [v for v in (h21, e21, e50) if not np.isnan(v)]
    sq = round(((max(snop) - min(snop)) / min(snop)) * 100.0, 2) if len(snop) >= 2 and min(snop) > 0 else None
    snop_hma_ma = [v for v in (h21, e21, e50, vwma21) if not np.isnan(v)]
    sq_hma_ma = round(((max(snop_hma_ma) - min(snop_hma_ma)) / min(snop_hma_ma)) * 100.0, 2) if len(snop_hma_ma) >= 2 and min(snop_hma_ma) > 0 else None
    
    preboj = 1 if (not np.isnan(e50) and not np.isnan(h21) and not np.isnan(h21_p) and sq is not None and sq <= MAX_SQUEEZE_PCT and h21 > e50 and h21 > h21_p and cena > h21) else 0
    rsi, rsi_ma, sk, sd = izracunaj_rsi_in_stoch(s) if z_oscilatorji else (None, None, None, None)
    return {
        "order": izracunaj_order_tekst(cena, h21, e21, e50, e200),
        "vwma_struktura": vwma_struktura,
        "squeeze": sq,"squeeze_hma_ma": sq_hma_ma, "preboj": preboj,
        "cena": cena, "cena_p": cena_p,
        "hma9": h9, "hma9_p": h9_p,
        "hma21": h21, "hma21_p": h21_p,
        "ema21": e21, "ema21_p": e21_p,
        "ema50": e50, "ema50_p": e50_p,
        "ema200": e200, "ema200_p": e200_p,
        "vwma21": vwma21, "vwma21_p": vwma21_p,
        "h21_nad_vw_e50": h21_nad_vw_e50,
        "rvol": izracunaj_rvol(volumni, 20),
        "rsi": rsi, "rsi_ma": rsi_ma, "stoch_k": sk, "stoch_d": sd
    }


def poslji_telegram(token, chat_id, besedilo):
    if not token or not chat_id:
        return False
    try:
        s = chr(47)
        url = "https:" + s + s + "api.telegram.org" + s + "bot" + token.strip() + s + "sendMessage"
        podatki = json.dumps({"chat_id": chat_id.strip(), "text": besedilo}).encode("utf-8")
        req = urllib.request.Request(url, data=podatki, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=8) as r:
            return r.status == 200
    except Exception:
        return False

def poslji_gmail(posiljatelj, geslo_app, prejemnik, zadeva, vsebina):
    if not geslo_app:
        return False
    prej = prejemnik.strip() if prejemnik and prejemnik.strip() else posiljatelj.strip()
    url_web = geslo_app.strip()
    if not str(zadeva).startswith("Super Screener"):
        zadeva = f"Super Screener - {zadeva}"

    import re
    tv_u = "".join(["https:", "//", "www.tradingview", ".com/chart/?symbol=MEXC:"])
    mx_u = "".join(["https:", "//", "futures.mexc", ".com/exchange/"])
    nove_vrstice = []
    for vrstica in str(vsebina).splitlines():
        nove_vrstice.append(vrstica)
        najdeni = re.findall(r"\b([A-Z0-9]{2,15}USDT)\b", vrstica)
        if najdeni and "tradingview" not in vrstica.lower():
            for sim in dict.fromkeys(najdeni):
                osnova = sim[:-4]
                nove_vrstice.append(f"   📈 TradingView: {tv_u}{sim}.P  |  ⚡ MEXC Futures: {mx_u}{osnova}_USDT")
    obogatena_vsebina = "\n".join(nove_vrstice)

    try:
        import urllib.request
        podatki = json.dumps({"to": prej, "subject": zadeva, "body": obogatena_vsebina}).encode("utf-8")
        req = urllib.request.Request(url_web, data=podatki, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status == 200
    except Exception as e:
        st.error(f"Gmail WebApp napaka: {e}")
        return False

def predvajaj_alarm_zvok():
    try:
        import winsound
        wav_pot = r"C:\Windows\Media\Alarm03.wav"
        if os.path.exists(wav_pot):
            winsound.PlaySound(wav_pot, winsound.SND_FILENAME | winsound.SND_ASYNC)
        else:
            winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
    except Exception:
        pass

async def prenesi_vse_pro(status_cb=None, nacin_trga="FUTURES"):
    bin_fut = ccxt.binanceusdm({"enableRateLimit": True})
    bin_spot = ccxt.binance({"enableRateLimit": True})
    mexc_fut = ccxt.mexc({"enableRateLimit": False, "options": {"defaultType": "swap"}})
    mexc_spot = ccxt.mexc({"enableRateLimit": False, "options": {"defaultType": "spot"}})
    www = chr(119) * 3
    cmc_podatki = pridobi_cmc_podatke()

    try:
        if status_cb:
            status_cb("Prenašam trge in cene z MEXC ter Binance...")

        bf_m, bf_t, bs_t, bin_fund = {}, {}, {}, {}
        if nacin_trga == "FUTURES":
            try:
                bf_m, bf_t, bs_t = await asyncio.gather(bin_fut.load_markets(), bin_fut.fetch_tickers(), bin_spot.fetch_tickers())
                for sym, fr in (await bin_fut.fetch_funding_rates()).items():
                    if fr.get("fundingRate") is not None:
                        bin_fund[sym] = round(float(fr["fundingRate"]) * 100.0, 4)
            except Exception:
                if status_cb:
                    status_cb("⚠️ Binance začasno omejen – nadaljujem z MEXC podatki...")

        mf_m, ms_m, mf_t, ms_t = await asyncio.gather(
            mexc_fut.load_markets(), mexc_spot.load_markets(), mexc_fut.fetch_tickers(), mexc_spot.fetch_tickers()
        )

        bf_pari, cene_b, vol_fb, fund_b = {}, {}, {}, {}
        for sym, m in bf_m.items():
            if m.get("contract") and m.get("quote") == "USDT" and m.get("active"):
                rid = m["id"]
                bf_pari[rid] = m
                t = bf_t.get(sym, {})
                cene_b[rid] = float(t.get("last") or 0)
                vol_fb[rid] = float(t.get("quoteVolume") or 0)
                if sym in bin_fund:
                    fund_b[rid] = bin_fund[sym]

        vol_sb = {sym.replace("/", ""): float(t.get("quoteVolume") or 0) for sym, t in bs_t.items() if sym.endswith("/USDT")}

        mf_pari, cene_mf, vol_fm, oi_m, fund_m = {}, {}, {}, {}, {}
        for sym, m in mf_m.items():
            if m.get("contract") and m.get("quote") == "USDT" and m.get("active"):
                rid = m["id"].replace("_", "")
                mf_pari[rid] = m
                t = mf_t.get(sym, {})
                inf = t.get("info", {})
                cene_mf[rid] = float(t.get("last") or 0)
                vol_fm[rid] = float(t.get("quoteVolume") or inf.get("amount24") or 0)
                oi_m[rid] = float(inf.get("holdVol") or 0) * float(m.get("contractSize") or 0)
                if inf.get("fundingRate") is not None:
                    try:
                        fund_m[rid] = round(float(inf["fundingRate"]) * 100.0, 4)
                    except Exception:
                        pass

        ms_pari, cene_ms, vol_sm = {}, {}, {}
        for sym, m in ms_m.items():
            if m.get("spot") and m.get("quote") == "USDT" and m.get("active"):
                rid = m["id"].replace("_", "")
                ms_pari[rid] = m
                t = ms_t.get(sym, {})
                cene_ms[rid] = float(t.get("last") or 0)
                vol_sm[rid] = float(t.get("quoteVolume") or 0)

        sem_bin = asyncio.Semaphore(10)
        oi_b = {}

        async def dobi_oi(rid, c_sym):
            async with sem_bin:
                try:
                    res = await bin_fut.fetch_open_interest(c_sym)
                    oi_b[rid] = float(res.get("openInterestAmount") or 0)
                except Exception:
                    pass

        if bf_pari and nacin_trga == "FUTURES":
            await asyncio.gather(*(dobi_oi(r, m["symbol"]) for r, m in bf_pari.items()))

        vsi_sim = sorted(set(bf_pari.keys()) | set(mf_pari.keys()) | set(ms_pari.keys()))
        kovanci = {}
        for sim in vsi_sim:
            if sim.endswith("STOCKUSDT"):
                continue
            cena = cene_mf.get(sim) or cene_ms.get(sim) or cene_b.get(sim) or 0
            if cena <= 0:
                continue
          
            na_b, na_mf, na_ms = sim in bf_pari, sim in mf_pari, sim in ms_pari
            b_oi, m_oi = oi_b.get(sim, 0) * cena, oi_m.get(sim, 0) * cena
            b_fv, m_fv = vol_fb.get(sim, 0), vol_fm.get(sim, 0)
            b_sv, m_sv = vol_sb.get(sim, 0), vol_sm.get(sim, 0)
            inf = (bf_pari.get(sim) or mf_pari.get(sim) or ms_pari.get(sim) or {}).get("info", {})
            kovanci[sim] = {
                "tip": doloci_tip_sredstva(sim, inf), "cena": cena,
                "bin_fund": fund_b.get(sim), "mexc_fund": fund_m.get(sim),
                "bin_oi": b_oi, "mexc_oi": m_oi, "oi": b_oi + m_oi,
                "bin_fv": b_fv, "mexc_fv": m_fv, "fv": b_fv + m_fv,
                "bin_sv": b_sv, "mexc_sv": m_sv, "sv": b_sv + m_sv,
                "na_b": na_b, "na_mf": na_mf, "na_ms": na_ms,
                "ccxt_b": bf_pari[sim]["symbol"] if na_b else None,
                "ccxt_mf": mf_pari[sim]["symbol"] if na_mf else None,
                "ccxt_ms": ms_pari[sim]["symbol"] if na_ms else None,
            }

        if nacin_trga == "FUTURES":
            likvidni = [s for s, p in kovanci.items() if (p["na_mf"] or p["na_b"])]
        else:
            likvidni = [s for s, p in kovanci.items() if p["na_ms"] and not p["na_mf"] and not p["na_b"]]


        analiza = {s: {} for s in likvidni}
        stevec = {"n": 0, "tot": len(likvidni)}
        semafor = asyncio.Semaphore(18)

        def vwap_iz_vrstic(vrstice_ohlcv):
            if not vrstice_ohlcv:
                return None
            zadnji_ts = int(next(iter(vrstice_ohlcv[-1])))
            zacetek_dneva = (zadnji_ts // 86_400_000) * 86_400_000
            vsota_pv, vsota_v, zadnja_c = 0.0, 0.0, 0.0
            for r in vrstice_ohlcv:
                ts, o_v, h_v, l_v, c_v, v_v = r
                zadnja_c = float(c_v)
                if int(ts) >= zacetek_dneva:
                    tp = (float(h_v) + float(l_v) + zadnja_c) / 3.0
                    vsota_pv += tp * float(v_v)
                    vsota_v += float(v_v)
            if vsota_v <= 0:
                return None
            vw = vsota_pv / vsota_v
            return round(((zadnja_c - vw) / vw) * 100.0, 2) if vw > 0 else None

        async def prenesi_ohlcv(p, tf, limit):
            for borza, kljuc in ((mexc_fut, "ccxt_mf"), (bin_fut, "ccxt_b"), (mexc_spot, "ccxt_ms")):
                if p.get(kljuc):
                    try:
                        data = await borza.fetch_ohlcv(p[kljuc], timeframe=tf, limit=limit)
                        if data:
                            odp, zap, vol = [], [], []
                            for r in data:
                                ts, o_v, h_v, l_v, c_v, v_v = r
                                odp.append(float(o_v))
                                zap.append(float(c_v))
                                vol.append(float(v_v) * float(c_v))
                            return zap, odp, vol, data
                    except Exception:
                        pass
            return [], [], [], []

        async def obdelaj(sim):
            async with semafor:
                p, pod = kovanci[sim], analiza[sim]
                c1h, o1h, v1h, raw1h = await prenesi_ohlcv(p, "1h", 340)
                if c1h:
                    pod["tf_1h"] = analiziraj_tf(c1h, v1h, z_oscilatorji=True)
                    pod["sv_1h"] = prestej_svecke(o1h, c1h)
                    pod["vwap_1h"] = vwap_iz_vrstic(raw1h)
                    if len(c1h) >= 2:
                        pod["p_1h"] = izracunaj_pct(c1h[-1], c1h[-2])
                    for u in (4, 12, 24, 48, 72, 120, 168):
                        if len(c1h) > u:
                            pod[f"p_{u}h"] = izracunaj_pct(c1h[-1], c1h[-(u + 1)])
                    c4h, o4h, v4h = [c1h[i + 3] for i in range(0, len(c1h) - 3, 4)], [o1h[i] for i in range(0, len(c1h) - 3, 4)], [sum(v1h[i:i + 4]) for i in range(0, len(c1h) - 3, 4)]
                    if len(c4h) >= 25:
                        pod["tf_4h"] = analiziraj_tf(c4h, v4h, z_oscilatorji=True)
                        pod["sv_4h"] = prestej_svecke(o4h, c4h)

                c15, o15, _, raw15 = await prenesi_ohlcv(p, "15m", 160)
                if c15:
                    pod["tf_15m"] = analiziraj_tf(c15, z_oscilatorji=True)
                    pod["sv_15m"] = prestej_svecke(o15, c15)
                    pod["vwap_15m"] = vwap_iz_vrstic(raw15)
                    if len(c15) >= 2:
                        pod["p_15m"] = izracunaj_pct(c15[-1], c15[-2])

                if max(p["oi"], p["fv"], p["sv"]) >= 5_000_000 or pod.get("tf_1h", {}).get("preboj") == 1:
                    _, _, _, raw1m = await prenesi_ohlcv(p, "1m", 120)
                    if raw1m:
                        pod["vwap_1m"] = vwap_iz_vrstic(raw1m)

                c1d, o1d, v1d, raw1d = await prenesi_ohlcv(p, "1d", 220)
                if c1d:
                    if raw1d and len(raw1d) > 0:
                        pod["lansiran_borza"] = datetime.fromtimestamp(float(raw1d[0][0]) / 1000.0).strftime("%Y / %m / %d") + ("+" if len(raw1d) >= 219 else "")
                    tf1d = analiziraj_tf(c1d, v1d, z_oscilatorji=True)
                    pod["tf_1d"] = tf1d
                    pod["sv_1d"] = prestej_svecke(o1d, c1d)
                    if len(v1d) >= 12:
                        pod["avg_vol_3d"] = round(float(np.mean(v1d[-4:-1])) / 1e6, 2)
                        pod["avg_vol_5d"] = round(float(np.mean(v1d[-6:-1])) / 1e6, 2)
                        pod["avg_vol_10d"] = round(float(np.mean(v1d[-11:-1])) / 1e6, 2)
                    cz = c1d[-1]
                    pod["d_hma9"] = izracunaj_pct(cz, tf1d["hma9"]) if not np.isnan(tf1d["hma9"]) else None
                    pod["d_hma21"] = izracunaj_pct(cz, tf1d["hma21"]) if not np.isnan(tf1d["hma21"]) else None
                    s1d = pd.Series(c1d)
                    w9, w21 = izracunaj_hma_serija(s1d, 63).iloc[-1], izracunaj_hma_serija(s1d, 147).iloc[-1]
                    pod["w_hma9"] = izracunaj_pct(cz, w9) if not np.isnan(w9) else None
                    pod["w_hma21"] = izracunaj_pct(cz, w21) if not np.isnan(w21) else None
                    d_e200 = float(s1d.ewm(span=200, adjust=False).mean().iloc[-1]) if len(s1d) >= 150 else np.nan
                    w_e30 = float(s1d.ewm(span=210, adjust=False).mean().iloc[-1]) if len(s1d) >= 150 else np.nan
                    pod["d_ema200"] = izracunaj_pct(cz, d_e200) if not np.isnan(d_e200) else None
                    pod["w_ema30"] = izracunaj_pct(cz, w_e30) if not np.isnan(w_e30) else None
                    c1w_list = c1d[::-7][::-1]
                    v1w_list = [sum(v1d[max(0, len(v1d) - (i + 1) * 7):len(v1d) - i * 7]) for i in range(len(c1w_list))][::-1] if v1d else None
                    pod["tf_1w"] = analiziraj_tf(c1w_list, v1w_list, z_oscilatorji=False)
                    c1w_s = pd.Series(c1d[::-7][::-1])
                    if len(c1w_s) >= 20:
                        _, _, wsk, wsd = izracunaj_rsi_in_stoch(c1w_s)
                        pod["w_stoch_k"] = wsk
                        pod["w_stoch_d"] = wsd
                if p["na_b"] and nacin_trga == "FUTURES":
                    async with sem_bin:
                        try:
                            oih = await bin_fut.fetch_open_interest_history(p["ccxt_b"], timeframe="1h", limit=175)
                            vals = [float(x.get("openInterestValue") or 0) for x in oih]
                            for u in (4, 24, 72, 168):
                                if len(vals) > u:
                                    pod[f"oi_{u}h"] = izracunaj_pct(vals[-1], vals[-(u + 1)])
                        except Exception:
                            pass

                stevec["n"] += 1
                if status_cb and (stevec["n"] % 40 == 0 or stevec["n"] == stevec["tot"]):
                    status_cb(f"Analiziram indikatorje ({nacin_trga}): {stevec['n']} / {stevec['tot']}...")

        await asyncio.gather(*(obdelaj(s) for s in likvidni))

        vrstice = []
        for sim, pod in kovanci.items():
            if nacin_trga == "FUTURES" and not (pod["na_mf"] or pod["na_b"]):
                continue
            if nacin_trga == "SPOT_ONLY" and (pod["na_mf"] or pod["na_b"] or not pod["na_ms"]):
                continue

            a = analiza.get(sim, {})
            tf15, tf1h, tf4h, tf1d = a.get("tf_15m", {}), a.get("tf_1h", {}), a.get("tf_4h", {}), a.get("tf_1d", {})
            tocke = 0
            if tf1h.get("preboj") == 1:
                tocke += 30
            if (tf1h.get("squeeze") or 99) <= 2.5:
                tocke += 15
            rv1h = tf1h.get("rvol") or 0
            tocke += 20 if rv1h >= 2.0 else (12 if rv1h >= 1.4 else 0)
            o1h = tf1h.get("order", "")
            tocke += 15 if o1h.startswith("P > H21 > E21 > E50") else (8 if o1h.startswith("P > H21") else 0)
            if tf4h.get("order", "").startswith("P > H21"):
                tocke += 10
            if (tf1h.get("stoch_k") or 0) > (tf1h.get("stoch_d") or 100):
                tocke += 5
            if (a.get("sv_1h") or 0) >= 2:
                tocke += 5

            osnova_sim = sim[:-4] if sim.endswith("USDT") else sim
            cista_osnova = osnova_sim
            for pref in ("1000000", "10000", "1000", "1M"):
                if osnova_sim.startswith(pref) and len(osnova_sim) > len(pref) + 1:
                    cista_osnova = osnova_sim[len(pref):]
                    break

            mexc_sim = osnova_sim + "_USDT"
            mexc_spot_sim = cista_osnova + "_USDT"
            ima_spot = pod["na_ms"] or (kovanci.get(cista_osnova + "USDT", {}).get("na_ms", False))

            tv_sim = "MEXC:" + sim + (".P" if pod["na_mf"] else "")
            deli_tv = ["https:", "", www + ".tradingview.com", "chart"]
            if TV_LAYOUT_ID:
                deli_tv.append(TV_LAYOUT_ID)
            deli_tv.append("?symbol=" + tv_sim)

            rsi_1h, rsi_ma_1h = tf1h.get("rsi"), tf1h.get("rsi_ma")
            rsi_status = ("NAD MA" if rsi_1h > rsi_ma_1h else "POD MA") if (rsi_1h is not None and rsi_ma_1h is not None) else "—"

            cmc_info = cmc_podatki.get(cista_osnova.upper(), {})
            cmc_slug = cmc_info.get("slug", cista_osnova.lower())
            mcap_val = cmc_info.get("mcap")
            vol_mcap = round(((pod["fv"] + pod["sv"]) / (mcap_val * 1e6)) * 100.0, 2) if mcap_val and mcap_val > 0 else None

            vrstice.append({
                "Kovanec": sim, "Tip": pod["tip"],
                "Graf": "/".join(deli_tv),
                "MEXC Fut": "/".join(["https:", "", www + ".mexc.com", "futures", mexc_sim]) if pod["na_mf"] else None,
                "MEXC Spot": "/".join(["https:", "", www + ".mexc.com", "exchange", mexc_spot_sim]) if ima_spot else None,
                "CMC": "/".join(["https:", "", "coinmarketcap.com", "currencies", cmc_slug, "#markets"]),
                "CMC Rank": cmc_info.get("rank"),
                "Market Cap (M $)": mcap_val,
                "Vol / Mkt Cap %": vol_mcap,
                "Lansiran": cmc_info.get("lansiran") if (cmc_info.get("lansiran") and cmc_info.get("lansiran") != "—") else a.get("lansiran_borza", "—"),
                "Top Priložnost": min(100, tocke),
                "Preboj 1H": "DA" if tf1h.get("preboj") == 1 else "NE",
                "Cena ($)": pod["cena"],
                "VWAP 1m %": a.get("vwap_1m"),
                "VWAP 15m %": a.get("vwap_15m"),
                "VWAP 1H %": a.get("vwap_1h"),
                "Od EMA21 %": round(((pod["cena"] - tf1h.get("ema21")) / tf1h.get("ema21")) * 100.0, 2) if (pod.get("cena") and tf1h.get("ema21")) else None,
                "Stoch K (15m)": tf15.get("stoch_k"), "Stoch D (15m)": tf15.get("stoch_d"),
                "Stoch (15m)": ("K > D" if (tf15.get("stoch_k") or 0) > (tf15.get("stoch_d") or 100) else "K < D") if tf15.get("stoch_k") is not None else "—",
                "Stoch K (1H)": tf1h.get("stoch_k"), "Stoch D (1H)": tf1h.get("stoch_d"),
                "Stoch (1H)": ("K > D" if (tf1h.get("stoch_k") or 0) > (tf1h.get("stoch_d") or 100) else "K < D") if tf1h.get("stoch_k") is not None else "—",
                "Stoch K (4H)": tf4h.get("stoch_k"), "Stoch D (4H)": tf4h.get("stoch_d"),
                "Stoch (4H)": ("K > D" if (tf4h.get("stoch_k") or 0) > (tf4h.get("stoch_d") or 100) else "K < D") if tf4h.get("stoch_k") is not None else "—",
                "Stoch K (1D)": tf1d.get("stoch_k"), "Stoch D (1D)": tf1d.get("stoch_d"),
                "Stoch (1D)": ("K > D" if (tf1d.get("stoch_k") or 0) > (tf1d.get("stoch_d") or 100) else "K < D") if tf1d.get("stoch_k") is not None else "—",
                "Stoch K (1W)": a.get("w_stoch_k"), "Stoch D (1W)": a.get("w_stoch_d"),
                "Stoch (1W)": ("K > D" if (a.get("w_stoch_k") or 0) > (a.get("w_stoch_d") or 100) else "K < D") if a.get("w_stoch_k") is not None else "-",
                "RSI (15m)": tf15.get("rsi"), "RSI MA (15m)": tf15.get("rsi_ma"),
                "RSI Status (15m)": ("NAD MA" if (tf15.get("rsi") or 0) > (tf15.get("rsi_ma") or 999) else "POD MA") if tf15.get("rsi") is not None else "—",
                "RSI (1H)": rsi_1h, "RSI MA (1H)": rsi_ma_1h, "RSI Status": rsi_status,
                "RSI (4H)": tf4h.get("rsi"), "RSI MA (4H)": tf4h.get("rsi_ma"),
                "RSI Status (4H)": ("NAD MA" if (tf4h.get("rsi") or 0) > (tf4h.get("rsi_ma") or 999) else "POD MA") if tf4h.get("rsi") is not None else "—",
                "RSI (1D)": tf1d.get("rsi"), "RSI MA (1D)": tf1d.get("rsi_ma"),
                "RSI Status (1D)": ("NAD MA" if (tf1d.get("rsi") or 0) > (tf1d.get("rsi_ma") or 999) else "POD MA") if tf1d.get("rsi") is not None else "—",

                "RVOL 1H": tf1h.get("rvol"), "RVOL 4H": tf4h.get("rvol"), "RVOL 1D": tf1d.get("rvol"),
                "Avg Vol 3d (M $)": a.get("avg_vol_3d"), "Avg Vol 5d (M $)": a.get("avg_vol_5d"), "Avg Vol 10d (M $)": a.get("avg_vol_10d"),
                "Sveče 15m": a.get("sv_15m", 0), "Sveče 1H": a.get("sv_1h", 0), "Sveče 4H": a.get("sv_4h", 0), "Sveče 1D": a.get("sv_1d", 0),
                "Bin Funding %": pod["bin_fund"], "MEXC Funding %": pod["mexc_fund"],
                "Bin OI (M $)": round(pod["bin_oi"] / 1e6, 2), "MEXC OI (M $)": round(pod["mexc_oi"] / 1e6, 2), "Skupni OI (M $)": round(pod["oi"] / 1e6, 2),
                "Bin Spot Vol (M $)": round(pod["bin_sv"] / 1e6, 2), "MEXC Spot Vol (M $)": round(pod["mexc_sv"] / 1e6, 2), "Skupni Spot Vol (M $)": round(pod["sv"] / 1e6, 2),
                "Skupni Fut Vol (M $)": round(pod["fv"] / 1e6, 2),
                "Squeeze 15m %": tf15.get("squeeze"),
                "Squeeze 1H %": tf1h.get("squeeze"),
                "Squeeze 4H %": tf4h.get("squeeze"),
                "Squeeze 1D %": tf1d.get("squeeze"),
                "Squeeze 1W %": pod.get("tf_1w", {}).get("squeeze"),
                "HMA-MAs Stisnjenost 15m %": tf15.get("squeeze_hma_ma"),
                "HMA-MAs Stisnjenost 1H %": tf1h.get("squeeze_hma_ma"),
                "HMA-MAs Stisnjenost 4H %": tf4h.get("squeeze_hma_ma"),
                "HMA-MAs Stisnjenost 1D %": tf1d.get("squeeze_hma_ma"),
                "HMA-MAs Stisnjenost 1W %": pod.get("tf_1w", {}).get("squeeze_hma_ma"),
                "Od VWMA21 1H %": izracunaj_pct(pod.get("cena"), tf1h.get("vwma21")) if not np.isnan(tf1h.get("vwma21", np.nan)) else None,
                "Od VWMA21 4H %": izracunaj_pct(pod.get("cena"), tf4h.get("vwma21")) if not np.isnan(tf4h.get("vwma21", np.nan)) else None,
                "Od VWMA21 24h (1D) %": izracunaj_pct(pod.get("cena"), tf1d.get("vwma21")) if not np.isnan(tf1d.get("vwma21", np.nan)) else None,
                "Od VWMA21 168h (1W) %": izracunaj_pct(pod.get("cena"), pod.get("tf_1w", {}).get("vwma21")) if not np.isnan(pod.get("tf_1w", {}).get("vwma21", np.nan)) else None,
                "VWMA21 Struktura 1H": tf1h.get("vwma_struktura", "—"),
                "VWMA21 Struktura 4H": tf4h.get("vwma_struktura", "—"),
                "VWMA21 Struktura 24h (1D)": tf1d.get("vwma_struktura", "—"),
                "VWMA21 Struktura 168h (1W)": pod.get("tf_1w", {}).get("vwma_struktura", "—"),
                "Stoch K>D 15m": ("✅ K>D" if (tf15.get("stoch_k") is not None and tf15.get("stoch_d") is not None and tf15.get("stoch_k") > tf15.get("stoch_d")) else ("🔻 K<D" if (tf15.get("stoch_k") is not None and tf15.get("stoch_d") is not None) else "—")),
                "Stoch K>D 1H": ("✅ K>D" if (tf1h.get("stoch_k") is not None and tf1h.get("stoch_d") is not None and tf1h.get("stoch_k") > tf1h.get("stoch_d")) else ("🔻 K<D" if (tf1h.get("stoch_k") is not None and tf1h.get("stoch_d") is not None) else "—")),
                "Stoch K>D 4H": ("✅ K>D" if (tf4h.get("stoch_k") is not None and tf4h.get("stoch_d") is not None and tf4h.get("stoch_k") > tf4h.get("stoch_d")) else ("🔻 K<D" if (tf4h.get("stoch_k") is not None and tf4h.get("stoch_d") is not None) else "—")),
                "Stoch K>D 1D": ("✅ K>D" if (tf1d.get("stoch_k") is not None and tf1d.get("stoch_d") is not None and tf1d.get("stoch_k") > tf1d.get("stoch_d")) else ("🔻 K<D" if (tf1d.get("stoch_k") is not None and tf1d.get("stoch_d") is not None) else "—")),
                "_ma_raw": {"15m": tf15, "1H": tf1h, "4H": tf4h, "1D": tf1d, "1W": pod.get("tf_1w", {})},
                "Order 15m": tf15.get("order", "—"), "Order 1H": tf1h.get("order", "—"), "Order 4H": tf4h.get("order", "—"), "Order 1D": tf1d.get("order", "—"),
                "1D HMA9 %": a.get("d_hma9"), "1D HMA21 %": a.get("d_hma21"), "1D EMA50 %": izracunaj_pct(a.get("cena"), tf1d.get("ema50")) if not np.isnan(tf1d.get("ema50", np.nan)) else None, "1D EMA200 %": a.get("d_ema200"), "1W HMA9 %": a.get("w_hma9"), "1W HMA21 %": a.get("w_hma21"), "1W EMA30 %": a.get("w_ema30"), "4H H21>VW21&E50": bool(tf4h.get("h21_nad_vw_e50", False)),
                "Cena 15m %": a.get("p_15m"), "Cena 1h %": a.get("p_1h"), "Cena 4h %": a.get("p_4h"), "Cena 24h %": a.get("p_24h"), "Cena 48h %": a.get("p_48h"), "Cena 72h %": a.get("p_72h"), "Cena 120h %": a.get("p_120h"),
                "OI 4h %": a.get("oi_4h"), "OI 24h %": a.get("oi_24h"), "OI 72h %": a.get("oi_72h"), "OI 168h %": a.get("oi_168h"),
            })
        return pd.DataFrame(vrstice)
    finally:
        await asyncio.gather(bin_fut.close(), bin_spot.close(), mexc_fut.close(), mexc_spot.close())

def preveri_in_sprozi_alarme(df, cfg):
    if "poslani_alarmi" not in st.session_state:
        st.session_state["poslani_alarmi"] = set()
    novi_zadetki = []
    for al in cfg.get("alarmi", []):
        if not al.get("aktiven"):
            continue
        sub = df.copy()
        tf_col = al.get("tf_cena", "Cena 1h %")
        if tf_col in sub.columns:
            sub = sub[sub[tf_col].fillna(-999) >= float(al.get("min_cena_pct", 0))]
        if float(al.get("min_rvol", 0)) > 0:
            sub = sub[sub["RVOL 1H"].fillna(0) >= float(al["min_rvol"])]
        if al.get("samo_preboj"):
            sub = sub[sub["Preboj 1H"] == "DA"]
        if al.get("stoch_k_nad_d"):
            sub = sub[sub["Stoch K (1H)"].fillna(0) > sub["Stoch D (1H)"].fillna(100)]
        if al.get("rsi_nad_ma"):
            sub = sub[sub["RSI Status"] == "NAD MA"]
        for _, row in sub.iterrows():
            kljuc = f"{al['ime']}_{row['Kovanec']}_{datetime.now().strftime('%Y-%m-%d_%H')}"
            if kljuc not in st.session_state["poslani_alarmi"]:
                st.session_state["poslani_alarmi"].add(kljuc)
                novi_zadetki.append((al["ime"], row["Kovanec"], row["Cena ($)"], row.get(tf_col), row.get("RVOL 1H")))
    if novi_zadetki:
        if cfg.get("zvok_vklopljen", True):
            predvajaj_alarm_zvok()
        sporocila = [f"🔔 [{ime_al}] {sim} | ${cena:.4f} | {chg:+.2f}% | RVOL: {rv}" for ime_al, sim, cena, chg, rv in novi_zadetki[:15]]
        for s_txt in sporocila:
            st.toast(s_txt, icon="🚨")
        besedilo_al = "🚀 SUPER SCREENER ALARM:\n\n" + "\n".join(sporocila)
        poslji_telegram(cfg.get("tg_token", ""), cfg.get("tg_chat_id", ""), besedilo_al)
        poslji_gmail(cfg.get("gmail_user", ""), cfg.get("gmail_app_pass", ""), cfg.get("gmail_to", ""), f"Super Screener - Alarm ({len(novi_zadetki)} zadetkov)", besedilo_al)

        zgod_dat = "zgodovina_alarmov.json"
        stara_zg = []
        if os.path.exists(zgod_dat):
            try:
                with open(zgod_dat, "r", encoding="utf-8") as f:
                    stara_zg = json.load(f)
            except Exception:
                pass
        zdaj_str = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
        for ime_al, sim, cena, chg, rv in novi_zadetki:
            stara_zg.insert(0, {
                "Čas": zdaj_str,
                "Alarm": ime_al,
                "Kovanec": sim,
                "Cena ($)": cena,
                "Premik %": round(float(chg or 0), 2),
                "RVOL 1H": rv
            })
        with open(zgod_dat, "w", encoding="utf-8") as f:
            json.dump(stara_zg[:200], f, ensure_ascii=False, indent=2)

    return novi_zadetki

WATCHLIST_DAT = "watchlists.json"
MEXC_ZNANI_DAT = "mexc_fut_znani.json"


def posodobi_nove_mexc_fut(trenutni_mexc_fut_simboli):
    danes = datetime.now().strftime("%Y-%m-%d")
    je_prvic = not os.path.exists(MEXC_ZNANI_DAT)
    znani = {}
    if not je_prvic:
        try:
            with open(MEXC_ZNANI_DAT, "r", encoding="utf-8") as f:
                znani = json.load(f)
        except Exception:
            znani = {}
    spremenjeno = False
    datum_za_nove = "2026-12-01" if je_prvic else danes
    for sim in trenutni_mexc_fut_simboli:
        s_up = str(sim).strip().upper()
        if s_up and s_up not in znani:
            znani[s_up] = datum_za_nove
            spremenjeno = True
    if spremenjeno or je_prvic:
        try:
            with open(MEXC_ZNANI_DAT, "w", encoding="utf-8") as f:
                json.dump(znani, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
    novi_90d = {}
    for sim, dt_str in znani.items():
        if dt_str >= "2026-12-02":
            try:
                dni_od = (datetime.now() - datetime.strptime(dt_str, "%Y-%m-%d")).days
                if 0 <= dni_od <= 90:
                    novi_90d[sim] = max(0, 90 - dni_od)
            except Exception:
                pass
    return novi_90d


def nalozi_watchliste():
    data = {"⭐ Moja glavna Watchlista": ["BTCUSDT", "ETHUSDT", "SOLUSDT"]}
    if os.path.exists(WATCHLIST_DAT):
        try:
            with open(WATCHLIST_DAT, "r", encoding="utf-8") as f:
                nal = json.load(f)
                if isinstance(nal, dict) and nal:
                    data = nal
        except Exception:
            pass

    odprti, zaprti = [], []
    if os.path.exists("moji_tradei_journal.json"):
        try:
            with open("moji_tradei_journal.json", "r", encoding="utf-8") as f:
                j_seznam = json.load(f)
            odprti_set = {str(t.get("kovanec", "")).strip().upper() for t in j_seznam if str(t.get("status", "")).upper() in ("ODPRT", "ODPRTO", "OPEN") and t.get("kovanec")}
            zaprti_set = {str(t.get("kovanec", "")).strip().upper() for t in j_seznam if str(t.get("status", "")).upper() in ("ZAPRT", "ZAPRTO", "PRODANO", "CLOSED") and t.get("kovanec") and str(t.get("kovanec", "")).strip().upper() not in odprti_set}
            odprti = sorted(odprti_set)
            zaprti = sorted(zaprti_set)
        except Exception:
            pass

    novi_90d = posodobi_nove_mexc_fut([])
    data["🟢 Aktivni Tradei"] = odprti
    data["🔴 Prodani / Zaključeni"] = zaprti
    data["🆕 Novo na MEXC Fut (90 dni)"] = sorted(novi_90d.keys())
    return data


def shrani_watchliste(wl_dict):
    cisti = {k: v for k, v in wl_dict.items() if k not in ("🟢 Aktivni Tradei", "🔴 Prodani / Zaključeni", "🆕 Novo na MEXC Fut (90 dni)")}
    with open(WATCHLIST_DAT, "w", encoding="utf-8") as f:
        json.dump(cisti, f, ensure_ascii=False, indent=2)


cfg = nalozi_nastavitve()


BRG_DARK = "#002B17"
BRG_MID = "#004225"
BRG_BORDER = "#1E6B47"
BRG_TEXT = "#76B893"

ZELENA_RAKETA_SVG = f"""<svg width="22" height="22" viewBox="0 0 24 24" fill="none" xmlns="http://w3.org" style="vertical-align:middle; margin-right:6px;">
<path d="M13.5 2C13.5 2 18.5 3.5 20.5 9.5C21.5 12.5 19.5 16.5 16.5 18.5L14.5 21.5L12.5 18.5H9.5L6.5 21.5L4.5 18.5C2.5 16.5 2.5 12.5 4.5 9.5C7.5 4.5 13.5 2 13.5 2Z" fill="{BRG_MID}" stroke="{BRG_TEXT}" stroke-width="1.6"/>
<circle cx="13" cy="10" r="2.3" fill="{BRG_TEXT}"/>
</svg>"""

st.markdown(f"""
<style>
header[data-testid="stHeader"] {{ height: 2.0rem !important; background: transparent !important; }}
div.block-container {{ padding-top: 2.2rem !important; padding-bottom: 0.5rem !important; max-width: 99% !important; }}
div[data-testid="stVerticalBlock"] > div {{ gap: 0.35rem !important; }}
button[kind="primary"] {{ background-color: {BRG_MID} !important; border: 1px solid {BRG_TEXT} !important; color: #E8F5E9 !important; font-weight: 700 !important; }}
button[kind="primary"]:hover {{ background-color: #0B5935 !important; border-color: #A5D6A7 !important; }}
button[kind="secondary"] {{ background-color: {BRG_DARK} !important; border: 1px solid {BRG_BORDER} !important; color: #C8E6C9 !important; }}
button[kind="secondary"]:hover {{ background-color: {BRG_MID} !important; border-color: {BRG_TEXT} !important; color: #FFFFFF !important; }}
div[data-baseweb="checkbox"] input:checked + div {{ background-color: {BRG_MID} !important; border-color: {BRG_TEXT} !important; }}
span[data-baseweb="tag"], div[data-baseweb="tag"], [data-testid="stMultiSelectTag"], .stMultiSelect [data-baseweb="tag"] {{ background-color: #1B7A4E !important; border: 1px solid #38B778 !important; color: #E8F5E9 !important; }}
span[data-baseweb="tag"] svg, div[data-baseweb="tag"] svg {{ fill: #E8F5E9 !important; }}
.stTabs [aria-selected="true"] {{ color: {BRG_TEXT} !important; border-bottom-color: {BRG_MID} !important; }}
</style>
""", unsafe_allow_html=True)

if "aktivni_modul" not in st.session_state:
    st.session_state["aktivni_modul"] = "SCREENER"
if "nacin_trga" not in st.session_state:
    st.session_state["nacin_trga"] = "FUTURES"

g1, g2, g_pre, g3, g4, g5, g6, g7, g8 = st.columns([2.0, 1.0, 1.15, 1.05, 1.25, 1.15, 0.9, 1.0, 0.9])
with g1:
    st.markdown(f"<div style='font-size:19px; font-weight:700; padding-top:4px; color:{BRG_TEXT};'>{ZELENA_RAKETA_SVG}Super Screener PRO</div>", unsafe_allow_html=True)
with g2:
    if st.button("🔎 Screener", type="primary" if st.session_state["aktivni_modul"] == "SCREENER" else "secondary", use_container_width=True):
        st.session_state["aktivni_modul"] = "SCREENER"
        st.rerun()
with g_pre:
    if st.button("🎯 Preset", type="primary" if st.session_state["aktivni_modul"] == "PRESET" else "secondary", use_container_width=True):
        st.session_state["aktivni_modul"] = "PRESET"
        st.rerun()
with g3:
    if st.button("🧮 Kalkulator", type="primary" if st.session_state["aktivni_modul"] == "KALKULATOR" else "secondary", use_container_width=True):
        st.session_state["aktivni_modul"] = "KALKULATOR"
        st.rerun()
with g4:
    if st.button("💼 Tradei & Journal", type="primary" if st.session_state["aktivni_modul"] == "TRADEI" else "secondary", use_container_width=True):
        st.session_state["aktivni_modul"] = "TRADEI"
        st.rerun()
with g5:
    if st.button("📰 Dnevno Poročilo", type="primary" if st.session_state["aktivni_modul"] == "POROCILO" else "secondary", use_container_width=True):
        st.session_state["aktivni_modul"] = "POROCILO"
        st.rerun()
with g6:
    if st.button("🔔 Alarmi", type="primary" if st.session_state["aktivni_modul"] == "ALARMI" else "secondary", use_container_width=True):
        st.session_state["aktivni_modul"] = "ALARMI"
        st.rerun()
with g7:
    moznosti_avto = list((0, 5, 15, 30, 60))
    tren_avto = cfg.get("avto_osvezi_min", 0)
    idx_avto = moznosti_avto.index(tren_avto) if tren_avto in moznosti_avto else 0
    avto_min = st.selectbox("Avto", moznosti_avto, index=idx_avto, label_visibility="collapsed", format_func=lambda x: "⏱️ Ročno" if x == 0 else f"⏱️ {x} min")
    if avto_min != tren_avto:
        cfg["avto_osvezi_min"] = avto_min
        shrani_nastavitve(cfg)
with g8:
    osvezi_btn = st.button("🔄 Osveži", type="primary", use_container_width=True)

if avto_min > 0:
    components.html(f"<script>setTimeout(function(){{window.parent.location.reload();}}, {avto_min * 60 * 1000});</script>", height=0)

t1, t2, t3 = st.columns([1.6, 1.8, 6.6])
with t1:
    if st.button("⚡ Futures / Perps", type="primary" if st.session_state["nacin_trga"] == "FUTURES" else "secondary", use_container_width=True):
        if st.session_state["nacin_trga"] != "FUTURES":
            st.session_state["nacin_trga"] = "FUTURES"
            st.session_state.pop("df", None)
            st.rerun()
with t2:
    if st.button("💰 MEXC Samo Spot", type="primary" if st.session_state["nacin_trga"] == "SPOT_ONLY" else "secondary", use_container_width=True):
        if st.session_state["nacin_trga"] != "SPOT_ONLY":
            st.session_state["nacin_trga"] = "SPOT_ONLY"
            st.session_state.pop("df", None)
            st.rerun()
def _hitri_live_tick_15s():
    if "df" not in st.session_state or st.session_state["df"].empty:
        return
    try:
        url = "https://mexc.com"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=6) as resp:
            pod = json.loads(resp.read().decode("utf-8"))
        if not pod.get("success") or "data" not in pod:
            return
        mapa = {}
        for item in pod["data"]:
            sym = str(item.get("symbol", "")).replace("_", "")
            if sym:
                mapa[sym] = (
                    float(item.get("lastPrice") or 0),
                    round(float(item.get("riseFallRate") or 0) * 100.0, 2),
                    round(float(item.get("amount24") or 0) / 1_000_000.0, 2),
                )
        df_cur = st.session_state["df"]
        posodobljeno = 0
        for idx, row in df_cur.iterrows():
            k = str(row.get("Kovanec", "")).strip().upper()
            if k in mapa and mapa[k][0] > 0:
                nova_cena, nov_24h, nov_vol = mapa[k]
                df_cur.at[idx, "Cena ($)"] = nova_cena
                if "Cena 24h %" in df_cur.columns:
                    df_cur.at[idx, "Cena 24h %"] = nov_24h
                if "MEXC Fut Vol (M $)" in df_cur.columns:
                    df_cur.at[idx, "MEXC Fut Vol (M $)"] = nov_vol
                posodobljeno += 1
        if posodobljeno > 0:
            st.session_state["df"] = df_cur
            st.session_state["zadnji_cas"] = datetime.now().strftime("%d.%m.%Y %H:%M:%S") + " (⚡ 15s Live)"
            preveri_in_sprozi_alarme(df_cur, cfg)
    except Exception:
        pass


with t3:
    c_info, c_live = st.columns([3.2, 1.3])
    with c_live:
        live_15s = st.toggle("⚡ Živo 15s (Cene)", value=False, help="Vsakih 15 sekund v živo posodobi zadnje cene, 24h % spremembo in preveri alarme brez čakanja na svečke.")
    with c_info:
        if "zadnji_cas" in st.session_state and "df" in st.session_state:
            st.markdown(f"<div style='font-size:13px; padding-top:8px; color:#B0BEC5;'>Način: <b>{st.session_state['nacin_trga']}</b> | Osveženo: <b>{st.session_state['zadnji_cas']}</b> | Parov: <b>{len(st.session_state['df'])}</b></div>", unsafe_allow_html=True)

if live_15s:
    @st.fragment(run_every=15)
    def _fragment_15s():
        _hitri_live_tick_15s()
    _fragment_15s()

cache_dat = f"screener_cache_{st.session_state['nacin_trga']}.pkl"

if "df" not in st.session_state and not osvezi_btn and os.path.exists(cache_dat):
    try:
        st.session_state["df"] = pd.read_pickle(cache_dat)
        cas_mod = datetime.fromtimestamp(os.path.getmtime(cache_dat)).strftime("%d.%m.%Y %H:%M:%S")
        st.session_state["zadnji_cas"] = f"{cas_mod} (iz diska)"
    except Exception:
        pass
if "df" not in st.session_state and not osvezi_btn and os.path.exists("trzni_posnetek.json"):
    try:
        with open("trzni_posnetek.json", "r", encoding="utf-8") as _f:
            _pos = json.load(_f)
        _vrstice = []
        for _it in _pos.get("kovanci", []):
            _k = _it.get("kovanec", "")
            _i1 = _it.get("1h") or {}
            _i4 = _it.get("4h") or {}
            _vrstice.append({
                "Kovanec": _k,
                "Graf": f"https://tradingview.com:{_k}.P",
                "MEXC Fut": f"https://mexc.com{_k.replace('USDT', '_USDT')}",
                "MEXC Spot": f"https://mexc.com{_k.replace('USDT', '_USDT')}",
                "CMC": f"https://coinmarketcap.com{_k.replace('USDT', '').lower()}/",
                "Tip": "CRYPTO",
                "Na MEXC Fut": "DA",
                "Top Priložnost": (30 if _i1.get("preboj") else 0) + (15 if _i1.get("sq_pct", 99) <= 2.5 else 0) + (20 if _i1.get("rvol", 0) >= 2.0 else (12 if _i1.get("rvol", 0) >= 1.4 else 0)) + (15 if _i1.get("trend_gor") else 0) + (10 if _i4.get("trend_gor") else 0) + (5 if _i1.get("stoch_k_nad_d") else 0),
                "Preboj 1H": "DA" if _i1.get("preboj") else "NE",
                "Cena ($)": _it.get("cena", 0),
                "Cena 1h %": _i1.get("chg_pct", 0),
                "Cena 4h %": _i4.get("chg_pct", 0),
                "Cena 24h %": _it.get("chg_24h", 0),
                "Skupni Fut Vol (M $)": round(_it.get("vol_24h", 0) / 1_000_000.0, 2),
                "Skupni OI (M $)": 0.0,
                "RVOL 1H": _i1.get("rvol", 0),
                "RVOL 4H": _i4.get("rvol", 0),
                "Squeeze 1H %": _i1.get("sq_pct", 99),
                "Squeeze 4H %": _i4.get("sq_pct", 99),
                "RSI (1H)": _i1.get("rsi", 50),
                "RSI MA (1H)": _i1.get("rsi_ma", 50),
                "RSI Status": "NAD MA" if _i1.get("rsi_nad_ma") else "POD MA",
                "RSI (4H)": _i4.get("rsi", 50),
                "RSI Status (4H)": "NAD MA" if _i4.get("rsi_nad_ma") else "POD MA",
                "Stoch (1H)": "K > D" if _i1.get("stoch_k_nad_d") else "K < D",
                "Stoch K (1H)": _i1.get("stoch_k", 50),
                "Stoch D (1H)": _i1.get("stoch_d", 50),
                "Stoch K>D 1H": "✅ K>D" if _i1.get("stoch_k_nad_d") else "🔻 K<D",
                "Stoch (4H)": "K > D" if _i4.get("stoch_k_nad_d") else "K < D",
                "Stoch K>D 4H": "✅ K>D" if _i4.get("stoch_k_nad_d") else "🔻 K<D",
                "Order 1H": "P > H21 > E21 > E50" if _i1.get("trend_gor") else "P < H21",
                "Order 4H": "P > H21 > E21 > E50" if _i4.get("trend_gor") else "P < H21",
            })
        if _vrstice:
            st.session_state["df"] = pd.DataFrame(_vrstice)
            st.session_state["zadnji_cas"] = f"{_pos.get('posodobljeno', '')} (⚡ Hitri Oblak Top 100 — klikni Osveži za vseh ~884)"
    except Exception:
        pass

if "df" not in st.session_state or osvezi_btn:
    status_box = st.empty()
    t0 = time.time()
    df_nov = asyncio.run(prenesi_vse_pro(lambda msg: status_box.info(f"⏳ {msg}"), nacin_trga=st.session_state["nacin_trga"]))
    st.session_state["df"] = df_nov
    df_nov.to_pickle(cache_dat)
    st.session_state["zadnji_cas"] = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
    zadetki_al = preveri_in_sprozi_alarme(df_nov, cfg)
    status_box.success(f"✅ Osveženo v {time.time() - t0:.1f} s! Novih alarmov: {len(zadetki_al)}")

modul = st.session_state["aktivni_modul"]

if modul == "SCREENER":
    df = st.session_state["df"].copy()
    st.markdown("""<style>
    [data-baseweb="tag"] { background-color: #00A859 !important; color: white !important; }
    </style>""", unsafe_allow_html=True)

    f1, f2, f3, f4, f5, f6, f7, f8, f9, f10 = st.columns([0.95, 1.0, 0.85, 0.95, 0.95, 1.0, 0.95, 1.05, 0.95, 0.95])
    with f1:
        f_preboj = st.toggle("🔥 Preboj 1H", value=False, help="Squeeze <= 3.0% (snop H21, E21, E50 stisnjen), H21 > E50, H21 raste in Cena > H21.")
    with f2:
        f_rvol = st.toggle("🚀 RVOL 1H ≥ 1.5", value=False, help="Relativni volumen v zadnji uri je vsaj 1.5x nad 20-urnim povprečjem.")
    with f3:
        tf_osc = st.selectbox("TF Osc", ["1H", "15m", "4H", "1D"], label_visibility="collapsed", help="Izberi časovni pas za filtra Stoch K > D in RSI Nad MA.")
    with f4:
        f_stoch = st.toggle(f"📈 Stoch {tf_osc}", value=False, help="Stochastic RSI linija K je nad linijo D (bikovsko križanje/momentum) na izbranem TF.")
    with f5:
        f_rsi_ma = st.toggle(f"🟢 RSI {tf_osc}", value=False, help="RSI (14) je nad svojim 14-periodnim drsečim povprečjem (RSI MA) na izbranem TF.")
    with f6:
        f_vwap = st.toggle("📊 Nad VWAP 1H", value=False, help="Trenutna cena je nad dnevnim volumen-uteženim povprečjem (VWAP 1H > 0%).")
    with f7:
        f_bull = st.toggle("⚡ P > H21 (1H)", value=False, help="Cena na 1H grafu je nad Hull drsečim povprečjem HMA 21.")
    with f8:
        f_zgodnji = st.toggle("🎯 Zgodnji zagon", value=False, help="Idealen zgodnji vstop: cena je blizu EMA21 (-0.5% do +3.0%), še ni pobegnila na 24h (-2% do +7%), je nad VWAP 1H in ima RVOL 1H >= 1.5.")
    with f9:
        valuta_btc = st.toggle("₿ Vrednost v BTC", value=False)
    with f10:
        f_tip = st.selectbox("Tip", ["Vse", "CRYPTO", "STOCK"], label_visibility="collapsed")

    btc_vrstica = df[df["Kovanec"] == "BTCUSDT"]
    btc_cena = float(next(iter(btc_vrstica["Cena ($)"].values))) if not btc_vrstica.empty else 0.0
    if valuta_btc and btc_cena > 0:
        df["Cena ($)"] = (df["Cena ($)"] / btc_cena).round(8)
        for col_p in ("Cena 15m %", "Cena 1h %", "Cena 4h %", "Cena 24h %", "Cena 48h %", "Cena 72h %", "Cena 120h %"):
            btc_chg = next(iter(btc_vrstica[col_p].values))
            if col_p in df.columns and pd.notna(btc_chg):
                df[col_p] = (((1.0 + df[col_p] / 100.0) / (1.0 + btc_chg / 100.0) - 1.0) * 100.0).round(2)

    m1, m2, m3, m4, m5, m6 = st.columns([1.8, 1.4, 1.4, 1.2, 1.2, 3.0])
    with m1:
        iskanje = st.text_input("Išči", placeholder="🔍 Kovanec (ZEC, WIF...)", label_visibility="collapsed")
    with m2:
        filter_lansiran = st.text_input("Lansiran", placeholder="📅 Lansiran (npr. 2026)", label_visibility="collapsed")
    with m3:
        borza = st.selectbox("Borza", ["Vse", "MEXC Futures", "MEXC Spot", "Binance"], label_visibility="collapsed")
    with m4:
        min_top = st.number_input("Min. Top", 0, 100, 0, 10)
    with m5:
        min_oi = st.number_input("Min. OI (M$)", 0.0, 5000.0, 0.0, 0.5)
    with m6:
        pogled = st.selectbox("Hitri pogled stolpcev", ["Osnovni + Oscilatorji & VWAP", "Osnovni + Volumen & CMC", "Osnovni + HMA & Order", "Vsi stolpci (ročni izbor)"], index=3, key="pogled_stolpcev_v2", label_visibility="collapsed")
    st1, st2, st3, st4, st5 = st.columns(5)
    with st1:
        f_st15 = st.selectbox("Stoch 15m:", ["Stoch 15m: Vse", "Stoch 15m: K > D", "Stoch 15m: K < D"], label_visibility="collapsed")
    with st2:
        f_st1h = st.selectbox("Stoch 1H:", ["Stoch 1H: Vse", "Stoch 1H: K > D", "Stoch 1H: K < D"], label_visibility="collapsed")
    with st3:
        f_st4h = st.selectbox("Stoch 4H:", ["Stoch 4H: Vse", "Stoch 4H: K > D", "Stoch 4H: K < D"], label_visibility="collapsed")
    with st4:
        f_st1d = st.selectbox("Stoch 1D:", ["Stoch 1D: Vse", "Stoch 1D: K > D", "Stoch 1D: K < D"], label_visibility="collapsed")
    with st5:
        f_st1w = st.selectbox("Stoch 1W:", ["Stoch 1W: Vse", "Stoch 1W: K > D", "Stoch 1W: K < D"], label_visibility="collapsed")

    vsi_izbirni_stolpci = [c for c in df.columns if c not in ("Kovanec", "Graf", "MEXC Fut", "MEXC Spot", "CMC", "Na MEXC Fut", "Na MEXC Spot", "Na Binance", "_ma_raw")]

    f_col_a, f_col_b = st.columns([1.15, 1.0])
    with f_col_a:
        with st.expander("🔀 Poljubno križanje drsečih sredin (MA Cross)", expanded=False):
            mc1, mc2, mc3, mc4, mc5 = st.columns([0.9, 1.3, 1.6, 1.3, 1.0])
            ma_moznosti = {"Cena (P)": "cena", "HMA 9": "hma9", "HMA 21": "hma21", "EMA 21": "ema21", "EMA 50": "ema50", "EMA 200": "ema200", "VWMA 21": "vwma21"}
            with mc1:
                mc_tf = st.selectbox("Okvir:", ["15m", "1H", "4H", "1D", "1W"], index=1, key="mc_tf")
            with mc2:
                mc_ma1 = st.selectbox("MA 1:", list(ma_moznosti.keys()), index=0, key="mc_ma1")
            with mc3:
                mc_pogoj = st.selectbox("Pogoj:", ["Izklopljeno", "je NAD (>)", "je POD (<)", "Crosses Up (preboj gor)", "Crosses Down (preboj dol)"], index=0, key="mc_pogoj")
            with mc4:
                mc_ma2 = st.selectbox("MA 2:", [k for k in ma_moznosti.keys() if k != "Cena (P)"], index=5, key="mc_ma2")
            with mc5:
                st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
                mc_prikazi_col = st.checkbox("Stolpec %", value=True, key="mc_prikazi_col")

    with f_col_b:
        with st.expander("📐 Filter razvrstitve MA glede na ceno (Order / VWMA)", expanded=False):
            ro1, ro2, ro3 = st.columns([0.9, 1.2, 1.9])
            with ro1:
                ord_tf = st.selectbox("Okvir MA:", ["15m", "1H", "4H", "24h (1D)", "168h (1W)"], index=1, key="ord_tf")
            with ro2:
                ord_tip = st.selectbox("Tip strukture:", ["Order (P, H21, E21, E50, E200)", "VWMA21 Struktura (P, VW21, H21, E21, E50)"], index=1, key="ord_tip")
            with ro3:
                ord_vzorec = st.selectbox(
                    "Razvrstitev:",
                    ["Vse razvrstitve (brez filtra)", "P > VW21 > H21 > E21 > E50", "P > H21 > VW21 > E21 > E50", "P > H21 > E21 > E50", "P > VW21 > H21", "P > VW21", "VW21 > H21 > E21", "VW21 > E50", "P < VW21"],
                    index=0,
                    key="ord_vzorec"
                )

    if mc_pogoj != "Izklopljeno" and "_ma_raw" in df.columns:
        k1, k2 = ma_moznosti[mc_ma1], ma_moznosti[mc_ma2]
        col_ma_diff = f"{mc_ma1} vs {mc_ma2} ({mc_tf}) %"
        def _eval_ma_cross(raw_dict):
            if not isinstance(raw_dict, dict):
                return False, None
            tfd = raw_dict.get(mc_tf, {})
            v1, v2 = tfd.get(k1, np.nan), tfd.get(k2, np.nan)
            v1_p, v2_p = tfd.get(k1 + "_p", np.nan), tfd.get(k2 + "_p", np.nan)
            if v1 is None or v2 is None or np.isnan(v1) or np.isnan(v2) or v2 == 0:
                return False, None
            razlika_pct = round(((v1 - v2) / v2) * 100.0, 2)
            if mc_pogoj == "je NAD (>)":
                return (v1 > v2), razlika_pct
            elif mc_pogoj == "je POD (<)":
                return (v1 < v2), razlika_pct
            elif mc_pogoj == "Crosses Up (preboj gor)":
                return ((not np.isnan(v1_p)) and (not np.isnan(v2_p)) and (v1_p <= v2_p) and (v1 > v2)), razlika_pct
            elif mc_pogoj == "Crosses Down (preboj dol)":
                return ((not np.isnan(v1_p)) and (not np.isnan(v2_p)) and (v1_p >= v2_p) and (v1 < v2)), razlika_pct
            return False, razlika_pct

        rezultati_mc = df["_ma_raw"].apply(_eval_ma_cross)
        df[col_ma_diff] = [r[1] for r in rezultati_mc]
        df = df[[r[0] for r in rezultati_mc]]
        if mc_prikazi_col and col_ma_diff not in vsi_izbirni_stolpci:
            vsi_izbirni_stolpci.insert(0, col_ma_diff)

    if ord_vzorec != "Vse razvrstitve (brez filtra)":
        tf_map_ord = {"15m": "15m", "1H": "1H", "4H": "4H", "24h (1D)": "1D", "168h (1W)": "1W"}
        tf_k = tf_map_ord[ord_tf]
        col_ord = (f"Order {tf_k}" if tf_k != "1W" else "VWMA21 Struktura 168h (1W)") if ord_tip.startswith("Order") else (f"VWMA21 Struktura {ord_tf}" if ord_tf in ("24h (1D)", "168h (1W)") else f"VWMA21 Struktura {tf_k}")
        if col_ord in df.columns:
            df = df[df[col_ord].astype(str).str.contains(ord_vzorec, regex=False, na=False)]
    tv_seti = {
        "Overview": ["CMC Rank", "Market Cap (M $)", "Top Priložnost", "Preboj 1H", "Cena ($)", "Cena 1h %", "Cena 24h %", "Skupni Fut Vol (M $)", "Skupni OI (M $)", "RVOL 1H", "Od VWMA21 1H %"],
        "🚀 Long Setup": ["Top Priložnost", "Preboj 1H", "Cena ($)", "Squeeze 1H %", "HMA-MAs Stisnjenost 1H %", "VWMA21 Struktura 1H", "Stoch K>D 1H", "Stoch K>D 4H", "OI 4h %", "OI 24h %", "Skupni OI (M $)", "RVOL 1H", "MEXC Funding %"],
        "🔻 Short Reversion": ["Cena ($)", "Od VWMA21 1H %", "Od EMA21 %", "Cena 1h %", "Cena 24h %", "RSI (15m)", "RSI (1H)", "Stoch K>D 15m", "Stoch K>D 1H", "Stoch K (1H)", "MEXC Funding %", "Bin Funding %", "OI 4h %", "RVOL 1H"],
        "Squeeze & VWMA": ["Top Priložnost", "Preboj 1H", "Cena ($)", "Squeeze 1H %", "Squeeze 4H %", "HMA-MAs Stisnjenost 1H %", "HMA-MAs Stisnjenost 4H %", "Od VWMA21 1H %", "Od VWMA21 4H %", "Od VWMA21 24h (1D) %", "Od VWMA21 168h (1W) %", "VWMA21 Struktura 1H", "VWMA21 Struktura 4H", "VWMA21 Struktura 24h (1D)", "VWMA21 Struktura 168h (1W)"],
        "Performance": ["Cena ($)", "Cena 15m %", "Cena 1h %", "Cena 4h %", "Cena 24h %", "Cena 48h %", "Cena 72h %", "Cena 120h %", "OI 4h %", "OI 24h %", "OI 72h %", "OI 168h %"],
        "Volume & OI": ["Cena ($)", "Skupni OI (M $)", "Bin OI (M $)", "MEXC OI (M $)", "OI 4h %", "OI 24h %", "Skupni Fut Vol (M $)", "Skupni Spot Vol (M $)", "Vol / Mkt Cap %", "RVOL 1H", "RVOL 4H", "RVOL 1D", "Avg Vol 3d (M $)", "Bin Funding %", "MEXC Funding %"],
        "Oscillators": ["Cena ($)", "Stoch K>D 15m", "Stoch K>D 1H", "Stoch K>D 4H", "Stoch K>D 1D", "RSI (15m)", "RSI (1H)", "RSI MA (1H)", "RSI Status", "RSI (4H)", "RSI Status (4H)", "RSI (1D)", "RSI Status (1D)", "Stoch (15m)", "Stoch (1H)", "Stoch K (1H)", "Stoch D (1H)", "Stoch (4H)", "Stoch (1D)", "Stoch (1W)"],
        "Trend-Following": ["Cena ($)", "Order 15m", "Order 1H", "Order 4H", "Order 1D", "Od EMA21 %", "1D HMA9 %", "1D HMA21 %", "1D EMA50 %", "1D EMA200 %", "1W HMA9 %", "1W HMA21 %", "1W EMA30 %", "4H H21>VW21&E50"],
        "Custom": []
    }

    tv_kategorije = {
        "📌 1. Osnova & CMC": ["⭐ Watchlista", "Tip", "CMC Rank", "Market Cap (M $)", "Vol / Mkt Cap %", "Lansiran", "Top Priložnost", "Preboj 1H", "Cena ($)"],
        "🔥 2. Squeeze & HMA-MAs": ["Squeeze 15m %", "Squeeze 1H %", "Squeeze 4H %", "Squeeze 1D %", "Squeeze 1W %", "HMA-MAs Stisnjenost 15m %", "HMA-MAs Stisnjenost 1H %", "HMA-MAs Stisnjenost 4H %", "HMA-MAs Stisnjenost 1D %", "HMA-MAs Stisnjenost 1W %"],
        "🌊 3. VWMA21 (1H–168h)": ["Od VWMA21 1H %", "Od VWMA21 4H %", "Od VWMA21 24h (1D) %", "Od VWMA21 168h (1W) %", "VWMA21 Struktura 1H", "VWMA21 Struktura 4H", "VWMA21 Struktura 24h (1D)", "VWMA21 Struktura 168h (1W)"],
        "📈 4. Premiki Cena & OI": ["Cena 15m %", "Cena 1h %", "Cena 4h %", "Cena 24h %", "Cena 48h %", "Cena 72h %", "Cena 120h %", "OI 4h %", "OI 24h %", "OI 72h %", "OI 168h %"],
        "💧 5. Likvidnost & Vol": ["Skupni OI (M $)", "Bin OI (M $)", "MEXC OI (M $)", "Skupni Fut Vol (M $)", "Skupni Spot Vol (M $)", "Bin Spot Vol (M $)", "MEXC Spot Vol (M $)", "RVOL 1H", "RVOL 4H", "RVOL 1D", "Avg Vol 3d (M $)", "Avg Vol 5d (M $)", "Avg Vol 10d (M $)", "Bin Funding %", "MEXC Funding %"],
        "📊 6. RSI & VWAP": ["VWAP 1m %", "VWAP 15m %", "VWAP 1H %", "RSI (15m)", "RSI MA (15m)", "RSI Status (15m)", "RSI (1H)", "RSI MA (1H)", "RSI Status", "RSI (4H)", "RSI MA (4H)", "RSI Status (4H)", "RSI (1D)", "RSI MA (1D)", "RSI Status (1D)"],
        "⚡ 7. Stochastic": ["Stoch K>D 15m", "Stoch K>D 1H", "Stoch K>D 4H", "Stoch K>D 1D", "Stoch (15m)", "Stoch K (15m)", "Stoch D (15m)", "Stoch (1H)", "Stoch K (1H)", "Stoch D (1H)", "Stoch (4H)", "Stoch K (4H)", "Stoch D (4H)", "Stoch (1D)", "Stoch K (1D)", "Stoch D (1D)", "Stoch (1W)", "Stoch K (1W)", "Stoch D (1W)"],
        "🧭 8. Order & Sveče": ["Order 15m", "Order 1H", "Order 4H", "Order 1D", "4H H21>VW21&E50", "Sveče 15m", "Sveče 1H", "Sveče 4H", "Sveče 1D"],
        "📐 9. HMA / EMA %": ["Od EMA21 %", "1D HMA9 %", "1D HMA21 %", "1D EMA50 %", "1D EMA200 %", "1W HMA9 %", "1W HMA21 %", "1W EMA30 %"]
    }

    if "tv_aktivni_set" not in st.session_state:
        st.session_state["tv_aktivni_set"] = "Overview"
    if "tv_custom_cols" not in st.session_state:
        st.session_state["tv_custom_cols"] = [c for c in tv_seti["Overview"] if c in vsi_izbirni_stolpci]

    izbrani_set = st.radio("Pogled tabele:", list(tv_seti.keys()), index=list(tv_seti.keys()).index(st.session_state["tv_aktivni_set"]), horizontal=True, label_visibility="collapsed")
    if izbrani_set != st.session_state["tv_aktivni_set"]:
        st.session_state["tv_aktivni_set"] = izbrani_set
        if izbrani_set != "Custom":
            nov_set = [c for c in tv_seti[izbrani_set] if c in vsi_izbirni_stolpci]
            st.session_state["tv_custom_cols"] = nov_set
            for c in vsi_izbirni_stolpci:
                st.session_state[f"chk_col_{c}"] = (c in nov_set)
        st.rerun()

    with st.expander("⚙️ Stolpci (Columns — obkljukaj želene stolpce in klikni 'Potrdi izbor')", expanded=False):
        b_col1, b_col2, b_col3, b_col4 = st.columns([1.3, 1.1, 1.1, 2.5])
        with b_col1:
            potrdi_stolpce = st.button("💾 Potrdi izbor stolpcev", type="primary", use_container_width=True)
        with b_col2:
            if st.button("✅ Izberi vse", use_container_width=True):
                st.session_state["tv_aktivni_set"] = "Custom"
                st.session_state["tv_custom_cols"] = list(vsi_izbirni_stolpci)
                for c in vsi_izbirni_stolpci:
                    st.session_state[f"chk_col_{c}"] = True
                st.rerun()
        with b_col3:
            if st.button("🧹 Počisti na minimum", use_container_width=True):
                st.session_state["tv_aktivni_set"] = "Custom"
                st.session_state["tv_custom_cols"] = ["Cena ($)", "Top Priložnost"]
                for c in vsi_izbirni_stolpci:
                    st.session_state[f"chk_col_{c}"] = c in ("Cena ($)", "Top Priložnost")
                st.rerun()
        with b_col4:
            st.caption("Obkljukaj stolpce v 9 preglednih skupinah in klikni **💾 Potrdi izbor stolpcev**.")

        kat_cols = st.columns(len(tv_kategorije))
        trenutni_set_cols = set(st.session_state["tv_custom_cols"])
        zbrani_iz_chk = []
        for idx_k, (kat_ime, kat_seznam) in enumerate(tv_kategorije.items()):
            with kat_cols[idx_k]:
                st.markdown(f"**{kat_ime}**")
                for col_ime in kat_seznam:
                    if col_ime in vsi_izbirni_stolpci:
                        if st.checkbox(col_ime, value=(col_ime in trenutni_set_cols), key=f"chk_col_{col_ime}"):
                            zbrani_iz_chk.append(col_ime)

        if potrdi_stolpce:
            st.session_state["tv_aktivni_set"] = "Custom"
            st.session_state["tv_custom_cols"] = zbrani_iz_chk if zbrani_iz_chk else ["Cena ($)"]
            st.rerun()

    izbrani_stolpci = [c for c in st.session_state["tv_custom_cols"] if c in vsi_izbirni_stolpci]
    if not izbrani_stolpci:
        izbrani_stolpci = [c for c in tv_seti["Overview"] if c in vsi_izbirni_stolpci]
    if mc_pogoj != "Izklopljeno" and mc_prikazi_col:
        col_ma_diff = f"{mc_ma1} vs {mc_ma2} ({mc_tf}) %"
        if col_ma_diff in df.columns and col_ma_diff not in izbrani_stolpci:
            izbrani_stolpci = [col_ma_diff] + izbrani_stolpci


    if f_preboj:
        df = df[df["Preboj 1H"] == "DA"]
    if f_rvol:
        df = df[df["RVOL 1H"].fillna(0) >= 1.5]
    if f_stoch:
        col_sk, col_sd = f"Stoch K ({tf_osc})", f"Stoch D ({tf_osc})"
        if col_sk in df.columns and col_sd in df.columns:
            df = df[df[col_sk].fillna(0) > df[col_sd].fillna(100)]
    if f_rsi_ma:
        col_rs = "RSI Status" if tf_osc == "1H" else f"RSI Status ({tf_osc})"
        if col_rs in df.columns:
            df = df[df[col_rs] == "NAD MA"]

    if f_vwap:
        df = df[df["VWAP 1H %"].fillna(-999) > 0]
    if f_bull:
        df = df[df["Order 1H"].str.startswith("P > H21", na=False)]
    if f_zgodnji and "Od EMA21 %" in df.columns:
     df = df[
         (df["Od EMA21 %"].fillna(99) >= -0.5) &
         (df["Od EMA21 %"].fillna(99) <= 3.0) &
         (df["Cena 24h %"].fillna(99) >= -2.0) &
         (df["Cena 24h %"].fillna(99) <= 7.0) &
         (df["RVOL 1H"].fillna(0) >= 1.5)
     ]
     if "VWAP 1H %" in df.columns:
         df = df[df["VWAP 1H %"].fillna(-99) > 0]
    if f_tip != "Vse":
        df = df[df["Tip"] == f_tip]
    if iskanje:
        df = df[df["Kovanec"].str.contains(iskanje.strip().upper(), na=False)]
    if filter_lansiran:
        df = df[df["Lansiran"].str.contains(filter_lansiran.strip(), na=False)]
    if borza == "MEXC Futures" and "Na MEXC Fut" in df.columns:
        df = df[df["Na MEXC Fut"] == "DA"]
    elif borza == "MEXC Spot" and "Na MEXC Spot" in df.columns:
        df = df[df["Na MEXC Spot"] == "DA"]
    elif borza == "Binance":
        if "Na Binance" in df.columns:
            df = df[df["Na Binance"] == "DA"]
        elif "Bin OI (M $)" in df.columns:
            df = df[(df["Bin OI (M $)"].fillna(0) > 0) | (df["Bin Spot Vol (M $)"].fillna(0) > 0)]
    if min_top > 0:
        df = df[df["Top Priložnost"] >= min_top]
    if min_oi > 0:
        df = df[df["Skupni OI (M $)"] >= min_oi]
    for f_st, col_st in ((f_st15, "Stoch (15m)"), (f_st1h, "Stoch (1H)"), (f_st4h, "Stoch (4H)"), (f_st1d, "Stoch (1D)"), (f_st1w, "Stoch (1W)")):
        if "K > D" in f_st and col_st in df.columns:
            df = df[df[col_st] == "K > D"]
        elif "K < D" in f_st and col_st in df.columns:
            df = df[df[col_st] == "K < D"]
    df_cel = st.session_state["df"]
    mexc_fut_simboli = df_cel[df_cel["Na MEXC Fut"] == "DA"]["Kovanec"].dropna().tolist() if "Na MEXC Fut" in df_cel.columns else []
    novi_90d_map = posodobi_nove_mexc_fut(mexc_fut_simboli)
    wl_podatki = nalozi_watchliste()
    seznam_imen_wl = list(wl_podatki.keys())
    aktivni_set = set(wl_podatki.get("🟢 Aktivni Tradei", []))
    prodani_set = set(wl_podatki.get("🔴 Prodani / Zaključeni", []))
    def _wl_oznaka(sim):
        s_up = str(sim).strip().upper()
        if s_up in aktivni_set:
            return "🟢 Aktivni"
        if s_up in prodani_set:
            return "🔴 Prodano"
        if s_up in novi_90d_map:
            return f"🆕 Novo ({novi_90d_map[s_up]}d)"
        return "—"
    df["Status WL"] = df["Kovanec"].apply(_wl_oznaka)

    with st.expander("⭐ Watchliste (Ustvari, poimenuj in upravljaj svoje sezname kovancev)", expanded=False):
        wc1, wc2, wc3, wc4, wc5 = st.columns([2.0, 1.3, 2.0, 1.3, 1.4])
        with wc1:
            aktivna_wl = st.selectbox("Izberi Watchlisto za urejanje:", seznam_imen_wl)
        with wc2:
            barva_wl = st.selectbox("Barva (TV):", ["🔴", "🟢", "🟡", "🔵", "🟣", "🟠", "⭐"])
        with wc3:
            novo_ime_wl = st.text_input("Novo ime liste:", placeholder="npr. Zgodnji zagoni...")
        with wc4:
            st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
            if st.button("➕ Ustvari listo", use_container_width=True):
                ime_cisto = f"{barva_wl} {novo_ime_wl.strip()}" if novo_ime_wl.strip() else ""
                if ime_cisto and ime_cisto not in wl_podatki:
                    wl_podatki[ime_cisto] = []
                    shrani_watchliste(wl_podatki)
                    st.rerun()
        with wc5:
            st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
            if st.button("✏️ Preimenuj / Barva", use_container_width=True):
                osnova_imena = novo_ime_wl.strip() if novo_ime_wl.strip() else aktivna_wl.split(" ", 1)[-1]
                ime_cisto = f"{barva_wl} {osnova_imena}"
                if ime_cisto and ime_cisto != aktivna_wl and ime_cisto not in wl_podatki:
                    wl_podatki[ime_cisto] = wl_podatki.pop(aktivna_wl)
                    shrani_watchliste(wl_podatki)
                    st.rerun()

        vsi_simboli_df = sorted(st.session_state["df"]["Kovanec"].dropna().unique().tolist())
        trenutni_v_wl = [s for s in wl_podatki.get(aktivna_wl, []) if s in vsi_simboli_df]
        izbrani_v_wl = st.multiselect(
            f"Kovanci v listi '{aktivna_wl}' (izberi ali odstrani):",
            options=vsi_simboli_df,
            default=trenutni_v_wl
        )
        wb1, wb2 = st.columns([2, 1])
        with wb1:
            if st.button("💾 Shrani spremembe v tej Watchlisti", type="primary", use_container_width=True):
                wl_podatki[aktivna_wl] = izbrani_v_wl
                shrani_watchliste(wl_podatki)
                st.success(f"✅ Watchlista '{aktivna_wl}' shranjena ({len(izbrani_v_wl)} kovancev)!")
                st.rerun()
        with wb2:
            if len(seznam_imen_wl) > 1 and st.button("🗑️ Izbriši to listo", use_container_width=True):
                del wl_podatki[aktivna_wl]
                shrani_watchliste(wl_podatki)
                st.rerun()

    wf_barva, wf_isk, wf1, wf2 = st.columns([1.2, 1.3, 2.2, 2.3])
    with wf_barva:
        f_wl_barva = st.selectbox("🎨 Barva liste:", ["Vse barve", "🟢", "🔴", "🆕", "🟡", "🔵", "🟣", "🟠", "⭐"], label_visibility="collapsed")
    with wf_isk:
        f_wl_ime = st.text_input("🔍 Ime liste:", placeholder="🔍 Išči Watchlisto...", label_visibility="collapsed")

    filtrirane_wl = seznam_imen_wl
    if f_wl_barva != "Vse barve":
        filtrirane_wl = [ime for ime in filtrirane_wl if f_wl_barva in ime]
    if f_wl_ime.strip():
        filtrirane_wl = [ime for ime in filtrirane_wl if f_wl_ime.strip().lower() in ime.lower()]

    with wf1:
        filter_wl = st.selectbox("⭐ Filtriraj tabelo po Watchlisti:", ["🌐 Vsi kovanci (brez filtra)"] + filtrirane_wl, label_visibility="collapsed")
    with wf2:
        if filter_wl != "🌐 Vsi kovanci (brez filtra)":
            st.info(f"**{filter_wl}** ({len(wl_podatki.get(filter_wl, []))} parov)")

    def oznake_wl(sim):
        najdene = []
        for ime, lst in wl_podatki.items():
            if sim in lst:
                if ime.startswith("🆕") and sim in novi_90d_map:
                    najdene.append(f"🆕 Novo ({novi_90d_map[sim]}d)")
                else:
                    najdene.append(ime)
        return " | ".join(najdene) if najdene else "—"

    df.insert(1, "⭐ Watchlista", df["Kovanec"].apply(oznake_wl))
    if "⭐ Watchlista" not in izbrani_stolpci:
        izbrani_stolpci = ["⭐ Watchlista"] + izbrani_stolpci

    if filter_wl != "🌐 Vsi kovanci (brez filtra)":
        df = df[df["Kovanec"].isin(wl_podatki.get(filter_wl, []))]
    elif f_wl_barva != "Vse barve" or f_wl_ime.strip():
        zdruzeni_pari = set()
        for ime in filtrirane_wl:
            zdruzeni_pari.update(wl_podatki.get(ime, []))
        df = df[df["Kovanec"].isin(zdruzeni_pari)]

    df = df.sort_values(by=["Top Priložnost", "Preboj 1H", "Skupni OI (M $)"], ascending=[False, False, False])
    def formatiraj_top_grafiko(val):
        if pd.isna(val):
            return "—"
        v = int(val)
        if v >= 75:
            return f"🟢 {v}"
        elif v >= 50:
            return f"🟡 {v}"
        elif v >= 30:
            return f"🟠 {v}"
        return f"⚪ {v}"

    sidra = ["Kovanec", "Graf", "MEXC Fut", "MEXC Spot", "CMC"]
    vidni = sidra + [c for c in izbrani_stolpci if c not in sidra]
    df_prikaz = df[vidni].copy()
    if "Top Priložnost" in df_prikaz.columns:
        df_prikaz["Top Priložnost"] = df_prikaz["Top Priložnost"].apply(formatiraj_top_grafiko)

    cap_l, cap_r = st.columns([2.5, 1.5])
    with cap_r:
        omejitev_vrstic = st.radio(
            "Število vrstic:",
            ["Top 100", "Top 250", "Vsi"],
            index=0 if len(df_prikaz) > 150 else 2,
            horizontal=True,
            label_visibility="collapsed",
            help="Top 100 omogoča bliskovito delovanje na telefonu in tablici; izberi 'Vsi' za celoten seznam."
        )
    if omejitev_vrstic == "Top 100":
        df_prikaz = df_prikaz.head(100)
    elif omejitev_vrstic == "Top 250":
        df_prikaz = df_prikaz.head(250)
    with cap_l:
        st.caption(f"Prikazanih instrumentov: **{len(df_prikaz)}** (od skupno {len(df)})")

    with st.expander("ℹ️ Razlaga formul: Kako se izračunajo Top Priložnost (0–100), Preboj 1H in Zgodnji zagon", expanded=False):
        st.markdown("""
* **🏆 Top Priložnost (0–100 točk)** – sestavljena ocena tehničnega momenta in trenda:
  * **+30 točk:** `Preboj 1H = DA` (snop drsečih povprečij je stisnjen in cena prebija navzgor).
  * **+15 točk:** `Squeeze 1H <= 2,5 %` (zelo tesna konsolidacija HMA21, EMA21 in EMA50 pred eksplozijo volatilnosti).
  * **+20 točk:** `RVOL 1H >= 2,0` (močan priliv svežega volumna; če je `RVOL >= 1,4`, dobi **+12 točk**).
  * **+15 točk:** Popoln bikovski vrstni red na 1H (`P > H21 > E21 > E50`; če je samo `P > H21`, dobi **+8 točk**).
  * **+10 točk:** Višji časovni okvir 4H potrjuje smer (`Order 4H` se začne z `P > H21`).
  * **+5 točk:** `Stoch K (1H) > Stoch D (1H)` (aktivni bikovski križ/momentum na Stochastic RSI).
  * **+5 točk:** Vsaj **2 zaporedni zeleni 1H sveči** (`Sveče 1H >= 2`).
  * *Barvni rangi:* **🟢 75–100** (vrhunska postavitev) | **🟡 50–74** (zelo dober setup) | **🟠 30–49** (v razvoju) | **⚪ 0–29** (šibek signal).
* **🔥 Preboj 1H (`DA`):** Snop `HMA21`, `EMA21` in `EMA50` ima razpon **<= 3,0 %**, `HMA21 > EMA50`, `HMA21` narašča glede na prejšnjo uro in `Cena > HMA21`.
* **🎯 Zgodnji zagon (Idealen zgodnji vstop):** Kovanec je še tik ob `EMA 21` (**-0,5 % do +3,0 %**), na `24h` še ni pobegnil (**-2,0 % do +7,0 %**), je že **nad dnevnim VWAP (`> 0 %`)** in ima **RVOL 1H >= 1,5**.
        """)
    pct_stolpci = [
        c for c in df_prikaz.columns
        if c.endswith("%") and not c.startswith("Squeeze") and not c.startswith("HMA-MAs") and c != "Vol / Mkt Cap %"
    ]

    def _barva_pct(val):
        if pd.isna(val) or not isinstance(val, (int, float)):
            return ""
        if val > 0:
            return "color: #16c784; font-weight: 600;"
        elif val < 0:
            return "color: #ea3943; font-weight: 600;"
        return "color: #9ca3af;"

    def _barva_kovanec(val):
        return "color: #facc15; font-weight: 700;"

    df_styled = df_prikaz.style.map(_barva_pct, subset=pct_stolpci) if pct_stolpci else df_prikaz.style
    if "Kovanec" in df_prikaz.columns:
        df_styled = df_styled.map(_barva_kovanec, subset=["Kovanec"])

    st.dataframe(
        df_styled,
        use_container_width=True,
        height=740,
        hide_index=True,
        column_config={
            "Kovanec": st.column_config.TextColumn("Kovanec", pinned=True),
            "Graf": st.column_config.LinkColumn("TV", display_text="📈 Graf", pinned=True),
            "MEXC Fut": st.column_config.LinkColumn("Fut", display_text="⚡ Fut", pinned=True),
            "MEXC Spot": st.column_config.LinkColumn("Spot", display_text="💰 Spot", pinned=True),
            "CMC": st.column_config.LinkColumn("CMC", display_text="🌐 CMC", pinned=True),
            "Cena ($)": st.column_config.NumberColumn("Cena (₿)" if valuta_btc else "Cena ($)", format="%.8f ₿" if valuta_btc else "$%.4f"),
            **{c: st.column_config.NumberColumn(c, format="%.2f%%") for c in pct_stolpci},
            **{c: st.column_config.NumberColumn(c, format="%.2f%%") for c in df_prikaz.columns if c.startswith("Squeeze")},
        }
    )

elif modul == "PRESET":
    import importlib
    import preset_screenerji
    importlib.reload(preset_screenerji)
    st.subheader("🎯 Preset Screenerji & Kompas trga")
    preset_screenerji.prikazi_preset_screenerje(st.session_state["df"])

elif modul == "KALKULATOR":
    try:
        import importlib
        import kalkulator_pozicije
        importlib.reload(kalkulator_pozicije)
        kalkulator_pozicije.prikazi_kalkulator(st.session_state["df"])
    except ImportError:
        st.info("🛠️ Modul `kalkulator_pozicije.py` še ni ustvarjen.")

elif modul == "TRADEI":
    try:
        import importlib
        import moji_tradei
        importlib.reload(moji_tradei)
        moji_tradei.prikazi_trade_journal(st.session_state["df"], cfg, poslji_gmail)
    except ImportError:
        st.info("🛠️ Modul `moji_tradei.py` še ni ustvarjen.")

elif modul == "POROCILO":
    try:
        import importlib
        import dnevno_porocilo
        importlib.reload(dnevno_porocilo)
        dnevno_porocilo.prikazi_dnevno_porocilo(st.session_state["df"], cfg, poslji_telegram, poslji_gmail)
    except ImportError:
        st.info("🛠️ Modul `dnevno_porocilo.py` še ni ustvarjen.")

elif modul == "ALARMI":
    st.subheader("📜 Zgodovina sproženih alarmov")
    zgod_dat = "zgodovina_alarmov.json"
    if os.path.exists(zgod_dat):
        try:
            with open(zgod_dat, "r", encoding="utf-8") as f:
                seznam_zg = json.load(f)
            if seznam_zg:
                df_zg = pd.DataFrame(seznam_zg)
                kov_col = next((c for c in df_zg.columns if "kovanec" in c.lower() or "simbol" in c.lower() or "coin" in c.lower()), None)
                if kov_col:
                    tv_u = "".join(["https:", "//", "www.tradingview", ".com/chart/?symbol=MEXC:"])
                    mx_u = "".join(["https:", "//", "futures.mexc", ".com/exchange/"])
                    def _tv_lnk(k):
                        s = str(k).strip().upper()
                        if not s.endswith("USDT"):
                            s += "USDT"
                        return f"{tv_u}{s}.P"
                    def _mx_lnk(k):
                        s = str(k).strip().upper()
                        osn = s[:-4] if s.endswith("USDT") else s
                        return f"{mx_u}{osn}_USDT"
                    df_zg.insert(1, "TV", df_zg[kov_col].apply(_tv_lnk))
                    df_zg.insert(2, "MEXC", df_zg[kov_col].apply(_mx_lnk))
                st.dataframe(
                    df_zg,
                    use_container_width=True,
                    hide_index=True,
                    column_config={
                        "TV": st.column_config.LinkColumn("TV", display_text="📈 TV"),
                        "MEXC": st.column_config.LinkColumn("MEXC", display_text="⚡ MEXC"),
                    }
                )
                if st.button("🗑️ Počisti zgodovino alarmov"):
                    os.remove(zgod_dat)
                    st.rerun()
            else:
                st.info("Zgodovina alarmov je trenutno prazna.")
        except Exception:
            st.info("Zgodovina alarmov je trenutno prazna.")
    else:
        st.info("Še noben alarm ni bil sprožen. Ko se sproži, se bo trajno shranil tukaj.")

    st.divider()
    st.subheader("⚙️ Programiranje sestavljenih alarmov")
    for idx, al in enumerate(cfg["alarmi"]):
        with st.expander(f"{'🟢' if al['aktiven'] else '⚪'} Alarm #{idx + 1}: {al['ime']}", expanded=True):
            a1, a2, a3, a4 = st.columns(4)
            with a1:
                al["aktiven"] = st.checkbox("Aktiven", value=al["aktiven"], key=f"akt_{idx}")
                al["ime"] = st.text_input("Ime alarma", value=al["ime"], key=f"ime_{idx}")
            with a2:
                tf_moznosti = ["Cena 15m %", "Cena 1h %", "Cena 4h %", "Cena 24h %"]
                al["tf_cena"] = st.selectbox("Časovni pas rasti cene", tf_moznosti, index=tf_moznosti.index(al["tf_cena"]), key=f"tf_{idx}")
                al["min_cena_pct"] = st.number_input("Min. rast cene (%)", -50.0, 500.0, float(al["min_cena_pct"]), 0.5, key=f"pct_{idx}")
            with a3:
                al["min_rvol"] = st.number_input("Min. RVOL 1H", 0.0, 50.0, float(al["min_rvol"]), 0.1, key=f"rv_{idx}")
                al["samo_preboj"] = st.checkbox("Zahtevaj Squeeze Preboj 1H", value=al["samo_preboj"], key=f"pb_{idx}")
            with a4:
                al["stoch_k_nad_d"] = st.checkbox("Stoch RSI K > D (1H)", value=al["stoch_k_nad_d"], key=f"st_{idx}")
                al["rsi_nad_ma"] = st.checkbox("RSI Nad MA (1H)", value=al["rsi_nad_ma"], key=f"rs_{idx}")

    b1, b2 = st.columns(2)
    with b1:
        if st.button("➕ Dodaj nov alarm"):
            cfg["alarmi"].append({"ime": f"Nov alarm #{len(cfg['alarmi']) + 1}", "aktiven": True, "tf_cena": "Cena 1h %", "min_cena_pct": 5.0, "min_rvol": 1.5, "samo_preboj": False, "stoch_k_nad_d": False, "rsi_nad_ma": False})
            shrani_nastavitve(cfg)
            st.rerun()
    with b2:
        if st.button("💾 Shrani vse nastavitve alarmov", type="primary"):
            shrani_nastavitve(cfg)
            st.success("✅ Vse nastavitve alarmov so shranjene!")

    st.divider()
    st.subheader("🔔 Nastavitve dostave obvestil (Zvok, Telegram, Gmail)")
    c1, c2 = st.columns(2)
    with c1:
        cfg["zvok_vklopljen"] = st.checkbox("🔊 Zvočno obvestilo ob sprožitvi alarma", value=cfg.get("zvok_vklopljen", True))
        cfg["tg_token"] = st.text_input("Telegram Bot Token", value=cfg.get("tg_token", ""), type="password")
        cfg["tg_chat_id"] = st.text_input("Telegram Chat ID", value=cfg.get("tg_chat_id", ""))
    with c2:
        cfg["gmail_user"] = st.text_input("Tvoj Gmail naslov (pošiljatelj)", value=cfg.get("gmail_user", ""))
        cfg["gmail_app_pass"] = st.text_input("Gmail App Password (16-mestno geslo aplikacije)", value=cfg.get("gmail_app_pass", ""), type="password")
        cfg["gmail_to"] = st.text_input("Prejemnik e-pošte", value=cfg.get("gmail_to", ""))
        cfg["mexc_api_key"] = st.text_input("MEXC API Key (Read-Only)", value=cfg.get("mexc_api_key", ""), type="password")
        cfg["mexc_api_secret"] = st.text_input("MEXC Secret Key", value=cfg.get("mexc_api_secret", ""), type="password")

    if st.button("🧪 Testiraj zvok, Telegram in Gmail zdaj"):
        if cfg["zvok_vklopljen"]:
            predvajaj_alarm_zvok()
        st.toast("🔔 Testno Pop-up obvestilo deluje!", icon="🚀")
        ok_tg = poslji_telegram(cfg["tg_token"], cfg["tg_chat_id"], "🚀 Testno obvestilo iz Super Screener PRO!")
        ok_gm = poslji_gmail(cfg["gmail_user"], cfg["gmail_app_pass"], cfg["gmail_to"], "Super Screener PRO", "Testno obvestilo deluje!")
        st.info(f"Telegram: {'✅ Poslano' if ok_tg else '⚠️ Ni nastavljen'} | Gmail: {'✅ Poslano' if ok_gm else '⚠️ Ni nastavljen'}")


