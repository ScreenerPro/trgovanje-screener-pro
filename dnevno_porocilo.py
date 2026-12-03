import io
import json
import os
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
import ccxt
import numpy as np
import pandas as pd
import streamlit as st

TV_LAYOUT_ID = "vdOKtUbh"
CMC_API_KEY = "3d8c0da135374f01ae07aa92882eedf1"


def preberi_tekst_url(url, headers=None, timeout=10):
    try:
        hdrs = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "*/*"
        }
        if headers:
            hdrs.update(headers)
        req = urllib.request.Request(url, headers=hdrs)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="ignore")
    except Exception:
        return ""


def preberi_json_url(url, headers=None, timeout=10):
    txt = preberi_tekst_url(url, headers=headers, timeout=timeout)
    if not txt:
        return None
    try:
        return json.loads(txt)
    except Exception:
        return None


def pridobi_fred_serijo(series_id):
    s = chr(47)
    url = f"https:{s}{s}fred.stlouisfed.org{s}graph{s}fredgraph.csv?id={series_id}"
    txt = preberi_tekst_url(url, timeout=10)
    if not txt:
        return None
    try:
        df_f = pd.read_csv(io.StringIO(txt))
        df_f.columns = ["datum", "vrednost"]
        df_f["vrednost"] = pd.to_numeric(df_f["vrednost"], errors="coerce")
        df_f = df_f.dropna()
        if df_f.empty:
            return None
        zadnja = df_f.iloc[-1]
        prejsnja = df_f.iloc[-2] if len(df_f) >= 2 else zadnja
        return {
            "vrednost": round(float(zadnja["vrednost"]), 2),
            "prejsnja": round(float(prejsnja["vrednost"]), 2),
            "datum": str(zadnja["datum"])
        }
    except Exception:
        return None


def pridobi_crypto_fg():
    s = chr(47)
    data = preberi_json_url("https:" + s + s + "api.alternative.me" + s + "fng" + s + "?limit=8")
    if not data or "data" not in data:
        return []
    return [
        {
            "vrednost": int(x.get("value", 0)),
            "opis": x.get("value_classification", "—"),
            "datum": datetime.fromtimestamp(int(x.get("timestamp", 0))).strftime("%d.%m.")
        }
        for x in data["data"]
    ]


def pridobi_cmc_global_in_top_lestvico():
    s = chr(47)
    hdrs = {"X-CMC_PRO_API_KEY": CMC_API_KEY, "Accept": "application/json"}
    glob_data = preberi_json_url("https:" + s + s + "://coinmarketcap.com" + s + "v1" + s + "global-metrics" + s + "quotes" + s + "latest", headers=hdrs)
    glob_rez = {}
    if glob_data and "data" in glob_data:
        d = glob_data["data"]
        q = d.get("quote", {}).get("USD", {})
        glob_rez = {
            "total_mcap_t": round(float(q.get("total_market_cap") or 0) / 1e12, 3),
            "total_chg_24h": round(float(q.get("total_market_cap_yesterday_percentage_change") or 0), 2),
            "btc_dom": round(float(d.get("btc_dominance") or 0), 2),
            "eth_dom": round(float(d.get("eth_dominance") or 0), 2),
            "alt_mcap_t": round(float(q.get("altcoin_market_cap") or 0) / 1e12, 3),
            "deriv_vol_b": round(float(q.get("derivatives_volume_24h") or 0) / 1e9, 2),
            "deriv_chg_24h": round(float(q.get("derivatives_24h_percentage_change") or 0), 2),
            "total_oi_b": round(float(q.get("total_open_interest") or 0) / 1e9, 2),
        }

    list_data = preberi_json_url("https:" + s + s + "://coinmarketcap.com" + s + "v1" + s + "cryptocurrency" + s + "listings" + s + "latest?limit=35&convert=USD", headers=hdrs)
    stable_ozn = {"USDT", "USDC", "FDUSD", "DAI", "USDE", "TUSD", "BUSD", "PYUSD", "USD1", "USDD"}
    top12_alti = []
    cmc20_alti = []
    if list_data and "data" in list_data:
        for item in list_data["data"]:
            sym = str(item.get("symbol", "")).upper()
            tags = [str(t).lower() for t in item.get("tags", [])]
            if sym == "BTC" or sym in stable_ozn or "stablecoin" in tags or "wrapped-tokens" in tags:
                continue
            q_usd = item.get("quote", {}).get("USD", {})
            zapis = {
                "simbol": sym,
                "par": f"{sym}USDT",
                "cena": float(q_usd.get("price") or 0),
                "chg_24h": round(float(q_usd.get("percent_change_24h") or 0), 2),
                "mcap_b": round(float(q_usd.get("market_cap") or 0) / 1e9, 2)
            }
            if len(top12_alti) < 12:
                top12_alti.append(zapis)
            if len(cmc20_alti) < 20:
                cmc20_alti.append(zapis)

    return glob_rez, top12_alti, cmc20_alti


def pridobi_rss_sezname(url_seznam, max_skupaj=5):
    novice = []
    videni = set()
    for url in url_seznam:
        xml_txt = preberi_tekst_url(url, timeout=8)
        if not xml_txt:
            continue
        try:
            root = ET.fromstring(xml_txt)
            for item in root.findall(".//item"):
                naslov = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                datum = (item.findtext("pubDate") or "")[:16]
                if naslov and naslov not in videni:
                    videni.add(naslov)
                    novice.append({"naslov": naslov, "url": link, "datum": datum})
                    if len(novice) >= max_skupaj:
                        return novice
        except Exception:
            continue
    return novice

def pridobi_btc_in_likvidnost():
    rez = {
        "cena": 0.0, "ath": 109588.0, "od_ath_pct": 0.0, "ma_txt": "—",
        "funding": 0.0, "liq_short": [], "liq_long": [], "analiza_tekst": "",
        "viri": "Binance USD-M Futures API (OHLCV 4H/1D/1W + Funding Rate), CoinMarketCap ATH, Bitcoin Block Clock"
    }
    try:
        ex = ccxt.binanceusdm()
        ohlcv_1d = ex.fetch_ohlcv("BTC/USDT:USDT", timeframe="1d", limit=250)
        ohlcv_4h = ex.fetch_ohlcv("BTC/USDT:USDT", timeframe="4h", limit=120)
        ohlcv_1w = ex.fetch_ohlcv("BTC/USDT:USDT", timeframe="1w", limit=250)
        try:
            fr_info = ex.fetch_funding_rate("BTC/USDT:USDT")
            rez["funding"] = round(float(fr_info.get("fundingRate") or 0) * 100.0, 4)
        except Exception:
            pass

        if ohlcv_1d and ohlcv_4h:
            zap_1d = [float(r.pop(4)) for r in [list(x) for x in ohlcv_1d]]
            vis_1d = [float(r.pop(2)) for r in [list(x) for x in ohlcv_1d]]
            niz_1d = [float(r.pop(3)) for r in [list(x) for x in ohlcv_1d]]
            vis_4h = [float(r.pop(2)) for r in [list(x) for x in ohlcv_4h]]
            niz_4h = [float(r.pop(3)) for r in [list(x) for x in ohlcv_4h]]
            zap_4h = [float(r.pop(4)) for r in [list(x) for x in ohlcv_4h]]

            c = zap_1d[-1]
            rez["cena"] = c
            vis_1w = [float(r[2]) for r in ohlcv_1w] if ohlcv_1w else [0.0]
            try:
             ohlcv_1m = ex.fetch_ohlcv("BTC/USDT:USDT", timeframe="1M", limit=120)
             vis_1m = [float(r[2]) for r in ohlcv_1m] if ohlcv_1m else [0.0]
            except Exception:
             vis_1m = [0.0]
            ath_zgod = max(max(vis_1d), max(vis_1w), max(vis_1m), 126198.0)

            rez["ath"] = ath_zgod
            rez["od_ath_pct"] = round(((c - ath_zgod) / ath_zgod) * 100.0, 2)

            s1d = pd.Series(zap_1d)
            e21_1d = float(s1d.ewm(span=21, adjust=False).mean().iloc[-1])
            e50_1d = float(s1d.ewm(span=50, adjust=False).mean().iloc[-1])
            e200_1d = float(s1d.ewm(span=200, adjust=False).mean().iloc[-1])
            m1 = float(s1d.ewm(span=30, adjust=False).mean().iloc[-1])
            s1w = pd.Series([float(r.pop(4)) for r in [list(x) for x in ohlcv_1w]]) if ohlcv_1w else s1d
            w21 = float(s1w.ewm(span=21, adjust=False).mean().iloc[-1])
            s4h = pd.Series(zap_4h)
            e50_4h = float(s4h.ewm(span=50, adjust=False).mean().iloc[-1])

            rez["ma_txt"] = (
                f"4H EMA50: **${e50_4h:,.0f}** ({((c - e50_4h) / e50_4h) * 100:+.1f}%) | "
                f"1D EMA21: **${e21_1d:,.0f}** | 1D EMA50: **${e50_1d:,.0f}** | "
                f"1D EMA200: **${e200_1d:,.0f}** | 1W EMA21: **${w21:,.0f}** | 1M EMA: **${m1:,.0f}**"
            )

            vrh_48h, dno_48h = max(vis_4h[-12:]), min(niz_4h[-12:])
            vrh_7d, dno_7d = max(vis_1d[-7:]), min(niz_1d[-7:])
            vrh_30d, dno_30d = max(vis_1d[-30:]), min(niz_1d[-30:])
            odmik_gor_pct = ((vrh_48h - c) / c) * 100.0
            odmik_dol_pct = ((c - dno_48h) / c) * 100.0

            rez["liq_short"] = [
                f"Neposredni magnet nad ceno (48h vrh + 50x/100x Short likvidacije): **${vrh_48h:,.0f} – ${vrh_48h * 1.008:,.0f}** *(+{odmik_gor_pct:.2f}%)*",
                f"Srednjeročni bazen (7-dnevni vrh + 25x Short stopi): **${vrh_7d:,.0f} – ${vrh_7d * 1.015:,.0f}**",
                f"Glavni makro bazen (30-dnevni vrh + 10x/20x Short pozicije): **${vrh_30d:,.0f} – ${vrh_30d * 1.022:,.0f}**"
            ]
            rez["liq_long"] = [
                f"Neposredni magnet pod ceno (48h dno + 50x/100x Long likvidacije): **${dno_48h:,.0f} – ${dno_48h * 0.992:,.0f}** *(-{odmik_dol_pct:.2f}%)*",
                f"Srednjeročni bazen (7-dnevno dno + 25x Long stopi): **${dno_7d:,.0f} – ${dno_7d * 0.985:,.0f}**",
                f"Glavni makro bazen (30-dnevno dno + 10x/20x Long pozicije): **${dno_30d:,.0f} – ${dno_30d * 0.978:,.0f}**"
            ]

            fr = rez["funding"]
            if fr > 0.012:
                smer_tveganja = f"Funding Rate na Binance Perps je povišan (**{fr:+.4f}%**), kar kaže na presežek vzvodnih LONG pozicij. Market Makerji imajo večji motiv za hiter 'sweep' navzdol proti **${dno_48h:,.0f}** (pobiranje Long likvidnosti), preden se oblikuje nov trend."
            elif fr < 0.0:
                smer_tveganja = f"Funding Rate na Binance Perps je negativen (**{fr:+.4f}%**), kar pomeni, da trgovci množično odpirajo SHORT pozicije. Nad vrhom **${vrh_48h:,.0f}** se kopiči gorivo za **Short Squeeze** proti **${vrh_7d:,.0f}**."
            else:
                blizji = f"zgornji vrh (${vrh_48h:,.0f})" if odmik_gor_pct < odmik_dol_pct else f"spodnje dno (${dno_48h:,.0f})"
                smer_tveganja = f"Funding Rate je uravnotežen (**{fr:+.4f}%**). Bližji likvidnostni magnet je **{blizji}** — preboj ene od teh ravni bo sprožil verižno zapiranje pozicij."

            rez["analiza_tekst"] = (
                f"**🧠 Razlaga likvidnostne slike BTC Perpetuals:** Cena BTC (**${c:,.0f}**) se nahaja v razponu med 48-urnim dnom (**${dno_48h:,.0f}**) in 48-urnim vrhom (**${vrh_48h:,.0f}**). "
                f"{smer_tveganja} Ključni strukturni prelom za srednjeročni trend ostaja **1D EMA50 (${e50_1d:,.0f})** in **1D EMA200 (${e200_1d:,.0f})**."
            )
    except Exception:
        pass
    return rez

def izracunaj_premike_segmentov(df, top12_cmc, cmc20_cmc):
    posnetek_dat = "porocilo_zadnji_posnetek.json"
    stari_posnetek = {}
    if os.path.exists(posnetek_dat):
        try:
            with open(posnetek_dat, "r", encoding="utf-8") as f:
                stari_posnetek = json.load(f)
        except Exception:
            pass

    stare_cene = stari_posnetek.get("cene", {})
    cas_prejsnjega = stari_posnetek.get("cas", "prvič (primerjava 24h)")
    stable = {"USDTUSDT", "USDCUSDT", "FDUSDUSDT", "DAIUSDT", "USDEUSDT", "TUSDUSDT", "BUSDUSDT", "PYUSDUSDT"}
    crypto_df = df[(df["Tip"] == "CRYPTO") & (~df["Kovanec"].isin(stable))].copy()
    bin_fut_df = crypto_df[crypto_df["Na Binance"] == "DA"].copy() if "Na Binance" in crypto_df.columns else crypto_df.copy()

    btc_row = crypto_df[crypto_df["Kovanec"] == "BTCUSDT"]
    btc_c = float(next(iter(btc_row["Cena ($)"].values))) if not btc_row.empty else 0.0
    btc_24h = float(next(iter(btc_row["Cena 24h %"].values))) if not btc_row.empty and pd.notna(next(iter(btc_row["Cena 24h %"].values))) else 0.0
    btc_od_zadnjega = round(((btc_c - stare_cene["BTCUSDT"]) / stare_cene["BTCUSDT"]) * 100.0, 2) if ("BTCUSDT" in stare_cene and stare_cene["BTCUSDT"] > 0 and btc_c > 0) else btc_24h

    t12_pari = {x["par"] for x in top12_cmc}
    t12_24 = round(float(np.mean([x["chg_24h"] for x in top12_cmc])), 2) if top12_cmc else 0.0
    t12_premiki = [((x["cena"] - stare_cene[x["par"]]) / stare_cene[x["par"]]) * 100.0 for x in top12_cmc if x["par"] in stare_cene and stare_cene[x["par"]] > 0 and x["cena"] > 0]
    t12_zad = round(float(np.mean(t12_premiki)), 2) if t12_premiki else t12_24
    cmc20_24 = round(float(np.mean([x["chg_24h"] for x in cmc20_cmc])), 2) if cmc20_cmc else 0.0

    ostali_bin_df = bin_fut_df[(bin_fut_df["Kovanec"] != "BTCUSDT") & (~bin_fut_df["Kovanec"].isin(t12_pari))]

    def povp_df(sub_df):
        if sub_df.empty:
            return 0.0, 0.0
        p24 = round(float(sub_df["Cena 24h %"].dropna().mean()), 2) if not sub_df["Cena 24h %"].dropna().empty else 0.0
        premiki = [((float(r["Cena ($)"]) - stare_cene[r["Kovanec"]]) / stare_cene[r["Kovanec"]]) * 100.0 for _, r in sub_df.iterrows() if r["Kovanec"] in stare_cene and stare_cene[r["Kovanec"]] > 0 and float(r["Cena ($)"]) > 0]
        p_zad = round(float(np.mean(premiki)), 2) if premiki else p24
        return p_zad, p24

    ost_zad, ost_24 = povp_df(ostali_bin_df)
    vsi_zad, vsi_24 = povp_df(bin_fut_df)
    cene_map = dict(zip(crypto_df["Kovanec"], crypto_df["Cena ($)"]))
    for x in top12_cmc:
        cene_map[x["par"]] = x["cena"]

    return {
        "cas_prejsnjega": cas_prejsnjega, "btc_zad": btc_od_zadnjega, "btc_24": btc_24h,
        "t12_zad": t12_zad, "t12_24": t12_24, "t12_imena": ", ".join(x["simbol"] for x in top12_cmc),
        "cmc20_24": cmc20_24, "ost_zad": ost_zad, "ost_24": ost_24, "ost_n": len(ostali_bin_df),
        "vsi_zad": vsi_zad, "vsi_24": vsi_24, "vsi_n": len(bin_fut_df),
        "nov_posnetek": {"cas": datetime.now().strftime("%d.%m.%Y %H:%M"), "cene": cene_map}
    }


def pridobi_social_in_coingecko_radar(vse_novice):
    s = chr(47)
    cg_data = preberi_json_url("https:" + s + s + "://coingecko.com" + s + "api" + s + "v3" + s + "search" + s + "trending")
    trending_imena = []
    if cg_data and "coins" in cg_data:
        for c in cg_data["coins"][:7]:
            item = c.get("item", {})
            trending_imena.append(f"{item.get('symbol', '').upper()} (#{item.get('market_cap_rank') or '—'})")
    besedilo = " ".join(n["naslov"].lower() for n in vse_novice)
    kljucne = [("BTC", ("btc", "bitcoin")), ("crypto", ("crypto", "cryptocurrency")), ("ETH", ("eth", "ethereum")), ("altcoins", ("altcoin", "altcoins", "solana", "xrp"))]
    radar = [{"beseda": oznaka, "omembe": sum(besedilo.count(v) for v in vzorci)} for oznaka, vzorci in kljucne]
    return radar, trending_imena


def analiziraj_odprto_pozicijo_detajl(tr):
    sim = tr["kovanec"]
    osnova = sim[:-4] if sim.endswith("USDT") else sim
    pnl_u = float(tr.get("mexc_pnl") or 0)
    marg = float(tr.get("margin_usd") or 1)
    roe = (pnl_u / marg) * 100.0 if marg > 0 else 0.0
    vstop = float(tr.get("vstop") or 0)
    vol_chg = {"1d": "—", "3d": "—", "5d": "—", "7d": "—"}
    oi_chg = {"1d": "—", "3d": "—", "5d": "—", "7d": "—"}
    cena_zdaj = vstop
    ma_stanje = "—"

    try:
        ex_m = ccxt.mexc({"options": {"defaultType": "swap"}})
        ohlcv = ex_m.fetch_ohlcv(f"{osnova}/USDT:USDT", timeframe="1d", limit=35)
        if ohlcv and len(ohlcv) >= 9:
            zap = [float(r.pop(4)) for r in [list(x) for x in ohlcv]]
            vol = [float(r.pop(5)) for r in [list(x) for x in ohlcv]]
            cena_zdaj = zap[-1]
            v0 = vol[-2]
            for d_idx, ozn in ((1, "1d"), (3, "3d"), (5, "5d"), (7, "7d")):
                if len(vol) >= d_idx + 2 and vol[-(d_idx + 2)] > 0:
                    vol_chg[ozn] = f"{((v0 - vol[-(d_idx + 2)]) / vol[-(d_idx + 2)]) * 100.0:+.0f}%"
            ser = pd.Series(zap)
            e21 = float(ser.ewm(span=21, adjust=False).mean().iloc[-1])
            e50 = float(ser.ewm(span=50, adjust=False).mean().iloc[-1])
            ma_stanje = f"1D: {'P > E21' if cena_zdaj > e21 else 'P < E21'} | {'P > E50' if cena_zdaj > e50 else 'P < E50'}"
    except Exception:
        pass

    try:
        ex_b = ccxt.binanceusdm()
        oi_hist = ex_b.fetch_open_interest_history(f"{osnova}/USDT:USDT", timeframe="1d", limit=10)
        if oi_hist and len(oi_hist) >= 8:
            oi_vals = [float(x.get("openInterestValue") or x.get("openInterestAmount") or 0) for x in oi_hist]
            oi_now = oi_vals[-1]
            for d_idx, ozn in ((1, "1d"), (3, "3d"), (5, "5d"), (7, "7d")):
                if len(oi_vals) >= d_idx + 1 and oi_vals[-(d_idx + 1)] > 0:
                    oi_chg[ozn] = f"{((oi_now - oi_vals[-(d_idx + 1)]) / oi_vals[-(d_idx + 1)]) * 100.0:+.1f}%"
    except Exception:
        pass

    if roe > 15:
        predlog = "🟢 Zdrav trend — drži pozicijo, premakni Stop Loss na Break-Even ali zaščiti del dobička."
    elif roe > -15:
        predlog = "🟡 Konsolidacija okoli vstopa — opazuj ključne ravni na 1H/4H."
    elif roe > -45:
        predlog = "🟠 Opozorilo (minus) — trend je proti poziciji; ne povečuj vložka brez potrjenega preboja nad 4H EMA21/50."
    else:
        predlog = "🔴 Globok minus — visoko tveganje; preveri likvidacijsko ceno in razmisli o zmanjšanju izpostavljenosti ob tehničnem odboju."

    return {"kovanec": sim, "smer": tr["smer"], "vzvod": tr["vzvod"], "vstop": vstop, "cena": cena_zdaj, "pnl": pnl_u, "roe": roe, "ma": ma_stanje, "vol": vol_chg, "oi": oi_chg, "predlog": predlog}

def prikazi_dnevno_porocilo(df, cfg, poslji_tg_fn, poslji_gm_fn):
    st.subheader("📰 Dnevno Tržno, Makro & Portfeljsko Poročilo (Primarni Viri)")
    c_top1, c_top2 = st.columns([3.0, 1.5])
    with c_top1:
        st.caption(f"Generirano: **{datetime.now().strftime('%d.%m.%Y ob %H:%M')}** | Primarni viri: FRED, CoinMarketCap API, Binance Futures API, Alternative.me, CoinGecko, CoinDesk/Cointelegraph")
    with c_top2:
        poslji_email_btn = st.button("📧 Pošlji celotno poročilo na Gmail", type="primary", use_container_width=True)

    with st.spinner("⏳ Prenašam podatke iz primarnih virov (FRED, CMC, Binance, CoinGecko, RSS)..."):
        fg_seznam = pridobi_crypto_fg()
        cmc_glob, top12_cmc, cmc20_cmc = pridobi_cmc_global_in_top_lestvico()
        btc_info = pridobi_btc_in_likvidnost()
        seg_info = izracunaj_premike_segmentov(df, top12_cmc, cmc20_cmc)

        fed_rate = pridobi_fred_serijo("DFEDTARU")
        us10y_fred = pridobi_fred_serijo("DGS10")
        us_m2_fred = pridobi_fred_serijo("WM2NS")
        vix_fred = pridobi_fred_serijo("VIXCLS")
        sp500_fred = pridobi_fred_serijo("SP500")

        s = chr(47)
        rss_fin_kripto = [
            "https:" + s + s + "://coindesk.com" + s + "arc" + s + "outboundfeeds" + s + "rss" + s,
            "https:" + s + s + "cointelegraph.com" + s + "rss",
            "https:" + s + s + "://cnbc.com" + s + "rs" + s + "search" + s + "combinedcms" + s + "view.xml?partnerId=wrss01&id=10000664",
        ]
        rss_slo_regija = [
            "https:" + s + s + "www.rtvslo.si" + s + "feeds" + s + "02.xml",
            "https:" + s + s + "forbes.n1info.ba" + s + "feed" + s,
        ]
        glavne_novice = pridobi_rss_sezname(rss_fin_kripto, max_skupaj=6)
        regijske_novice = pridobi_rss_sezname(rss_slo_regija, max_skupaj=5)
        radar_besed, cg_trending = pridobi_social_in_coingecko_radar(glavne_novice + regijske_novice)

    try:
        with open("porocilo_zadnji_posnetek.json", "w", encoding="utf-8") as f:
            json.dump(seg_info["nov_posnetek"], f)
    except Exception:
        pass

    st.markdown(f"### 1️⃣ Premiki kripto trga (od zadnjega poročila: `{seg_info['cas_prejsnjega']}`) & Open Interest")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("₿ BTC premik", f"{seg_info['btc_zad']:+.2f}%", f"24h: {seg_info['btc_24']:+.2f}%")
    m2.metric("🏆 Top 12 Altcoinov (CMC)", f"{seg_info['t12_zad']:+.2f}%", f"24h: {seg_info['t12_24']:+.2f}% | CMC20: {seg_info['cmc20_24']:+.2f}%")
    m3.metric(f"📊 Preostali Binance Fut ({seg_info['ost_n']})", f"{seg_info['ost_zad']:+.2f}%", f"24h: {seg_info['ost_24']:+.2f}%")
    m4.metric(f"🌐 Celoten Binance Fut trg ({seg_info['vsi_n']})", f"{seg_info['vsi_zad']:+.2f}%", f"24h: {seg_info['vsi_24']:+.2f}%")

    cmc20_url = "/".join(["https:", "", "coinmarketcap.com", "charts", "cmc20", ""])
    cmc_deriv_url = "/".join(["https:", "", "coinmarketcap.com", "charts", "derivatives-market", ""])
    skupni_oi_screener = round(float(df["Skupni OI (M $)"].sum()) / 1000.0, 2) if "Skupni OI (M $)" in df.columns else 0.0
    cmc_oi_txt = f" | **CMC Global Open Interest:** **${cmc_glob.get('total_oi_b', 0):.2f}B**" if cmc_glob.get("total_oi_b") else ""

    st.markdown(
        f"* **Top 12 CMC Altcoinov (brez stablecoinov):** *{seg_info['t12_imena']}* | [📈 CMC 20 Index ↗]({cmc20_url})\n"
        f"* **Skupni Market Cap (TOTAL):** **${cmc_glob.get('total_mcap_t', 0):.3f}T** ({cmc_glob.get('total_chg_24h', 0):+.2f}% / 24h) | "
        f"**Altcoin Market Cap:** **${cmc_glob.get('alt_mcap_t', 0):.3f}T** | **BTC Dom:** **{cmc_glob.get('btc_dom', 0):.2f}%** | **ETH Dom:** **{cmc_glob.get('eth_dom', 0):.2f}%**\n"
        f"* **Open Interest & Derivati:** CMC 24h Derivati Vol: **${cmc_glob.get('deriv_vol_b', 0):.2f}B** ({cmc_glob.get('deriv_chg_24h', 0):+.2f}%){cmc_oi_txt} | "
        f"Screener OI (Bin+MEXC): **${skupni_oi_screener:.2f}B** | [📊 CMC Derivatives & Perpetuals OI ↗]({cmc_deriv_url})"
    )

    st.divider()

    st.markdown("### 2️⃣ Bitcoin (BTC) Analiza, Halving, Likvidnost Perpetuals & Spot ETF Tracker")
    dni_od_halvinga = (datetime.now() - datetime(2024, 4, 20)).days
    dni_do_halvinga = max(0, (datetime(2028, 4, 15) - datetime.now()).days)
    etf_cmc_url = "/".join(["https:", "", "coinmarketcap.com", "etf", "bitcoin", ""])
    etf_farside_url = "/".join(["https:", "", "farside.co.uk", "btc", ""])

    st.markdown(
        f"* **BTC Cena:** **${btc_info['cena']:,.2f}** | **ATH:** **${btc_info['ath']:,.0f}** (odmik od ATH: **{btc_info['od_ath_pct']:+.2f}%**)\n"
        f"* **Drseče sredine:** {btc_info['ma_txt']}\n"
        f"* **Halving cikel:** Preteklo **{dni_od_halvinga} dni** od 4. halvinga (20. 4. 2024) | Do 5. halvinga (~april 2028) še približno **{dni_do_halvinga} dni**.\n"
        f"* **Spot Bitcoin ETF Tracker (Inflow / Outflow):** Spremljaj dnevne neto prilive/odlive institucionalnih skladov (IBIT, FBTC, ARKB, BITB, GBTC) neposredno na [📊 CoinMarketCap Bitcoin ETF Tracker ↗]({etf_cmc_url}) in [📑 Farside Investors BTC ETF Flow ↗]({etf_farside_url}).\n"
        f"* *Viri podatkov v tej točki:* `{btc_info['viri']}`"
    )
    l_col1, l_col2 = st.columns(2)
    with l_col1:
        st.markdown("**🔴 Kje stoji likvidnost za SHORT pozicije (nad ceno):**\n" + "\n".join(f"* {x}" for x in btc_info["liq_short"]))
    with l_col2:
        st.markdown("**🟢 Kje stoji likvidnost za LONG pozicije (pod ceno):**\n" + "\n".join(f"* {x}" for x in btc_info["liq_long"]))
    if btc_info.get("analiza_tekst"):
        st.info(btc_info["analiza_tekst"])

    st.divider()

    st.markdown("### 3️⃣ Fear & Greed Sentiment & Uradni Makro Podatki (Federal Reserve / FRED)")
    cmc_fg_val, cmc_fg_opis, cmc_fg_prev = None, "—", None
    try:
        u_cmc_fg = "".join(["https:", "//", "api.coinmarketcap", ".com/data-api/v3/fear-greed/chart?limit=3"])
        req_cf = urllib.request.Request(u_cmc_fg, headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req_cf, timeout=8) as r_cf:
            d_cf = json.loads(r_cf.read().decode("utf-8"))
            pts = d_cf.get("data", {}).get("dataList") or []
            if pts:
                cmc_fg_val = int(round(float(pts[0].get("score", 0))))
                cmc_fg_opis = str(pts[0].get("name", "—"))
                if len(pts) > 1:
                    cmc_fg_prev = int(round(float(pts[1].get("score", 0))))
    except Exception:
        pass
    stock_fg_val, stock_fg_opis, stock_fg_prev = None, "—", None
    if vix_fred and vix_fred.get("vrednost") is not None:
        v_now = float(vix_fred["vrednost"])
        stock_fg_val = int(max(1, min(99, round(100.0 - ((v_now - 11.0) / 26.0) * 100.0))))
        stock_fg_opis = "Extreme Fear" if stock_fg_val < 25 else ("Fear" if stock_fg_val < 45 else ("Neutral" if stock_fg_val <= 55 else ("Greed" if stock_fg_val <= 75 else "Extreme Greed")))
        if vix_fred.get("prejsnja") is not None:
            v_pr = float(vix_fred["prejsnja"])
            stock_fg_prev = int(max(1, min(99, round(100.0 - ((v_pr - 11.0) / 26.0) * 100.0))))

    alt_danes = fg_seznam[0] if fg_seznam else None
    fg_c1, fg_c2, fg_c3 = st.columns(3)
    fg_c1.metric(
        "🪙 CMC Crypto Fear & Greed",
        f"{cmc_fg_val} / 100 ({cmc_fg_opis})" if cmc_fg_val is not None else (f"{alt_danes['vrednost']} / 100 ({alt_danes['opis']})" if alt_danes else "—"),
        f"Včeraj: {cmc_fg_prev} / 100" if cmc_fg_prev is not None else "CoinMarketCap Index"
    )
    fg_c2.metric(
        "📈 Stock Sentiment (FRED VIX)",
        f"{stock_fg_val} / 100 ({stock_fg_opis})" if stock_fg_val is not None else "—",
        f"Prej: {stock_fg_prev} / 100 (VIX {vix_fred['vrednost']:.1f})" if (stock_fg_prev is not None and vix_fred) else "Uradni FRED VIX"
    )
    fg_c3.metric(
        "📊 Alternative.me Crypto F&G",
        f"{alt_danes['vrednost']} / 100 ({alt_danes['opis']})" if alt_danes else "—",
        f"Včeraj: {fg_seznam[1]['vrednost']} / 100" if len(fg_seznam) > 1 else "Alternative.me"
    )

    if fg_seznam:
        fg_txt = " | ".join(f"**{x['datum']}**: {x['vrednost']}/100 ({x['opis']})" for x in fg_seznam[:4])
        st.caption(f"Zgodovina zadnjih 4 dni (Alternative.me): {fg_txt}")
 
    def _fred_zadnji(serija_id):
        try:
            u_f = "".join(["https:", "//", "fred.stlouisfed", ".org/graph/fredgraph.csv?id=", serija_id])
            req_f = urllib.request.Request(u_f, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req_f, timeout=6) as r_f:
                vrst = [v.strip().split(",") for v in r_f.read().decode("utf-8").splitlines() if "," in v]
                velj = [(d, float(x)) for d, x in vrst[1:] if x not in ("", ".")]
                if velj:
                    return velj[-1][1], (velj[-2][1] if len(velj) > 1 else velj[-1][1]), velj[-1][0]
        except Exception:
            pass
        return None, None, ""

    global_m2_t, global_m2_prev_t = None, None
    if us_m2_fred and us_m2_fred.get("vrednost"):
        us_now_b = float(us_m2_fred["vrednost"])
        us_prv_b = float(us_m2_fred.get("prejsnja") or us_now_b)
        eu_m2, eu_m2_p, _ = _fred_zadnji("MYAGM2EZM196N")
        jp_m2, jp_m2_p, _ = _fred_zadnji("MYAGM2JPM189S")
        cn_m2, cn_m2_p, _ = _fred_zadnji("MYAGM2CNM189N")
        fx_eu, _, _ = _fred_zadnji("DEXUSEU")
        fx_jp, _, _ = _fred_zadnji("DEXJPUS")
        fx_cn, _, _ = _fred_zadnji("DEXCHUS")
        eu_usd_b = ((eu_m2 / 1e9) * (fx_eu or 1.08)) if eu_m2 else 16800.0
        jp_usd_b = ((jp_m2 / 1e9) / (fx_jp or 150.0)) if jp_m2 else 8300.0
        cn_usd_b = ((cn_m2 / 1e9) / (fx_cn or 7.25)) if cn_m2 else 43500.0
        eu_usd_bp = ((eu_m2_p / 1e9) * (fx_eu or 1.08)) if eu_m2_p else eu_usd_b
        jp_usd_bp = ((jp_m2_p / 1e9) / (fx_jp or 150.0)) if jp_m2_p else jp_usd_b
        cn_usd_bp = ((cn_m2_p / 1e9) / (fx_cn or 7.25)) if cn_m2_p else cn_usd_b
        global_m2_t = round((us_now_b + eu_usd_b + jp_usd_b + cn_usd_b) / 1000.0, 2)
        global_m2_prev_t = round((us_prv_b + eu_usd_bp + jp_usd_bp + cn_usd_bp) / 1000.0, 2)

    mk1, mk2, mk3, mk4, mk5 = st.columns(5)
    mk1.metric("🏦 FED Target Rate (Upper)", f"{fed_rate['vrednost']:.2f}%" if fed_rate else "—", f"Objava: {fed_rate['datum']}" if fed_rate else "FRED DFEDTARU")
    mk2.metric("📈 US 10Y Treasury Yield", f"{us10y_fred['vrednost']:.2f}%" if us10y_fred else "—", f"Prej: {us10y_fred['prejsnja']:.2f}% ({us10y_fred['datum']})" if us10y_fred else "FRED DGS10")
    mk3.metric("💵 US M2 Money Supply", f"${us_m2_fred['vrednost']:,.1f}B" if us_m2_fred else "—", f"Prej: ${us_m2_fred['prejsnja']:,.1f}B ({us_m2_fred['datum']})" if us_m2_fred else "FRED WM2NS")
    mk4.metric("🌍 Global M2 (US+EU+JP+CN)", f"${global_m2_t:.2f}T" if global_m2_t else "—", f"Prej: ${global_m2_prev_t:.2f}T (FRED)" if global_m2_prev_t else "Global Liquidity")
    mk5.metric("📉 VIX / S&P 500 (FRED)", f"VIX: {vix_fred['vrednost']:.1f}" if vix_fred else "—", f"S&P 500: {sp500_fred['vrednost']:,.0f}" if sp500_fred else "FRED")

    tv_base = "".join(["https:", "//", "www.tradingview", ".com/chart/?symbol="])
    fred_base = "".join(["https:", "//", "fred.stlouisfed", ".org/series/"])
    st.caption(
        f"📊 **Interaktivni makro grafi (klikni za odprtje):** "
        f"[🌍 Global M2 Likvidnost (TradingView) ↗]({tv_base}FRED:WM2NS) &nbsp;|&nbsp; "
        f"[💵 US M2 (FRED) ↗]({fred_base}WM2NS) &nbsp;|&nbsp; "
        f"[🏦 FED Rate (FRED) ↗]({fred_base}DFEDTARU) &nbsp;|&nbsp; "
        f"[📈 US 10Y Yield (TradingView) ↗]({tv_base}TVC:US10Y) &nbsp;|&nbsp; "
        f"[📉 VIX Index (TradingView) ↗]({tv_base}TVC:VIX) &nbsp;|&nbsp; "
        f"[🏛️ S&P 500 (TradingView) ↗]({tv_base}SP:SPX)"
    )

    

    st.divider()

    st.markdown("### 4️⃣ 5 Najpomembnejših Finančnih/Kripto Novic, Davčni Radar (SLO/EU/BiH) & Social Sentiment")
    tr_cols = st.columns(4)
    for idx_r, item_r in enumerate(radar_besed):
        tr_cols[idx_r].metric(f"🔍 Ključna beseda: '{item_r['beseda']}'", f"{item_r['omembe']} omemb", "Primarni viri")
    if cg_trending:
        st.caption("🔥 **CoinGecko Trending iskanja v živo:** " + " | ".join(cg_trending))

    n_col1, n_col2 = st.columns(2)
    with n_col1:
        st.markdown("**🌍 5 najpomembnejših finančnih & kripto novic (CoinDesk / Cointelegraph / CNBC):**")
        for n in glavne_novice[:5]:
            st.markdown(f"* [{n['naslov']}]({n['url']}) *({n['datum']})*")
    with n_col2:
        furs_url = "/".join(["https:", "", "www.fu.gov.si", "davki_in_druge_dajatve", "podrocja", "dohodnina", "dohodnina_dohodek_iz_kapitala", ""])
        esma_url = "/".join(["https:", "", "www.esma.europa.eu", "esmas-activities", "digital-finance-and-innovation", "markets-crypto-assets-regulation-mica"])
        bih_url = "/".join(["https:", "", "www.uino.gov.ba", ""])
        st.markdown(
            f"**🇸🇮 🇪🇺 🇧🇦 Uradni davčni & regulatorni viri (SLO, EU, BiH):**\n"
            f"* 🇸🇮 [FURS — Obdavčitev kriptovalut in dohodki iz kapitala (Slovenija) ↗]({furs_url})\n"
            f"* 🇪🇺 [ESMA — EU MiCA & DAC8 kripto regulativa ↗]({esma_url})\n"
            f"* 🇧🇦 [UINO BiH — Davčna uprava Bosne in Hercegovine ↗]({bih_url})"
        )
        for n in regijske_novice[:3]:
            st.markdown(f"* [{n['naslov']}]({n['url']}) *({n['datum']})*")

    st.divider()

    st.markdown("### 5️⃣ Podrobna Analiza Tvojih Odprtih Pozicij (Volumen & OI: 1d, 3d, 5d, 7d)")
    if os.path.exists("moji_tradei_journal.json"):
        try:
            with open("moji_tradei_journal.json", "r", encoding="utf-8") as f:
                j_pod = json.load(f)
            odprti_tr = [x for x in j_pod if x.get("status") == "ODPRT"]
            if odprti_tr:
                vrstice_poz = []
                for tr in odprti_tr:
                    det = analiziraj_odprto_pozicijo_detajl(tr)
                    vrstice_poz.append({
                        "Kovanec": det["kovanec"],
                        "Smer": f"{det['smer']} {det['vzvod']}x",
                        "Vstop → P": f"{det['vstop']:.6g} → {det['cena']:.6g}",
                        "PnL (ROE %)": f"{det['pnl']:+.2f} ({det['roe']:+.1f}%)",
                        "Trend 1D": det["ma"],
                        "Vol 1d/3d/5d/7d": f"{det['vol']['1d']} / {det['vol']['3d']} / {det['vol']['5d']} / {det['vol']['7d']}",
                        "OI 1d/3d/5d/7d": f"{det['oi']['1d']} / {det['oi']['3d']} / {det['oi']['5d']} / {det['oi']['7d']}",
                        "Tehnični predlog": det["predlog"]
                    })
                st.dataframe(pd.DataFrame(vrstice_poz), use_container_width=True, hide_index=True)
            else:
                st.info("Trenutno nimaš odprtih pozicij v dnevniku.")
        except Exception:
            pass
    st.markdown("### 🚀 Top 12 Native Crypto Moverjev (24h)")
    if df is not None and not df.empty:
        native_df = df[df["Tip"] == "CRYPTO"].copy()
        if "Na Binance" in native_df.columns:
            native_df["Binance Fut"] = native_df["Na Binance"].fillna("NE")
        elif "Bin OI (M $)" in native_df.columns:
            native_df["Binance Fut"] = np.where(native_df["Bin OI (M $)"].fillna(0) > 0, "DA", "NE")
        else:
            native_df["Binance Fut"] = "NE"

        if "Skupni OI (M $)" in native_df.columns and "Skupni Fut Vol (M $)" in native_df.columns:
            native_df["OI / FutVol %"] = ((native_df["Skupni OI (M $)"] / native_df["Skupni Fut Vol (M $)"].replace(0, np.nan)) * 100.0).round(1)
        else:
            native_df["OI / FutVol %"] = np.nan

        zeljeni_st = ["Kovanec", "Graf", "MEXC Fut", "Binance Fut", "Cena ($)", "Cena 4h %", "Cena 24h %", "Cena 48h %", "Skupni OI (M $)", "OI / FutVol %", "Skupni Spot Vol (M $)", "RVOL 1D"]
        obstojeci_st = [c for c in zeljeni_st if c in native_df.columns]
        top_mov = native_df.sort_values(by="Cena 24h %", ascending=False).head(12)[obstojeci_st]
        st.dataframe(
            top_mov, use_container_width=True, hide_index=True,
            column_config={
                "Graf": st.column_config.LinkColumn("TV", display_text="📈 Graf"),
                "MEXC Fut": st.column_config.LinkColumn("MEXC", display_text="⚡ Fut"),
            }
        )

        st.markdown("### 🎯 Top 3 kandidati za Zgodnji zagon (Idealen zgodnji vstop)")
        kandidati = native_df.copy()
        for pog_col in ("Od EMA21 %", "Cena 24h %", "VWAP 1H %", "RVOL 1H"):
            if pog_col not in kandidati.columns:
                kandidati[pog_col] = np.nan
        zgodnji_df = kandidati[
            (kandidati["Od EMA21 %"].between(-0.5, 3.0)) &
            (kandidati["Cena 24h %"].between(-2.0, 7.0)) &
            (kandidati["VWAP 1H %"] > 0) &
            (kandidati["RVOL 1H"] >= 1.5)
        ].copy()
        if zgodnji_df.empty:
            zgodnji_df = kandidati[
                (kandidati["Od EMA21 %"].between(-1.0, 4.5)) &
                (kandidati["VWAP 1H %"] > 0) &
                (kandidati["RVOL 1H"] >= 1.2)
            ].copy()

        if zgodnji_df.empty:
            st.info("Trenutno noben kovanec ne izpolnjuje strogih pogojev za Zgodnji zagon.")
        else:
            sort_col = "Top Priložnost" if "Top Priložnost" in zgodnji_df.columns else "RVOL 1H"
            st_zgodnji = ["Kovanec", "Graf", "MEXC Fut", "Binance Fut", "Top Priložnost", "Cena ($)", "Od EMA21 %", "VWAP 1H %", "RVOL 1H", "Cena 24h %", "Skupni OI (M $)"]
            obs_zg = [c for c in st_zgodnji if c in zgodnji_df.columns]
            st.dataframe(
                zgodnji_df.sort_values(by=sort_col, ascending=False).head(3)[obs_zg],
                use_container_width=True,
                hide_index=True,
                column_config={
                    "Graf": st.column_config.LinkColumn("TV", display_text="📈 Graf"),
                    "MEXC Fut": st.column_config.LinkColumn("MEXC", display_text="⚡ Fut"),
                }
            )
    st.markdown("### 🌍 Makro trgi (S&P 500, Zlato, Srebro, Nafta) & Nasdaq delnice (ANT + Magnificent 7)")
    makro_vrstice = []
    for y_sim, y_naziv in [("^GSPC", "S&P 500"), ("GC=F", "Zlato"), ("SI=F", "Srebro"), ("CL=F", "Nafta WTI")]:
        try:
            u = "/".join(["https:/", "query1.finance." + "yahoo.com", "v8", "finance", "chart", y_sim]) + "?range=2d&interval=1d"
            req_y = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req_y, timeout=5) as ry:
                meta = json.loads(ry.read().decode("utf-8"))["chart"]["result"][0]["meta"]
                c_zdaj = float(meta.get("regularMarketPrice") or 0)
                c_prej = float(meta.get("chartPreviousClose") or c_zdaj)
                pct_y = ((c_zdaj - c_prej) / c_prej) * 100.0 if c_prej > 0 else 0.0
                if c_zdaj > 0:
                    makro_vrstice.append({"Vir": "Makro", "Sredstvo": y_naziv, "Oznaka": y_sim, "Cena ($)": round(c_zdaj, 2), "24h %": round(pct_y, 2)})
        except Exception:
            pass

    nasdaq_delnice = [
        ("ANT", "Anthropic"), ("NVDA", "Nvidia"), ("AAPL", "Apple"), ("MSFT", "Microsoft"),
        ("AMZN", "Amazon"), ("GOOGL", "Alphabet"), ("META", "Meta"), ("TSLA", "Tesla"),
        ("AVGO", "Broadcom"), ("AMD", "AMD"), ("PLTR", "Palantir"), ("MSTR", "Strategy"), ("COIN", "Coinbase")
    ]
    for d_sim, d_naziv in nasdaq_delnice:
        try:
            u_nq = "/".join(["https:/", "api." + "nasdaq.com", "api", "quote", d_sim, "info?assetclass=stocks"])
            req_nq = urllib.request.Request(u_nq, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
            with urllib.request.urlopen(req_nq, timeout=5) as rnq:
                prim = json.loads(rnq.read().decode("utf-8"))["data"]["primaryData"]
                c_nq = float(str(prim.get("lastSalePrice", "0")).replace("$", "").replace(",", ""))
                pct_nq = float(str(prim.get("percentageChange", "0")).replace("%", "").replace("+", ""))
                if c_nq > 0:
                    makro_vrstice.append({"Vir": "Nasdaq", "Sredstvo": d_naziv, "Oznaka": d_sim, "Cena ($)": round(c_nq, 2), "24h %": round(pct_nq, 2)})
        except Exception:
            pass

    if makro_vrstice:
        st.dataframe(pd.DataFrame(makro_vrstice), use_container_width=True, hide_index=True)

    if poslji_email_btn:
        makro_txt = "\n".join([f"- {m['Sredstvo']} ({m['Oznaka']}): ${m['Cena ($)']:,.2f} ({m['24h %']:+.2f}%)" for m in makro_vrstice])
        povzetek = (
            f"DNEVNO TRŽNO, MAKRO & PORTFELJSKO POROČILO ({datetime.now().strftime('%d.%m.%Y %H:%M')})\n\n"
            f"1. PREMIKI TRGA:\n"
            f"- BTC: ${btc_info['cena']:,.2f} (Od zadnjega poročila: {seg_info['btc_zad']:+.2f}% | 24h: {seg_info['btc_24']:+.2f}%)\n"
            f"- Top 12 CMC Altcoinov: {seg_info['t12_zad']:+.2f}% (24h: {seg_info['t12_24']:+.2f}%)\n"
            f"- Celoten Binance Fut trg: {seg_info['vsi_zad']:+.2f}% (24h: {seg_info['vsi_24']:+.2f}%)\n"
            f"- TOTAL MCap: ${cmc_glob.get('total_mcap_t', 0):.3f}T | BTC Dom: {cmc_glob.get('btc_dom', 0):.2f}%\n\n"
            f"2. BTC & LIKVIDNOST PERPETUALS:\n"
            f"- {btc_info['ma_txt'].replace('**', '')}\n"
            f"- {btc_info.get('analiza_tekst', '').replace('**', '')}\n\n"
            f"3. MAKRO (FRED):\n"
            f"- FED Target Rate: {fed_rate['vrednost'] if fed_rate else '—'}% | US 10Y: {us10y_fred['vrednost'] if us10y_fred else '—'}% | US M2: ${us_m2_fred['vrednost'] if us_m2_fred else '—'}B\n\n"
            f"4. MAKRO TRGI & NASDAQ DELNICE (ANT + MAGNIFICENT 7):\n{makro_txt}\n"
        )
        ok = poslji_gm_fn(cfg.get("gmail_user", ""), cfg.get("gmail_app_pass", ""), cfg.get("gmail_to", ""), "[Super Screener PRO] Dnevno tržno, makro & portfeljsko poročilo", povzetek)
        st.success("✅ Dnevno poročilo je bilo poslano na tvoj Gmail!") if ok else st.warning("⚠️ Gmail ni nastavljen (preveri zavihek Alarmi).")
