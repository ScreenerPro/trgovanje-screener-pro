import json
import os
from datetime import datetime
import ccxt
import numpy as np
import pandas as pd
import streamlit as st

DATOTEKA_JOURNAL = "moji_tradei_journal.json"
TV_LAYOUT_ID = "vdOKtUbh"


def nalozi_journal():
    if os.path.exists(DATOTEKA_JOURNAL):
        try:
            with open(DATOTEKA_JOURNAL, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return []


def shrani_journal(seznam):
    with open(DATOTEKA_JOURNAL, "w", encoding="utf-8") as f:
        json.dump(seznam, f, ensure_ascii=False, indent=2)


def oblikuj_trajanje(cas_vstopa_str):
    if not cas_vstopa_str:
        return "—"
    try:
        t0 = datetime.strptime(cas_vstopa_str[:16], "%Y-%m-%d %H:%M")
        diff = datetime.now() - t0
        tot_min = max(0, int(diff.total_seconds() // 60))
        dni = tot_min // 1440
        ur = (tot_min % 1440) // 60
        minut = tot_min % 60
        if dni > 0:
            return f"{dni}d {ur}u {minut}m"
        return f"{ur}u {minut}m"
    except Exception:
        return "—"


def izracunaj_hma(serija, perioda=21):
    if len(serija) < perioda + 2:
        return np.nan
    pol = max(1, int(perioda / 2))
    koren = max(1, int(np.sqrt(perioda)))
    u_pol, u_cel, u_kor = np.arange(1, pol + 1), np.arange(1, perioda + 1), np.arange(1, koren + 1)
    w_pol = serija.rolling(pol).apply(lambda x: np.dot(x, u_pol) / u_pol.sum(), raw=True)
    w_cel = serija.rolling(perioda).apply(lambda x: np.dot(x, u_cel) / u_cel.sum(), raw=True)
    return float((2 * w_pol - w_cel).rolling(koren).apply(lambda x: np.dot(x, u_kor) / u_kor.sum(), raw=True).iloc[-1])


def razvrsti_vstop_in_ma(vstop, cena, h21, e21, e50, e200, html=True):
    tocke = [("Vstop", vstop), ("P", cena), ("HMA21", h21), ("E21", e21), ("E50", e50), ("E200", e200)]
    veljavne = [(ime, float(val)) for ime, val in tocke if val is not None and not np.isnan(val) and val > 0]
    if not veljavne:
        return "—"
    veljavne.sort(key=lambda x: list(x).pop(1), reverse=True)
    deli = []
    for ime, _ in veljavne:
        if html:
            if ime == "P":
                deli.append("<b style='color:#4FC3F7;'>P</b>")
            elif ime == "Vstop":
                deli.append("<b style='color:#FFD54F;'>Vstop</b>")
            else:
                deli.append(f"<span style='color:#B0BEC5;'>{ime}</span>")
        else:
            deli.append(ime)
    return " > ".join(deli)

@st.cache_data(ttl=120, show_spinner=False)
def pridobi_btc_14d_donose():
    try:
        ex_b = ccxt.binanceusdm()
        ohlcv_b = ex_b.fetch_ohlcv("BTC/USDT:USDT", timeframe="1d", limit=20)
        if ohlcv_b and len(ohlcv_b) >= 10:
            c_b = np.array([float(r[4]) for r in ohlcv_b])
            return np.diff(c_b) / c_b[:-1]
    except Exception:
        pass
    return None


@st.cache_data(ttl=120, show_spinner=False)
def preveri_stanje_kovanca_ma(simbol, vstop_cena):
    sim_clean = simbol.strip().upper()
    if not sim_clean.endswith("USDT"):
        sim_clean += "USDT"
    osnova = sim_clean[:-4]
    rez = {
        "cena": None, "1h_html": "—", "4h_html": "—", "1d_html": "—",
        "1h_txt": "—", "4h_txt": "—", "1d_txt": "—", "opozorila": [],
        "tf_podatki": {}, "atr_1h": None, "atr_4h": None, "atr_1d": None,
        "funding_pct": None, "next_funding_ms": None, "oi_usd": None, "beta_btc": 1.5
    }

    ex_mf = ccxt.mexc({"options": {"defaultType": "swap"}})
    ex_ms = ccxt.mexc({"options": {"defaultType": "spot"}})

    try:
        fr_d = ex_mf.fetch_funding_rate(f"{osnova}/USDT:USDT")
        if fr_d:
            if fr_d.get("fundingRate") is not None:
                rez["funding_pct"] = round(float(fr_d["fundingRate"]) * 100.0, 4)
            rez["next_funding_ms"] = fr_d.get("fundingTimestamp") or fr_d.get("nextFundingTime")
    except Exception:
        pass

    try:
        oi_d = ex_mf.fetch_open_interest(f"{osnova}/USDT:USDT")
        if oi_d:
            oi_v = oi_d.get("openInterestValue") or oi_d.get("openInterestAmount")
            if oi_v is not None:
                rez["oi_usd"] = float(oi_v)
    except Exception:
        pass

    for tf in ("15m", "1h", "4h", "1d"):
        data = None
        for ex, par in ((ex_mf, f"{osnova}/USDT:USDT"), (ex_ms, f"{osnova}/USDT")):
            try:
                data = ex.fetch_ohlcv(par, timeframe=tf, limit=210)
                if data and len(data) >= 25:
                    break
            except Exception:
                continue
        if not data or len(data) < 25:
            continue
        arr = np.array([[float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[5])] for r in data])
        vis, niz, zap, vol = arr[:, 1], arr[:, 2], arr[:, 3], arr[:, 4]
        s = pd.Series(zap)
        c = float(zap[-1])
        if rez["cena"] is None:
            rez["cena"] = c

        h21 = izracunaj_hma(s, 21)
        e21 = float(s.ewm(span=21, adjust=False).mean().iloc[-1])
        e50 = float(s.ewm(span=50, adjust=False).mean().iloc[-1]) if len(s) >= 45 else np.nan
        e200 = float(s.ewm(span=200, adjust=False).mean().iloc[-1]) if len(s) >= 180 else np.nan

        tr_arr = np.maximum(vis[1:] - niz[1:], np.maximum(np.abs(vis[1:] - zap[:-1]), np.abs(niz[1:] - zap[:-1])))
        atr_val = float(pd.Series(tr_arr).ewm(span=14, adjust=False).mean().iloc[-1]) if len(tr_arr) >= 5 else np.nan
        if tf == "1h":
            rez["atr_1h"] = atr_val
        elif tf == "4h":
            rez["atr_4h"] = atr_val
        elif tf == "1d":
            rez["atr_1d"] = atr_val
            btc_ret = pridobi_btc_14d_donose()
            if btc_ret is not None and len(zap) >= 16:
                k_ret = np.diff(zap[-16:]) / zap[-16:-1]
                n_min = min(len(btc_ret), len(k_ret))
                if n_min >= 8 and np.var(btc_ret[-n_min:]) > 0:
                    beta = float(np.cov(k_ret[-n_min:], btc_ret[-n_min:])[0, 1] / np.var(btc_ret[-n_min:]))
                    rez["beta_btc"] = round(max(0.2, min(4.5, beta)), 2)

        n_vw = min(24, len(zap))
        tp_v = (vis[-n_vw:] + niz[-n_vw:] + zap[-n_vw:]) / 3.0
        v_sum = float(np.sum(vol[-n_vw:]))
        vwap_val = float(np.sum(tp_v * vol[-n_vw:]) / v_sum) if v_sum > 0 else c
        vwap_pct = ((c - vwap_val) / vwap_val) * 100.0 if vwap_val > 0 else 0.0

        delta = s.diff()
        gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
        loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
        rs = gain / loss.replace(0, np.nan)
        rsi_s = 100.0 - (100.0 / (1.0 + rs))
        rsi_val = float(rsi_s.iloc[-1]) if not np.isnan(rsi_s.iloc[-1]) else 50.0
        rsi_ma = float(rsi_s.rolling(14).mean().iloc[-1]) if len(rsi_s) >= 20 else rsi_val

        r_min = rsi_s.rolling(14).min()
        r_max = rsi_s.rolling(14).max()
        stoch_raw = ((rsi_s - r_min) / (r_max - r_min).replace(0, np.nan)) * 100.0
        stoch_k = float(stoch_raw.rolling(3).mean().iloc[-1]) if len(stoch_raw) >= 18 else 50.0
        stoch_d = float(stoch_raw.rolling(3).mean().rolling(3).mean().iloc[-1]) if len(stoch_raw) >= 20 else 50.0

        rvol_val = float(vol[-1] / np.mean(vol[-21:-1])) if len(vol) >= 22 and np.mean(vol[-21:-1]) > 0 else 1.0

        rez["tf_podatki"][tf] = {
            "e21": e21, "h21": h21, "vwap_pct": round(vwap_pct, 2),
            "rsi": round(rsi_val, 1), "rsi_nad_ma": rsi_val >= rsi_ma,
            "stoch_k": round(stoch_k, 1), "stoch_d": round(stoch_d, 1),
            "rvol": round(rvol_val, 2)
        }

        if tf in ("1h", "4h", "1d"):
            rez[f"{tf}_html"] = razvrsti_vstop_in_ma(vstop_cena, c, h21, e21, e50, e200, html=True)
            rez[f"{tf}_txt"] = razvrsti_vstop_in_ma(vstop_cena, c, h21, e21, e50, e200, html=False)

            for ime, val in (("HMA21", h21), ("E21", e21), ("E50", e50), ("E200", e200)):
                if not np.isnan(val) and val > 0:
                    odmik = ((c - val) / val) * 100.0
                    if abs(odmik) <= 0.5:
                        rez["opozorila"].append(f"{tf.upper()} cena tik ob {ime} ({odmik:+.2f}%)")
    return rez


def izdelaj_isolated_diagnozo(tr, ma_info, tren_c, pnl_usd, roe_pct, margin_u, prosto_fut, df_screener, journal):
    smer = tr["smer"]
    je_long = smer == "LONG"
    vstop = float(tr["vstop"])
    vzvod = max(1, int(tr.get("vzvod", 1)))
    poz_usd = float(tr.get("pozicija_usd") or (margin_u * vzvod))
    kolicina = poz_usd / vstop if vstop > 0 else 0.0

    liq_api = tr.get("liq")
    if liq_api and float(liq_api) > 0:
        liq_cena = float(liq_api)
        liq_vir = "MEXC API"
    else:
        mmr = 0.005
        liq_cena = vstop * (1.0 - (1.0 / vzvod) + mmr) if je_long else vstop * (1.0 + (1.0 / vzvod) - mmr)
        liq_vir = "Izračun Isolated"

    odmik_liq_pct = abs((tren_c - liq_cena) / tren_c) * 100.0 if tren_c > 0 else 0.0
    liq_ogrozena = (tren_c <= liq_cena) if je_long else (tren_c >= liq_cena)
    if liq_ogrozena:
        odmik_liq_pct = 0.0

    atr_1d = ma_info.get("atr_1d")
    atr_4h = ma_info.get("atr_4h")
    atr_1h = ma_info.get("atr_1h")
    atr_1d_pct = (atr_1d / tren_c * 100.0) if (atr_1d and not np.isnan(atr_1d) and tren_c > 0) else 5.0
    liq_vs_atr = round(odmik_liq_pct / max(0.5, atr_1d_pct), 2)

    ciljna_liq = tren_c * (0.90 if je_long else 1.10)
    potreben_dodatek = 0.0
    if kolicina > 0:
        if je_long and liq_cena > ciljna_liq:
            potreben_dodatek = round((liq_cena - ciljna_liq) * kolicina, 2)
        elif (not je_long) and liq_cena < ciljna_liq:
            potreben_dodatek = round((ciljna_liq - liq_cena) * kolicina, 2)

    tocke = 50
    razlogi_plus, razlogi_minus = [], []
    tf_p = ma_info.get("tf_podatki", {})
    for tf_k, teza in (("15m", 6), ("1h", 12), ("4h", 15), ("1d", 17)):
        p_tf = tf_p.get(tf_k)
        if not p_tf:
            continue
        nad_e21 = tren_c >= p_tf["e21"]
        v_smer_e21 = nad_e21 if je_long else (not nad_e21)
        if v_smer_e21:
            tocke += teza // 2
            razlogi_plus.append(f"{tf_k.upper()} v smer EMA21")
        else:
            tocke -= teza // 2
            razlogi_minus.append(f"{tf_k.upper()} proti EMA21")

        st_ok = (p_tf["stoch_k"] >= p_tf["stoch_d"]) if je_long else (p_tf["stoch_k"] <= p_tf["stoch_d"])
        if st_ok:
            tocke += teza // 2
        else:
            tocke -= teza // 2

    p1h = tf_p.get("1h", {})
    if p1h:
        vw = p1h.get("vwap_pct", 0.0)
        if (je_long and vw > 0) or ((not je_long) and vw < 0):
            tocke += 5
            razlogi_plus.append(f"1H VWAP {vw:+.1f}%")
        else:
            tocke -= 5
            razlogi_minus.append(f"Proti 1H VWAP ({vw:+.1f}%)")

        e21_1h = p1h.get("e21", tren_c)
        razteg_e21 = ((tren_c - e21_1h) / e21_1h * 100.0) if e21_1h > 0 else 0.0
        if (je_long and razteg_e21 > 10.0) or ((not je_long) and razteg_e21 < -10.0):
            razlogi_minus.append(f"Močan razteg od 1H EMA21 ({razteg_e21:+.1f}%)")

    oi_24h, oi_4h, scr_rvol_1h = None, None, p1h.get("rvol", 1.0)
    if df_screener is not None and not df_screener.empty and "Kovanec" in df_screener.columns:
        vr_s = df_screener[df_screener["Kovanec"] == tr["kovanec"]]
        if not vr_s.empty:
            r0 = vr_s.iloc[0]
            oi_24h = r0.get("OI 24h %") if pd.notna(r0.get("OI 24h %")) else None
            oi_4h = r0.get("OI 4h %") if pd.notna(r0.get("OI 4h %")) else None
            if pd.notna(r0.get("RVOL 1H")):
                scr_rvol_1h = float(r0["RVOL 1H"])

    oi_rezim = "Nevtralen tok OI"
    if oi_24h is not None:
        cena_gor = tren_c >= vstop
        if cena_gor and oi_24h > 2.0:
            oi_rezim = "Svež kapital vstopa (Cena ↑ + OI ↑)"
            if je_long:
                tocke += 5
        elif cena_gor and oi_24h < -2.0:
            oi_rezim = "Short Squeeze / Zapiranje (Cena ↑ + OI ↓)"
        elif (not cena_gor) and oi_24h > 2.0:
            oi_rezim = "Novi Shorti / Pritisk (Cena ↓ + OI ↑)"
            if je_long:
                tocke -= 6
        elif (not cena_gor) and oi_24h < -2.0:
            oi_rezim = "Kapitulacija / Likvidacije (Cena ↓ + OI ↓)"

    score = int(max(5, min(98, tocke)))

    fr_pct = ma_info.get("funding_pct")
    fr_8h_usd = 0.0
    if fr_pct is not None:
        placnik = (je_long and fr_pct > 0) or ((not je_long) and fr_pct < 0)
        znesek_f = abs(poz_usd * (fr_pct / 100.0))
        fr_8h_usd = -znesek_f if placnik else znesek_f

    odst_txt = "—"
    nxt_ms = ma_info.get("next_funding_ms")
    if nxt_ms:
        sec_ost = max(0, int((float(nxt_ms) / 1000.0) - datetime.now().timestamp()))
        odst_txt = f"{sec_ost // 3600}h {(sec_ost % 3600) // 60}m"

    korak_atr = atr_4h if (atr_4h and not np.isnan(atr_4h) and atr_4h > 0) else (tren_c * 0.03)
    sl_predlog = round(tren_c - 1.5 * korak_atr, 6) if je_long else round(tren_c + 1.5 * korak_atr, 6)
    tp1_predlog = round(vstop + 1.5 * (1.5 * korak_atr), 6) if je_long else round(vstop - 1.5 * (1.5 * korak_atr), 6)
    tp2_predlog = round(vstop + 3.0 * (1.5 * korak_atr), 6) if je_long else round(vstop - 3.0 * (1.5 * korak_atr), 6)

    zgod_kov = [x for x in journal if x.get("status") == "ZAPRT" and x.get("kovanec") == tr["kovanec"]]
    zgod_txt = "Prvi posel na tem kovancu"
    if zgod_kov:
        zm_k = sum(1 for x in zgod_kov if float(x.get("pnl_usd", 0)) > 0)
        pnl_k = sum(float(x.get("pnl_usd", 0)) for x in zgod_kov)
        zgod_txt = f"{len(zgod_kov)} preteklih poslov (WR: {zm_k/len(zgod_kov)*100:.0f}%, PnL: {pnl_k:+.2f} USDT)"

    if liq_vs_atr < 1.2 or odmik_liq_pct < 6.0:
        akcija = "🚨 NEVARNOST LIKVIDACIJE — Zmanjšaj pozicijo ali postavi takojšen SL"
        status_ikona = "🔴"
    elif roe_pct >= 35.0 and score >= 60:
        akcija = "✅ ZAKLENI DOBIČEK — Premakni SL na Break-Even + zapri 50 % (TP1)"
        status_ikona = "🟢"
    elif score >= 65:
        akcija = "🟢 DRŽI POZICIJO — Struktura & zagon podpirata smer"
        status_ikona = "🟢"
    elif score <= 38 and pnl_usd < 0:
        akcija = "🟠 PROTI TRENDU — Razmisli o zmanjšanju izpostavljenosti / strog SL"
        status_ikona = "🟠"
    else:
        akcija = "🟡 NEVTRALNO / SLEDENJE — Drži z ATR Stop-Loss zaščito"
        status_ikona = "🟡"

    return {
        "score": score, "status_ikona": status_ikona, "akcija": akcija,
        "liq_cena": liq_cena, "liq_vir": liq_vir, "odmik_liq_pct": round(odmik_liq_pct, 2),
        "atr_1d_pct": round(atr_1d_pct, 2), "liq_vs_atr": liq_vs_atr,
        "potreben_dodatek": potreben_dodatek, "ciljna_liq": ciljna_liq,
        "razlogi_plus": razlogi_plus, "razlogi_minus": razlogi_minus,
        "oi_24h": oi_24h, "oi_4h": oi_4h, "oi_rezim": oi_rezim, "rvol_1h": scr_rvol_1h,
        "fr_pct": fr_pct, "fr_8h_usd": fr_8h_usd, "odst_txt": odst_txt,
        "sl_predlog": sl_predlog, "tp1_predlog": tp1_predlog, "tp2_predlog": tp2_predlog,
        "zgod_txt": zgod_txt, "beta_btc": ma_info.get("beta_btc", 1.5)
    }
    

def uvozi_in_osvezi_mexc(api_key, api_secret, journal):
    if not api_key or not api_secret:
        return 0, "Najprej vpiši MEXC API Key in Secret v zavihku Alarmi."
    sprememb = 0
    odprti_map = {f"{t['kovanec']}_{t['smer']}": t for t in journal if t["status"] == "ODPRT"}
    aktivni_na_mexc = set()
    prosto_fut, prosto_spot = 0.0, 0.0

    try:
        ex_f = ccxt.mexc({"apiKey": api_key.strip(), "secret": api_secret.strip(), "options": {"defaultType": "swap"}})
        try:
            bil_f = ex_f.fetch_balance({"type": "swap"})
            prosto_fut = float(bil_f.get("USDT", {}).get("free") or bil_f.get("free", {}).get("USDT") or 0)
            if prosto_fut == 0:
                info_data = bil_f.get("info", {}).get("data", [])
                if isinstance(info_data, dict):
                    info_data = [info_data]
                for item in info_data:
                    if str(item.get("currency", "")).upper() in ("USDT", "USDC"):
                        prosto_fut += float(item.get("availableBalance") or item.get("availableCash") or item.get("free") or 0)
        except Exception as e_bal:
            st.session_state["mexc_bal_err"] = str(e_bal)
       

        pozicije = ex_f.fetch_positions()
        for p in pozicije:
            inf = p.get("info", {})
            im = float(p.get("initialMargin") or inf.get("im") or 0)
            vzvod = int(float(p.get("leverage") or inf.get("leverage") or 1))
            vstop = float(p.get("entryPrice") or inf.get("holdAvgPrice") or 0)
            if vstop <= 0:
                continue
            velikost_usd = (im * vzvod) if im > 0 else abs(float(p.get("notional") or 0))
            if velikost_usd <= 0:
                continue
            ccxt_sym = str(p.get("symbol", ""))
            sim = next(iter(ccxt_sym.split(":"))).replace("/", "")
            smer = "LONG" if str(p.get("side", "")).lower() == "long" else "SHORT"
            ts_ms = inf.get("createTime") or inf.get("openTime")
            par_swap = f"{sim[:-4]}/USDT:USDT" if sim.endswith("USDT") else ccxt_sym
            try:
                moji_posli = ex_f.fetch_my_trades(par_swap, limit=50)
                if moji_posli:
                    moji_posli.sort(key=lambda x: float(x.get("timestamp") or 0), reverse=True)
                    vstop_smer = "buy" if smer == "LONG" else "sell"
                    aktualni_vstopi = []
                    for t in moji_posli:
                        t_ts = float(t.get("timestamp") or 0)
                        if t_ts <= 0:
                            continue
                        t_side = str(t.get("side", "")).lower()
                        t_info = t.get("info", {})
                        je_zapiranje = str(t_info.get("openType") or "").lower() == "close" or (t_side != vstop_smer)
                        if je_zapiranje:
                            if aktualni_vstopi:
                                break
                            continue
                        aktualni_vstopi.append(t_ts)
                    if aktualni_vstopi:
                        ts_ms = min(aktualni_vstopi)
            except Exception:
                pass
            cas_odprtja = datetime.fromtimestamp(float(ts_ms) / 1000.0).strftime("%Y-%m-%d %H:%M") if ts_ms else None
                    
            mexc_pnl = p.get("unrealizedPnl") if p.get("unrealizedPnl") is not None else inf.get("unrealisedPnl")
            mexc_mark = p.get("markPrice") or inf.get("markPrice")
            mexc_liq = p.get("liquidationPrice") or inf.get("liquidatePrice")

            kljuc = f"{sim}_{smer}"
            aktivni_na_mexc.add(kljuc)
            if kljuc in odprti_map:
                tr = odprti_map[kljuc]
                tr["vstop"] = vstop
                tr["pozicija_usd"] = round(velikost_usd, 2)
                tr["margin_usd"] = round(im if im > 0 else velikost_usd / max(1, vzvod), 2)
                tr["vzvod"] = vzvod
                if mexc_pnl is not None:
                    tr["mexc_pnl"] = round(float(mexc_pnl), 2)
                if mexc_mark:
                    tr["mexc_mark"] = float(mexc_mark)
                if mexc_liq:
                    tr["liq"] = float(mexc_liq)
                if cas_odprtja:
                    tr["cas_vstopa"] = cas_odprtja
                sprememb += 1
            else:
                journal.append({
                    "id": int(datetime.now().timestamp() * 1000) + sprememb,
                    "status": "ODPRT", "tip_trga": "FUT",
                    "cas_vstopa": cas_odprtja, "cas_izstopa": "",
                    "kovanec": sim, "smer": smer, "vstop": vstop,
                    "sl": round(vstop * (0.95 if smer == "LONG" else 1.05), 6),
                    "tp": round(vstop * (1.10 if smer == "LONG" else 0.90), 6),
                    "liq": float(mexc_liq) if mexc_liq else None,
                    "mexc_pnl": round(float(mexc_pnl), 2) if mexc_pnl is not None else None,
                    "mexc_mark": float(mexc_mark) if mexc_mark else None,
                    "pozicija_usd": round(velikost_usd, 2),
                    "margin_usd": round(im if im > 0 else velikost_usd / max(1, vzvod), 2),
                    "vzvod": vzvod, "tveganje_usd": round(velikost_usd * 0.05, 2),
                    "izstop": None, "pnl_usd": 0.0, "rr_dosezen": 0.0, "opomba": "MEXC Futures"
                })
                sprememb += 1
    except Exception as e:
        st.warning(f"MEXC Futures opozorilo: {e}")

    try:
        ex_s = ccxt.mexc({"apiKey": api_key.strip(), "secret": api_secret.strip(), "options": {"defaultType": "spot"}})
        bilanca = ex_s.fetch_balance()
        prosto_spot = float(bilanca.get("USDT", {}).get("free") or bilanca.get("free", {}).get("USDT") or 0)
        tickers = ex_s.fetch_tickers()
        for kovanec, znesek in bilanca.get("total", {}).items():
            kol = float(znesek or 0)
            if kol <= 0 or kovanec in ("USDT", "USDC", "USD"):
                continue
            par = f"{kovanec}/USDT"
            cena = float(tickers.get(par, {}).get("last") or 0)
            vrednost_usd = kol * cena
            if vrednost_usd < 1.0:
                continue
            sim = f"{kovanec}USDT"
            kljuc = f"{sim}_LONG"
            if kljuc not in odprti_map and kljuc not in aktivni_na_mexc:
                journal.append({
                    "id": int(datetime.now().timestamp() * 1000) + sprememb,
                    "status": "ODPRT", "tip_trga": "SPOT",
                    "cas_vstopa": datetime.now().strftime("%Y-%m-%d %H:%M"), "cas_izstopa": "",
                    "kovanec": sim, "smer": "LONG", "vstop": cena,
                    "sl": round(cena * 0.90, 6), "tp": round(cena * 1.25, 6),
                    "pozicija_usd": round(vrednost_usd, 2), "margin_usd": round(vrednost_usd, 2),
                    "vzvod": 1, "tveganje_usd": round(vrednost_usd * 0.10, 2),
                    "izstop": None, "pnl_usd": 0.0, "rr_dosezen": 0.0, "opomba": f"MEXC Spot ({kol:g} enot)"
                })
                sprememb += 1
    except Exception:
        pass

    st.session_state["mexc_prosto_usdt"] = round(prosto_fut + prosto_spot, 2)
    st.session_state["mexc_prosto_detajl"] = f"Fut: {prosto_fut:,.2f} + Spot: {prosto_spot:,.2f}"
    shrani_journal(journal)
    return sprememb, f"Sinhroniziranih {sprememb} aktivnih pozicij z MEXC."

def uvozi_zgodovino_z_mexc(api_key, api_secret, journal, datum_od="2026-07-01"):
    if not api_key or not api_secret:
        return 0, "Najprej vpiši MEXC API Key in Secret v zavihku Alarmi."
    import hashlib
    import hmac
    import urllib.parse
    import urllib.request

    zacetek_ms = int(datetime.strptime(datum_od, "%Y-%m-%d").timestamp() * 1000)
    obstojece_id = {str(t.get("mexc_trade_id", "")) for t in journal}
    dodanih = 0
    k_str = api_key.strip()
    s_str = api_secret.strip()

    try:
        for stran in range(1, 6):
            ts_req = str(int(datetime.now().timestamp() * 1000))
            query_str = f"page_num={stran}&page_size=100"
            podpis_niz = f"{k_str}{ts_req}{query_str}"
            podpis = hmac.new(s_str.encode("utf-8"), podpis_niz.encode("utf-8"), hashlib.sha256).hexdigest()

            host_mexc = "contract" + ".mexc.com"
            url = f"https://{host_mexc}/api/v1/private/position/list/history_positions?{query_str}"

            req = urllib.request.Request(url, headers={
                "ApiKey": k_str,
                "Request-Time": ts_req,
                "Signature": podpis,
                "Content-Type": "application/json",
                "User-Agent": "Mozilla/5.0"
            })
            with urllib.request.urlopen(req, timeout=12) as resp:
                odgovor = json.loads(resp.read().decode("utf-8"))

            if not isinstance(odgovor, dict) or not odgovor.get("success", True):
                return dodanih, f"MEXC odgovor: {odgovor.get('message', odgovor)}"

            seznam = odgovor.get("data", [])
            if not seznam:
                break

            for p in seznam:
                ts_zap = float(p.get("updateTime") or p.get("createTime") or 0)
                if ts_zap > 0 and ts_zap < zacetek_ms:
                    continue
                pid = str(p.get("positionId") or f"{ts_zap}_{p.get('symbol')}")
                if pid in obstojece_id:
                    continue
                sim = str(p.get("symbol", "")).replace("_", "")
                smer = "LONG" if int(p.get("positionType") or 1) == 1 else "SHORT"
                vstop = float(p.get("openAvgPrice") or 0)
                izstop = float(p.get("closeAvgPrice") or 0)
                pnl = float(p.get("realised") or p.get("closeProfitLoss") or 0)
                im = float(p.get("im") or 0)
                vzvod = int(float(p.get("leverage") or 1))
                ts_odp = float(p.get("createTime") or ts_zap)

                cas_odp_str = datetime.fromtimestamp(ts_odp / 1000.0).strftime("%Y-%m-%d %H:%M") if ts_odp > 0 else "—"
                cas_zap_str = datetime.fromtimestamp(ts_zap / 1000.0).strftime("%Y-%m-%d %H:%M") if ts_zap > 0 else "—"
                tvg = round(im * 0.25, 2) if im > 0 else 10.0

                journal.append({
                    "id": int(datetime.now().timestamp() * 1000) + dodanih,
                    "mexc_trade_id": pid,
                    "status": "ZAPRT",
                    "tip_trga": "FUT",
                    "cas_vstopa": cas_odp_str,
                    "cas_izstopa": cas_zap_str,
                    "kovanec": sim,
                    "smer": smer,
                    "vstop": vstop,
                    "izstop": izstop,
                    "sl": vstop,
                    "tp": izstop,
                    "pozicija_usd": round(im * vzvod, 2),
                    "margin_usd": round(im, 2),
                    "vzvod": vzvod,
                    "tveganje_usd": tvg,
                    "pnl_usd": round(pnl, 2),
                    "rr_dosezen": round(pnl / max(0.1, tvg), 2),
                    "opomba": "MEXC Futures zgodovina"
                })
                obstojece_id.add(pid)
                dodanih += 1

        if dodanih > 0:
            shrani_journal(journal)
        return dodanih, f"Iz zgodovine MEXC (od {datum_od}) uvoženih {dodanih} zaprtih pozicij."
    except Exception as e:
        return 0, f"MEXC zgodovina napaka: {e}"

def sestavi_povezave(simbol, tip_trga="FUT"):
    www = chr(119) * 3
    osnova = simbol[:-4] if simbol.endswith("USDT") else simbol
    cista = osnova
    for pref in ("1000000", "10000", "1000", "1M"):
        if osnova.startswith(pref) and len(osnova) > len(pref) + 1:
            cista = osnova[len(pref):]
            break
    mexc_url = "/".join(["https:", "", www + ".mexc.com", "futures" if tip_trga == "FUT" else "exchange", osnova + "_USDT"])
    tv_url = "/".join(["https:", "", www + ".tradingview.com", "chart", TV_LAYOUT_ID, "?symbol=MEXC:" + simbol + (".P" if tip_trga == "FUT" else "")])
    cmc_url = "/".join(["https:", "", "coinmarketcap.com", "currencies", cista.lower(), "#markets"])
    return mexc_url, tv_url, cmc_url


def prikazi_trade_journal(df, cfg, poslji_gm_fn):
    journal = nalozi_journal()
    predlog = st.session_state.get("predlog_trade", {})

    tab_odprti, tab_journal, tab_stat, tab_vnos = st.tabs(["🟢 Odprte pozicije (V živo)", "📒 Trading Journal", "📊 Statistika & Rentgen", "➕ Nov ročni vnos"])

    odprti = [t for t in journal if t["status"] == "ODPRT"]
    zaprti = [t for t in journal if t["status"] == "ZAPRT"]

    with tab_odprti:
        izracuni_odprtih = []
        skupni_vlozek = 0.0
        skupni_pnl = 0.0
        tg_porocilo = []

        for tr in odprti:
            ma_info = preveri_stanje_kovanca_ma(tr["kovanec"], tr["vstop"])
            tren_c = tr.get("mexc_mark") or ma_info["cena"] or tr["vstop"]
            margin_u = float(tr.get("margin_usd") or (tr["pozicija_usd"] / max(1, tr.get("vzvod", 1))))
            if tr.get("mexc_pnl") is not None:
                pnl_usd = float(tr["mexc_pnl"])
                roe_pct = (pnl_usd / margin_u) * 100.0 if margin_u > 0 else 0.0
            else:
                razlika = (tren_c - tr["vstop"]) if tr["smer"] == "LONG" else (tr["vstop"] - tren_c)
                pnl_pct = (razlika / tr["vstop"]) * 100.0 if tr["vstop"] > 0 else 0.0
                pnl_usd = tr["pozicija_usd"] * (pnl_pct / 100.0)
                roe_pct = pnl_pct * tr["vzvod"]
            skupni_vlozek += margin_u
            skupni_pnl += pnl_usd
            izracuni_odprtih.append((tr, ma_info, tren_c, pnl_usd, roe_pct, margin_u))
            tg_porocilo.append(f"{tr['kovanec']} ({tr['smer']}): {tren_c:.5f} | PnL: {pnl_usd:+.2f} ({roe_pct:+.1f}%)\n1H: {ma_info['1h_txt']} | 4H: {ma_info['4h_txt']} | 1D: {ma_info['1d_txt']}")

        pnl_barva = "#2ECC71" if skupni_pnl >= 0 else "#E74C3C"
        skupni_roe = (skupni_pnl / skupni_vlozek * 100.0) if skupni_vlozek > 0 else 0.0
        if st.session_state.get("mexc_prosto_usdt") is None and cfg.get("mexc_api_key") and cfg.get("mexc_api_secret"):
            try:
                _ex_f = ccxt.mexc({"apiKey": cfg["mexc_api_key"].strip(), "secret": cfg["mexc_api_secret"].strip(), "options": {"defaultType": "swap"}})
                _bf = _ex_f.fetch_balance()
                _pf = float(_bf.get("USDT", {}).get("free") or _bf.get("free", {}).get("USDT") or 0)
                _ex_s = ccxt.mexc({"apiKey": cfg["mexc_api_key"].strip(), "secret": cfg["mexc_api_secret"].strip(), "options": {"defaultType": "spot"}})
                _bs = _ex_s.fetch_balance()
                _ps = float(_bs.get("USDT", {}).get("free") or _bs.get("free", {}).get("USDT") or 0)
                st.session_state["mexc_prosto_usdt"] = round(_pf + _ps, 2)
                st.session_state["mexc_prosto_detajl"] = f"Fut: {_pf:,.2f} + Spot: {_ps:,.2f}"
            except Exception:
                pass
        prosto_u = st.session_state.get("mexc_prosto_usdt")
        err_b = st.session_state.get("mexc_bal_err", "")
        err_txt = f" <span style='color:#FF8A80;'>[{err_b[:80]}]</span>" if err_b else ""
        prosto_txt = f" &nbsp;|&nbsp; Razpoložljiva prosta sredstva: <b style='color:#4FC3F7; font-size:16px;'>{prosto_u:,.2f} USDT</b> <span style='font-size:12px;color:#B0BEC5;'>({st.session_state.get('mexc_prosto_detajl', '')})</span>{err_txt}" if prosto_u is not None else ""


        top_l, top_r1, top_r2 = st.columns([6.4, 1.2, 1.4])
        with top_l:
            st.markdown(
                f"<div style='background:#002B17; border:1px solid #1E6B47; border-radius:6px; padding:8px 14px; font-size:15px;'>"
                f"Odprtih pozicij: <b>{len(odprti)}</b> &nbsp;|&nbsp; "
                f"Skupni vložek: <b>{skupni_vlozek:,.2f}</b> &nbsp;|&nbsp; "
                f"Kumulativni PnL: <b style='color:{pnl_barva}; font-size:16px;'>{skupni_pnl:+,.2f} ({skupni_roe:+.1f}%)</b>"
                f"{prosto_txt}"
                f"</div>",
                unsafe_allow_html=True
            )
        with top_r1:
            if st.button("🔄 Sinhroniziraj MEXC", use_container_width=True):
                st_spr, msg_m = uvozi_in_osvezi_mexc(cfg.get("mexc_api_key", ""), cfg.get("mexc_api_secret", ""), journal)
                st.toast(msg_m)
                st.rerun()
        with top_r2:
            if st.button("📧 Pošlji stanje na Gmail", use_container_width=True):
                ok = poslji_gm_fn(cfg.get("gmail_user", ""), cfg.get("gmail_app_pass", ""), cfg.get("gmail_to", ""), "[Super Screener PRO] Stanje odprtih tradeov (1H/4H/1D MA)", "\n\n".join(tg_porocilo))
                st.toast("✅ Poslano na Gmail!" if ok else "⚠️ Preveri Gmail nastavitve.")

        if not izracuni_odprtih:
            st.info("Ni odprtih pozicij. Klikni '🔄 Sinhroniziraj MEXC' za uvoz z borze.")
        else:
            long_usd = sum(float(t.get("pozicija_usd") or (m * t.get("vzvod", 1))) for t, _, _, _, _, m in izracuni_odprtih if t["smer"] == "LONG")
            short_usd = sum(float(t.get("pozicija_usd") or (m * t.get("vzvod", 1))) for t, _, _, _, _, m in izracuni_odprtih if t["smer"] == "SHORT")
            neto_usd = long_usd - short_usd
            skupni_kapital = skupni_vlozek + float(prosto_u or 0.0)
            ef_vzvod = (long_usd + short_usd) / max(1.0, skupni_kapital)
            btc_padec_3 = sum(
                (float(t.get("pozicija_usd") or (m * t.get("vzvod", 1))) * mi.get("beta_btc", 1.5) * (-0.03 if t["smer"] == "LONG" else 0.03))
                for t, mi, _, _, _, m in izracuni_odprtih
            )
            btc_rast_3 = -btc_padec_3

            st.markdown(
                f"<div style='background:#061F13; border:1px solid #1E6B47; border-radius:6px; padding:6px 14px; font-size:13.5px; margin-bottom:6px;'>"
                f"🌐 <b>Portfeljski Radar (ISOLATED):</b> &nbsp;"
                f"LONG: <b style='color:#2ECC71;'>{long_usd:,.0f} $</b> | SHORT: <b style='color:#E74C3C;'>{short_usd:,.0f} $</b> | "
                f"Neto izpostavljenost: <b>{neto_usd:+,.0f} $</b> (Ef. vzvod: <b>{ef_vzvod:.1f}x</b>) &nbsp;|&nbsp; "
                f"BTC Stres-Test: ob <b>-3% BTC</b> &rarr; <b style='color:{'#2ECC71' if btc_padec_3>=0 else '#E74C3C'};'>{btc_padec_3:+,.2f} $</b> | "
                f"ob <b>+3% BTC</b> &rarr; <b style='color:{'#2ECC71' if btc_rast_3>=0 else '#E74C3C'};'>{btc_rast_3:+,.2f} $</b>"
                f"</div>",
                unsafe_allow_html=True
            )

            flt_trg_col, srt_odp_col, _ = st.columns([2.2, 3.2, 4.6])
            with flt_trg_col:
                f_trg_odp = st.selectbox(
                    "Trg odprtih:",
                    ["🌐 Vsi trgi (Futures + Spot)", "⚡ Samo Futures", "💰 Samo Spot"],
                    label_visibility="collapsed",
                    key="odp_filter_trg"
                )
            with srt_odp_col:
                s_odp_po = st.selectbox(
                    "Razvrsti odprte:",
                    [
                        "📊 Privzeto (vrstni red vnosa)",
                        "📈 PnL % / ROE (najvišji dobiček najprej)",
                        "📉 PnL % / ROE (največja izguba najprej)",
                        "💰 Velikost pozicije $ (največja najprej)",
                        "💵 Velikost pozicije $ (najmanjša najprej)",
                        "💲 PnL $ (največji dobiček $ najprej)",
                        "🔻 PnL $ (največja izguba $ najprej)",
                        "🆕 Najnovejši tradei (najkrajše trajanje najprej)",
                        "⏳ Najstarejši tradei (najdaljše trajanje najprej)",
                    ],
                    label_visibility="collapsed",
                    key="odp_sort_po"
                )

            prikaz_odprtih = list(izracuni_odprtih)
            if f_trg_odp == "⚡ Samo Futures":
                prikaz_odprtih = [x for x in prikaz_odprtih if str(x[0].get("tip_trga") or ("SPOT" if int(x[0].get("vzvod") or 1) == 1 and "SPOT" in str(x[0].get("opomba", "")).upper() else "FUT")).upper() != "SPOT"]
            elif f_trg_odp == "💰 Samo Spot":
                prikaz_odprtih = [x for x in prikaz_odprtih if str(x[0].get("tip_trga") or ("SPOT" if int(x[0].get("vzvod") or 1) == 1 and "SPOT" in str(x[0].get("opomba", "")).upper() else "FUT")).upper() == "SPOT"]

            if "PnL % / ROE (najvišji" in s_odp_po:
                prikaz_odprtih.sort(key=lambda x: x[4], reverse=True)
            elif "PnL % / ROE (največja izguba" in s_odp_po:
                prikaz_odprtih.sort(key=lambda x: x[4])
            elif "Velikost pozicije $ (največja" in s_odp_po:
                prikaz_odprtih.sort(key=lambda x: float(x[0].get("pozicija_usd") or (x[5] * max(1, x[0].get("vzvod", 1)))), reverse=True)
            elif "Velikost pozicije $ (najmanjša" in s_odp_po:
                prikaz_odprtih.sort(key=lambda x: float(x[0].get("pozicija_usd") or (x[5] * max(1, x[0].get("vzvod", 1)))))
            elif "PnL $ (največji" in s_odp_po:
                prikaz_odprtih.sort(key=lambda x: x[3], reverse=True)
            elif "PnL $ (največja izguba" in s_odp_po:
                prikaz_odprtih.sort(key=lambda x: x[3])
            elif "Najnovejši tradei" in s_odp_po:
                prikaz_odprtih.sort(key=lambda x: str(x[0].get("cas_vstopa") or ""), reverse=True)
            elif "Najstarejši tradei" in s_odp_po:
                prikaz_odprtih.sort(key=lambda x: str(x[0].get("cas_vstopa") or "9999"))

            for tr, ma_info, tren_c, pnl_usd, roe_pct, margin_u in prikaz_odprtih:

                mexc_u, tv_u, _ = sestavi_povezave(tr["kovanec"], tr.get("tip_trga", "FUT"))
                smer_badge = "<span style='color:#2ECC71;font-weight:700;'>LONG</span>" if tr["smer"] == "LONG" else "<span style='color:#E74C3C;font-weight:700;'>SHORT</span>"
                p_col = "#2ECC71" if pnl_usd >= 0 else "#E74C3C"
                trajanje = oblikuj_trajanje(tr.get("cas_vstopa", ""))
                premik_cene_pct = (((tren_c - tr["vstop"]) / tr["vstop"]) * 100.0) if tr["vstop"] > 0 else 0.0
                premik_uspesen = premik_cene_pct >= 0 if tr["smer"] == "LONG" else premik_cene_pct <= 0
                premik_barva = "#2ECC71" if premik_uspesen else "#E74C3C"

                diag = izdelaj_isolated_diagnozo(tr, ma_info, tren_c, pnl_usd, roe_pct, margin_u, float(prosto_u or 0.0), df, journal)

                col_levi, col_desni, col_gumbi = st.columns([3.4, 5.4, 1.2])
                with col_levi:
                    st.markdown(
                        f"<div style='font-size:14px; line-height:1.45; padding:5px 0;'>"
                        f"<a href='{mexc_u}' target='_blank' style='color:#76B893; font-weight:700; text-decoration:none; font-size:15px;'>{tr['kovanec']} ↗</a> "
                        f"<a href='{tv_u}' target='_blank' style='color:#90CAF9; font-size:12.5px; text-decoration:none;'>[TV ↗]</a> "
                        f"{smer_badge} <b>{tr['vzvod']}x</b> <span style='font-size:11.5px; color:#A5D6A7;'>[ISOLATED]</span> &nbsp;|&nbsp; Vložek: <b>{margin_u:.2f}</b> &nbsp;|&nbsp; "
                        f"PnL: <b style='color:{p_col};'>{pnl_usd:+.2f} ({roe_pct:+.1f}%)</b><br>"
                        f"<span style='color:#CFD8DC; font-size:13.5px;'>Vstop: <b>{tr['vstop']:.6g}</b> &rarr; P: <b>{tren_c:.6g}</b> (<b style='color:{premik_barva};'>{premik_cene_pct:+.2f}%</b>) &nbsp;|&nbsp; Odprto: {tr.get('cas_vstopa', '—')} (<b>{trajanje}</b>)</span>"
                        f"</div>",
                        unsafe_allow_html=True
                    )
                with col_desni:
                    st.markdown(
                        f"<div style='font-size:13.5px; line-height:1.45; padding:8px 0;'>"
                        f"<b>1H:</b> {ma_info['1h_html']} &nbsp;||&nbsp; <b>4H:</b> {ma_info['4h_html']} &nbsp;||&nbsp; <b>1D:</b> {ma_info['1d_html']}"
                        f"</div>",
                        unsafe_allow_html=True
                    )
                with col_gumbi:
                    b_c1, b_c2 = st.columns([1.3, 0.7])
                    with b_c1:
                        if st.button("Zapri", key=f"zap_{tr['id']}", use_container_width=True):
                            for item in journal:
                                if item["id"] == tr["id"]:
                                    item["status"] = "ZAPRT"
                                    item["cas_izstopa"] = datetime.now().strftime("%Y-%m-%d %H:%M")
                                    item["izstop"] = tren_c
                                    item["pnl_usd"] = round(pnl_usd, 2)
                                    item["rr_dosezen"] = round(pnl_usd / max(0.1, item.get("tveganje_usd", 10.0)), 2)
                            shrani_journal(journal)
                            st.rerun()
                    with b_c2:
                        if st.button("🗑️", key=f"del_{tr['id']}", help="Izbriši napačen vnos", use_container_width=True):
                            journal = [x for x in journal if x["id"] != tr["id"]]
                            shrani_journal(journal)
                            st.rerun()

                oi_povz = f"OI 24h: {diag['oi_24h']:+.1f}%" if diag["oi_24h"] is not None else "OI: —"
                naslov_exp = (
                    f"{diag['status_ikona']} ISOLATED Diagnoza: {diag['score']}/100 | "
                    f"Liq: {diag['liq_cena']:.6g} (-{diag['odmik_liq_pct']:.1f}%, {diag['liq_vs_atr']}x 1D ATR) | "
                    f"{oi_povz} | {diag['akcija']}"
                )
                with st.expander(naslov_exp, expanded=False):
                    d_c1, d_c2, d_c3, d_c4 = st.columns(4)
                    with d_c1:
                        st.markdown("**1️⃣ Likvidacijska varnost (ISOLATED)**")
                        st.markdown(
                            f"* **Liq. cena ({diag['liq_vir']}):** `{diag['liq_cena']:.6g}`\n"
                            f"* **Odmik od P:** **{diag['odmik_liq_pct']:.2f}%** (1D ATR: `{diag['atr_1d_pct']:.1f}%`)\n"
                            f"* **Varnostni faktor:** **{diag['liq_vs_atr']}x 1D ATR** {'(✅ Varno)' if diag['liq_vs_atr'] >= 2.0 else ('(⚠️ Tesno)' if diag['liq_vs_atr'] >= 1.2 else '(🚨 Kritično)')}\n"
                            f"* **Dokup kritja za -10% Liq:** `{diag['potreben_dodatek']:.2f} USDT` "
                            f"{'(izvedljivo iz prostih sredstev)' if diag['potreben_dodatek'] <= float(prosto_u or 0) else '(presega prosta sredstva — raje pusti izoliran stop)'}"
                        )
                    with d_c2:
                        st.markdown("**2️⃣ Struktura & Zagon (MTF)**")
                        tf_p = ma_info.get("tf_podatki", {})
                        vrst_tf = []
                        for tf_k in ("15m", "1h", "4h", "1d"):
                            if tf_k in tf_p:
                                p_t = tf_p[tf_k]
                                vrst_tf.append(f"`{tf_k.upper()}`: RSI **{p_t['rsi']}** | Stoch **{p_t['stoch_k']}/{p_t['stoch_d']}** | VWAP **{p_t['vwap_pct']:+.1f}%**")
                        st.markdown("\n".join(f"* {v}" for v in vrst_tf) if vrst_tf else "* Ni MTF podatkov")
                        if diag["razlogi_minus"]:
                            st.caption("⚠️ Opozorila: " + ", ".join(diag["razlogi_minus"][:3]))
                    with d_c3:
                        st.markdown("**3️⃣ Open Interest, RVOL & Funding**")
                        fr_s = f"{diag['fr_pct']:+.4f}% ({diag['fr_8h_usd']:+.3f} $/8h)" if diag["fr_pct"] is not None else "—"
                        st.markdown(
                            f"* **Režim toka:** {diag['oi_rezim']}\n"
                            f"* **OI 4h / 24h:** `{diag['oi_4h']:+.1f}%` / `{diag['oi_24h']:+.1f}%`" if (diag["oi_4h"] is not None and diag["oi_24h"] is not None) else f"* **OI 24h:** `{diag['oi_24h']:+.1f}%`" if diag["oi_24h"] is not None else "* **OI:** Ni podatka"
                        )
                        st.markdown(
                            f"* **RVOL 1H:** `{diag['rvol_1h']:.2f}x` | **Beta vs BTC:** `{diag['beta_btc']}x`\n"
                            f"* **Funding Rate:** `{fr_s}` (naslednji čez **{diag['odst_txt']}**)"
                        )
                    with d_c4:
                        st.markdown("**4️⃣ Pametni ATR Načrt & Statistika**")
                        st.markdown(
                            f"* **Predlog SL (1.5x 4H ATR):** `{diag['sl_predlog']:.6g}`\n"
                            f"* **TP1 (+1.5R):** `{diag['tp1_predlog']:.6g}` | **TP2 (+3R):** `{diag['tp2_predlog']:.6g}`\n"
                            f"* **Tvoja zgodovina ({tr['kovanec']}):** {diag['zgod_txt']}"
                        )
                        if st.button("📌 Shrani diagnozo v opombo", key=f"diag_save_{tr['id']}", use_container_width=True):
                            for item in journal:
                                if item["id"] == tr["id"]:
                                    item["opomba"] = f"[{datetime.now().strftime('%d.%m %H:%M')} | Score {diag['score']}/100 | Liq {diag['liq_cena']:.5g}] {diag['akcija']}"
                            shrani_journal(journal)
                            st.toast("✅ Diagnoza shranjena v opombo posla!")
                            st.rerun()
                st.markdown("<div style='border-bottom:1px solid #1E2D24; margin-bottom:4px;'></div>", unsafe_allow_html=True)


    with tab_journal:
        datoteke_mexc = st.file_uploader(
            "📂 Izberi ali povleci obe MEXC datoteki (Futures Order History .xlsx / .csv)",
            type=["csv", "xlsx", "xls"],
            accept_multiple_files=True
        )
        if datoteke_mexc:
            try:
                obstojece_klj = {f"{t['kovanec']}_{t['cas_izstopa'][:13]}_{round(float(t['pnl_usd']), 1)}" for t in journal}
                dod_skupaj = 0
                for dat in datoteke_mexc:
                    df_raw = pd.read_csv(dat, header=None) if dat.name.lower().endswith(".csv") else pd.read_excel(dat, header=None)
                    hdr_idx = 0
                    for idx_r, row_vals in df_raw.iterrows():
                        niz_r = " ".join(str(x).lower() for x in row_vals.values)
                        if "futures trading pair" in niz_r and "closing pnl" in niz_r:
                            hdr_idx = idx_r
                            break
                    df_imp = df_raw.iloc[hdr_idx + 1:].copy()
                    df_imp.columns = [str(c).strip() for c in df_raw.iloc[hdr_idx].values]

                    for _, r in df_imp.iterrows():
                        sim_raw = str(r.get("Futures Trading Pair") or "").replace("_", "").replace("/", "").strip()
                        if not sim_raw or sim_raw.lower() == "nan":
                            continue
                        status_ord = str(r.get("Status") or "").upper()
                        if status_ord not in ("FINISHED", "FILLED", "PARTIALLY_FILLED"):
                            continue
                        pnl_raw = r.get("Closing PNL")
                        if pnl_raw is None or pd.isna(pnl_raw):
                            continue
                        pnl_bruto = float(str(pnl_raw).replace("USDT", "").replace(",", "").strip() or 0)
                        if abs(pnl_bruto) < 0.0001:
                            continue
                        fee_v = float(str(r.get("Trading Fee") or 0).replace("USDT", "").replace(",", "").strip() or 0)
                        pnl_neto = round(pnl_bruto - fee_v, 2)

                        cena_v = float(str(r.get("Average Filled Price") or r.get("Order Price") or 0).replace(",", "").strip() or 0)
                        znesek_v = float(str(r.get("Filled Qty (Amount)") or 0).replace(",", "").strip() or 0)
                        vzvod_v = int(float(str(r.get("Leverage") or 1).strip() or 1))
                        cas_z = str(r.get("Time(UTC+01:00)") or r.get("Time") or "—")[:16]

                        dir_raw = str(r.get("Direction") or "").lower().strip()
                        smer_v = "SHORT" if "short" in dir_raw else "LONG"

                        klj = f"{sim_raw}_{cas_z[:13]}_{round(pnl_neto, 1)}"
                        if klj in obstojece_klj:
                            continue

                        margin_v = round(znesek_v / max(1, vzvod_v), 2)
                        tvg_v = round(margin_v * 0.25, 2) if margin_v > 0 else 10.0

                        journal.append({
                            "id": int(datetime.now().timestamp() * 1000) + dod_skupaj,
                            "status": "ZAPRT", "tip_trga": "FUT",
                            "cas_vstopa": cas_z, "cas_izstopa": cas_z,
                            "kovanec": sim_raw, "smer": smer_v,
                            "vstop": cena_v, "izstop": cena_v, "sl": cena_v, "tp": cena_v,
                            "pozicija_usd": round(znesek_v, 2), "margin_usd": margin_v,
                            "vzvod": vzvod_v, "tveganje_usd": tvg_v,
                            "pnl_usd": pnl_neto, "rr_dosezen": round(pnl_neto / max(0.1, tvg_v), 2),
                            "opomba": "MEXC Excel zgodovina"
                        })
                        obstojece_klj.add(klj)
                        dod_skupaj += 1

                if dod_skupaj > 0:
                    shrani_journal(journal)
                    st.success(f"✅ Uspešno uvoženih {dod_skupaj} zaprtih poslov iz obeh MEXC datotek!")
                    st.rerun()
                else:
                    st.info("Vsi posli iz naloženih datotek so že v dnevniku.")
            except Exception as e:
                st.error(f"Napaka pri branju MEXC datoteke: {e}")

        j1, j2, j3 = st.columns([2.5, 1.5, 1.5])
        with j1:
            st.markdown("### 📒 Trading Journal (Zgodovina & Spremljanje po izstopu)")
        with j2:
            datum_od = st.selectbox("Uvozi zgodovino MEXC od:", ["2026-07-01", "2026-08-15", "2026-10-01"], label_visibility="collapsed")
        with j3:
            if st.button("📥 Uvozi zgodovino z MEXC", use_container_width=True):
                st_zg, msg_zg = uvozi_zgodovino_z_mexc(cfg.get("mexc_api_key", ""), cfg.get("mexc_api_secret", ""), journal, datum_od=datum_od)
                st.info(msg_zg)
                if st_zg > 0:
                    st.rerun()

        def izracunaj_stat(seznam_tr):
            n = len(seznam_tr)
            if n == 0:
                return 0, 0.0, 0.0, 0.0
            zmage = sum(1 for x in seznam_tr if x["pnl_usd"] > 0)
            return n, (zmage / n) * 100.0, sum(x["pnl_usd"] for x in seznam_tr), sum(x["rr_dosezen"] for x in seznam_tr) / n

        n_all, wr_all, pnl_all, rr_all = izracunaj_stat(zaprti)
        n_l, wr_l, pnl_l, rr_l = izracunaj_stat([x for x in zaprti if x["smer"] == "LONG"])
        n_s, wr_s, pnl_s, rr_s = izracunaj_stat([x for x in zaprti if x["smer"] == "SHORT"])

        s1, s2, s3 = st.columns(3)
        s1.metric(f"📈 SKUPAJ ({n_all} zaprtih)", f"Win Rate: {wr_all:.1f}%", f"PnL: {pnl_all:+.2f} | Avg R:R: {rr_all:+.2f}R")
        s2.metric(f"🟢 SAMO LONG ({n_l} zaprtih)", f"Win Rate: {wr_l:.1f}%", f"PnL: {pnl_l:+.2f} | Avg R:R: {rr_l:+.2f}R")
        s3.metric(f"🔴 SAMO SHORT ({n_s} zaprtih)", f"Win Rate: {wr_s:.1f}%", f"PnL: {pnl_s:+.2f} | Avg R:R: {rr_s:+.2f}R")
       
        cene_zdaj_map = dict(zip(df["Kovanec"], df["Cena ($)"])) if df is not None and not df.empty else {}
        vrstice_j = []
        for t in reversed(journal):
            m_u, tv_u, cmc_u = sestavi_povezave(t["kovanec"], t.get("tip_trga", "FUT"))
            c_zdaj = cene_zdaj_map.get(t["kovanec"])
            izst = t.get("izstop") or t["vstop"]
            po_izstopu_pct = round(((c_zdaj - izst) / izst) * 100.0, 2) if (c_zdaj and izst and izst > 0) else None
            vrstice_j.append({
                "Status": t["status"], "Kovanec": t["kovanec"],
                "MEXC": m_u, "TV": tv_u, "CMC": cmc_u,
                "Smer": t["smer"], "Vzvod": f"{t.get('vzvod', 1)}x",
                "Odprto": t.get("cas_vstopa", "—"), "Zaprto": t.get("cas_izstopa", "—"),
                "Vstop": t["vstop"], "Izstop": t.get("izstop"),
                "Cena zdaj": c_zdaj, "Od izstopa %": po_izstopu_pct,
                "PnL": t["pnl_usd"], "R:R": t["rr_dosezen"], "Opomba": t.get("opomba", "")
            })


        if vrstice_j:
            df_j = pd.DataFrame(vrstice_j)
            st.dataframe(
                df_j, use_container_width=True, height=520, hide_index=True,
                column_config={
                    "MEXC": st.column_config.LinkColumn("MEXC", display_text="⚡ MEXC"),
                    "TV": st.column_config.LinkColumn("TV", display_text="📈 TV"),
                    "CMC": st.column_config.LinkColumn("CMC", display_text="🌐 CMC"),
                }
            )
            st.download_button("⬇️ Izvozi Trading Journal (.csv)", data=df_j.to_csv(index=False).encode("utf-8"), file_name="trading_journal.csv", mime="text/csv")
    with tab_stat:
        if not zaprti:
            st.info("Ni zaprtih poslov za analizo.")
        else:
            st.subheader("📊 Poglobljeni rentgen uspešnosti (Vzvod, Trajanje, Različni kovanci & Ure dneva)")
            dobitki = [x["pnl_usd"] for x in zaprti if x["pnl_usd"] > 0]
            izgube = [x["pnl_usd"] for x in zaprti if x["pnl_usd"] < 0]
            avg_win = sum(dobitki) / len(dobitki) if dobitki else 0.0
            avg_loss = sum(izgube) / len(izgube) if izgube else 0.0
            max_win = max(dobitki) if dobitki else 0.0
            max_loss = min(izgube) if izgube else 0.0

            po_kov_hitro = {}
            for x in zaprti:
                po_kov_hitro[x["kovanec"]] = po_kov_hitro.get(x["kovanec"], 0.0) + float(x["pnl_usd"])
            st_kov = len(po_kov_hitro)
            st_plus_kov = sum(1 for v in po_kov_hitro.values() if v > 0)
            povp_dan = len(zaprti) / max(1, len({x.get('cas_izstopa', '')[:10] for x in zaprti}))

            w1, w2, w3, w4 = st.columns(4)
            w1.metric("💚 Povprečni DOBITEK", f"+{avg_win:.2f} USDT", f"Največji: +{max_win:.2f}")
            w2.metric("❤️ Povprečna IZGUBA", f"{avg_loss:.2f} USDT", f"Največja: {max_loss:.2f}")
            w3.metric("⚖️ Dejanski Win/Loss faktor", f"{abs(avg_win / avg_loss):.2f}x" if avg_loss != 0 else "—", "Cilj nad 1.55x pri 40% WR")
            w4.metric("🪙 Različnih kovancev", f"{st_kov} kovancev", f"{st_plus_kov} v plusu | {povp_dan:.1f} poslov/dan")

            def oblikuj_min(m_val):
                if m_val <= 0:
                    return "—"
                if m_val < 60:
                    return f"{int(round(m_val))} min"
                ure = int(m_val // 60)
                min_ost = int(round(m_val % 60))
                if ure >= 24:
                    dni = ure // 24
                    ure_ost = ure % 24
                    return f"{dni}d {ure_ost}h {min_ost}m"
                return f"{ure}h {min_ost}m"

            traj_vsi, traj_win, traj_loss = [], [], []
            skupine_traj = {"< 15 min (Skalp)": [], "15 min – 1 h": [], "1 h – 4 h": [], "4 h – 24 h": [], "> 24 h (Swing)": []}

            for x in zaprti:
                c_o = str(x.get("cas_vstopa") or "")
                c_z = str(x.get("cas_izstopa") or "")
                if len(c_o) >= 16 and len(c_z) >= 16 and c_o != c_z:
                    try:
                        dt_o = datetime.strptime(c_o[:16], "%Y-%m-%d %H:%M")
                        dt_z = datetime.strptime(c_z[:16], "%Y-%m-%d %H:%M")
                        diff_min = (dt_z - dt_o).total_seconds() / 60.0
                        if diff_min > 0:
                            traj_vsi.append(diff_min)
                            if x["pnl_usd"] > 0:
                                traj_win.append(diff_min)
                            elif x["pnl_usd"] < 0:
                                traj_loss.append(diff_min)

                            if diff_min < 15:
                                skupine_traj["< 15 min (Skalp)"].append(x)
                            elif diff_min < 60:
                                skupine_traj["15 min – 1 h"].append(x)
                            elif diff_min < 240:
                                skupine_traj["1 h – 4 h"].append(x)
                            elif diff_min < 1440:
                                skupine_traj["4 h – 24 h"].append(x)
                            else:
                                skupine_traj["> 24 h (Swing)"].append(x)
                    except Exception:
                        pass

            t1, t2, t3, t4 = st.columns(4)
            t1.metric("⏱️ Povp. trajanje VSEH poslov", oblikuj_min(sum(traj_vsi) / len(traj_vsi)) if traj_vsi else "—", f"Vzorec: {len(traj_vsi)} poslov")
            t2.metric("🟢 Povp. trajanje DOBITKOV", oblikuj_min(sum(traj_win) / len(traj_win)) if traj_win else "—", f"Vzorec: {len(traj_win)} zmag")
            t3.metric("🔴 Povp. trajanje IZGUB", oblikuj_min(sum(traj_loss) / len(traj_loss)) if traj_loss else "—", f"Vzorec: {len(traj_loss)} izgub")
            razmerje_cas = ((sum(traj_loss) / len(traj_loss)) / (sum(traj_win) / len(traj_win))) if (traj_win and traj_loss) else 0.0
            t4.metric("⏳ Razmerje časa Izguba / Dobitek", f"{razmerje_cas:.2f}x" if razmerje_cas > 0 else "—", "Idealno < 0.8x (izgube režeš hitro!)")

            tab_traj = []
            for naz_t, lst_t in skupine_traj.items():
                if lst_t:
                    zm_t = sum(1 for i in lst_t if i["pnl_usd"] > 0)
                    tab_traj.append({
                        "Trajanje posla": naz_t,
                        "Št. poslov": len(lst_t),
                        "Win Rate %": round((zm_t / len(lst_t)) * 100.0, 1),
                        "Skupni PnL (USDT)": round(sum(i["pnl_usd"] for i in lst_t), 2)
                    })
            if tab_traj:
                st.markdown("**⏱️ Uspešnost glede na TRAJANJE POSLA:**")
                st.dataframe(pd.DataFrame(tab_traj), use_container_width=True, hide_index=True)

            skupine_vz = {"1x – 2x": [], "3x – 4x": [], "5x – 7x": [], "8x +": []}
            for x in zaprti:
                v = int(x.get("vzvod") or 1)
                if v <= 2:
                    skupine_vz["1x – 2x"].append(x)
                elif v <= 4:
                    skupine_vz["3x – 4x"].append(x)
                elif v <= 7:
                    skupine_vz["5x – 7x"].append(x)
                else:
                    skupine_vz["8x +"].append(x)

            tab_vz = []
            for naz, lst in skupine_vz.items():
                if lst:
                    zm = sum(1 for i in lst if i["pnl_usd"] > 0)
                    tab_vz.append({
                        "Skupina vzvoda": naz,
                        "Št. poslov": len(lst),
                        "Win Rate %": round((zm / len(lst)) * 100.0, 1),
                        "Skupni PnL (USDT)": round(sum(i["pnl_usd"] for i in lst), 2),
                        "Povp. PnL / posel": round(sum(i["pnl_usd"] for i in lst) / len(lst), 2)
                    })

            ure_sk = {"00:00 – 06:00 (Noč)": [], "06:00 – 12:00 (Dopoldne)": [], "12:00 – 18:00 (Popoldne)": [], "18:00 – 24:00 (Večer)": []}
            for x in zaprti:
                cas_s = str(x.get("cas_izstopa") or "")
                if len(cas_s) >= 13 and cas_s[11:13].isdigit():
                    h = int(cas_s[11:13])
                    if h < 6:
                        ure_sk["00:00 – 06:00 (Noč)"].append(x)
                    elif h < 12:
                        ure_sk["06:00 – 12:00 (Dopoldne)"].append(x)
                    elif h < 18:
                        ure_sk["12:00 – 18:00 (Popoldne)"].append(x)
                    else:
                        ure_sk["18:00 – 24:00 (Večer)"].append(x)

            tab_ure = []
            for naz_u, lst_u in ure_sk.items():
                if lst_u:
                    zm_u = sum(1 for i in lst_u if i["pnl_usd"] > 0)
                    tab_ure.append({
                        "Čas dneva": naz_u,
                        "Št. poslov": len(lst_u),
                        "Win Rate %": round((zm_u / len(lst_u)) * 100.0, 1),
                        "Skupni PnL (USDT)": round(sum(i["pnl_usd"] for i in lst_u), 2)
                    })

            col_a1, col_a2 = st.columns(2)
            with col_a1:
                st.markdown("**🎚️ Uspešnost glede na VZVOD:**")
                st.dataframe(pd.DataFrame(tab_vz), use_container_width=True, hide_index=True)
            with col_a2:
                st.markdown("**🕒 Uspešnost glede na URO DNEVA:**")
                st.dataframe(pd.DataFrame(tab_ure), use_container_width=True, hide_index=True)
                po_kov = {}
                for x in zaprti:
                    k = x["kovanec"]
                    po_kov.setdefault(k, []).append(x["pnl_usd"])
                kov_stat = []
            for k, v in po_kov.items():
                u_mexc, _, _ = sestavi_povezave(k, "FUT")
                sim_tv = k if k.endswith("USDT") else f"{k}USDT"
                u_tv = "".join(["https:", "//", "www.tradingview", ".com/chart/?symbol=MEXC:", sim_tv, ".P"])
                kov_stat.append({
                    "Kovanec": k,
                    "TV": u_tv,
                    "MEXC": u_mexc,
                    "Poslov": len(v),
                    "Win Rate %": round((sum(1 for p in v if p > 0) / len(v)) * 100.0, 1),
                    "Skupni PnL (USDT)": round(sum(v), 2)
                })
            df_kov = pd.DataFrame(kov_stat).sort_values(by="Skupni PnL (USDT)", ascending=False)
            cfg_kov_links = {
                "TV": st.column_config.LinkColumn("TV", display_text="📈 Graf"),
                "MEXC": st.column_config.LinkColumn("MEXC", display_text="⚡ MEXC"),
            }
            col_k1, col_k2 = st.columns(2)
            with col_k1:
                st.markdown("**🏆 Top 8 najbolj dobičkonosnih kovancev:**")
                st.dataframe(df_kov.head(8), use_container_width=True, hide_index=True, column_config=cfg_kov_links)
            with col_k2:
                st.markdown("**💀 Top 8 kovancev z največjo izgubo:**")
                st.dataframe(df_kov.tail(8).sort_values(by="Skupni PnL (USDT)", ascending=True), use_container_width=True, hide_index=True, column_config=cfg_kov_links)


    with tab_vnos:
        seznam_k = sorted(df["Kovanec"].dropna().unique().tolist()) if df is not None and not df.empty else ["BTCUSDT"]
        priv_k = predlog.get("kovanec", "BTCUSDT")
        idx_k = seznam_k.index(priv_k) if priv_k in seznam_k else 0
        c1, c2, c3, c4, c5 = st.columns([1.8, 1.1, 1.3, 1.3, 1.3])
        with c1:
            t_kovanec = st.selectbox("Kovanec", seznam_k, index=idx_k)
        with c2:
            t_smer = st.selectbox("Smer", ["LONG", "SHORT"], index=0 if predlog.get("smer", "LONG") == "LONG" else 1)
        with c3:
            t_vstop = st.number_input("Vstopna cena", min_value=0.00000001, value=float(predlog.get("vstop", 1.0)), format="%.6f")
        with c4:
            t_sl = st.number_input("Stop Loss", min_value=0.00000001, value=float(predlog.get("sl", 0.95)), format="%.6f")
        with c5:
            t_tp = st.number_input("Take Profit", min_value=0.00000001, value=float(predlog.get("tp", 1.10)), format="%.6f")
        d1, d2, d3, d4 = st.columns([1.3, 1.1, 1.3, 2.3])
        with d1:
            t_poz = st.number_input("Velikost pozicije", min_value=1.0, value=float(predlog.get("pozicija_usd", 500.0)), step=50.0)
        with d2:
            t_vzvod = st.number_input("Leverage (x)", min_value=1, max_value=125, value=int(predlog.get("vzvod", 5)))
        with d3:
            t_tveganje = st.number_input("Tveganje 1R", min_value=0.1, value=float(predlog.get("tveganje_usd", 20.0)), step=5.0)
        with d4:
            t_opomba = st.text_input("Setup / Opomba", placeholder="npr. Squeeze Preboj 1H + Nad VWAP")
        if st.button("✅ Odpri in shrani trade", type="primary"):
            journal.append({
                "id": int(datetime.now().timestamp()), "status": "ODPRT", "tip_trga": "FUT",
                "cas_vstopa": datetime.now().strftime("%Y-%m-%d %H:%M"), "cas_izstopa": "",
                "kovanec": t_kovanec, "smer": t_smer, "vstop": t_vstop, "sl": t_sl, "tp": t_tp,
                "pozicija_usd": t_poz, "margin_usd": round(t_poz / max(1, t_vzvod), 2),
                "vzvod": t_vzvod, "tveganje_usd": t_tveganje, "izstop": None, "pnl_usd": 0.0, "rr_dosezen": 0.0, "opomba": t_opomba
            })
            shrani_journal(journal)
            st.session_state.pop("predlog_trade", None)
            st.rerun()


