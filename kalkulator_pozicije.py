import ccxt
import numpy as np
import pandas as pd
import streamlit as st


def izracunaj_atr_podatke(simbol, timeframe="1h", perioda=14):
    sim_clean = simbol.strip().upper()
    if not sim_clean.endswith("USDT"):
        sim_clean += "USDT"
    osnova = sim_clean[:-4]
    mexc_pair = f"{osnova}/USDT:USDT"
    spot_pair = f"{osnova}/USDT"

    data = None
    vir = ""
    for ime_borze, kljuc_par in (("MEXC Futures", mexc_pair), ("Binance Futures", mexc_pair), ("MEXC Spot", spot_pair)):
        try:
            if "MEXC" in ime_borze:
                ex = ccxt.mexc({"options": {"defaultType": "swap" if "Futures" in ime_borze else "spot"}})
            else:
                ex = ccxt.binanceusdm()
            data = ex.fetch_ohlcv(kljuc_par, timeframe=timeframe, limit=perioda + 25)
            if data and len(data) >= perioda + 2:
                vir = ime_borze
                break
        except Exception:
            continue

    if not data or len(data) < perioda + 2:
        return None

    tr_seznam = []
    zadnja_cena = float(data[-1][4])
    for i in range(1, len(data)):
        h = float(data[i][2])
        l = float(data[i][3])
        prev_c = float(data[i - 1][4])
        tr = max(h - l, abs(h - prev_c), abs(l - prev_c))
        tr_seznam.append(tr)

    atr_serija = pd.Series(tr_seznam).ewm(alpha=1.0 / perioda, min_periods=perioda, adjust=False).mean()
    atr_val = float(atr_serija.iloc[-1])
    atr_pct = (atr_val / zadnja_cena) * 100.0 if zadnja_cena > 0 else 0.0
    return {"cena": zadnja_cena, "atr": atr_val, "atr_pct": atr_pct, "vir": vir}

def prikazi_kalkulator(df):
    st.subheader("🧮 Konzervativni Kalkulator Pozicije & ATR Stop Loss")

    seznam_kovancev = sorted(df["Kovanec"].dropna().unique().tolist()) if df is not None and not df.empty else ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
    privzeti_idx = seznam_kovancev.index("BTCUSDT") if "BTCUSDT" in seznam_kovancev else 0

    c1, c2, c3, c4 = st.columns([2.2, 1.3, 1.3, 1.5])
    with c1:
        izbrani_sim = st.selectbox("Izberi instrument", seznam_kovancev, index=privzeti_idx)
    with c2:
        smer = st.selectbox("Smer pozicije", ["LONG 🟢", "SHORT 🔴"])
    with c3:
        tf_atr = st.selectbox("Časovni pas za ATR", ["15m", "1h", "4h", "1d"], index=1)
    with c4:
        atr_mult = st.number_input("ATR množitelj za SL", min_value=0.5, max_value=5.0, value=1.5, step=0.1)

    atr_info = izracunaj_atr_podatke(izbrani_sim, timeframe=tf_atr, perioda=14)

    r1, r2, r3, r4 = st.columns(4)
    with r1:
        kapital = st.number_input("Stanje računa ($)", min_value=10.0, max_value=10_000_000.0, value=2000.0, step=100.0)
    with r2:
        tveganje_pct = st.number_input("Maks. tveganje na trade (%)", min_value=0.1, max_value=10.0, value=1.0, step=0.25)
    with r3:
        privzeta_cena = atr_info["cena"] if atr_info else 1.0
        vstopna_cena = st.number_input("Vstopna cena ($)", min_value=0.00000001, value=float(privzeta_cena), format="%.6f")
    with r4:
        if atr_info:
            predlog_sl = vstopna_cena - (atr_info["atr"] * atr_mult) if "LONG" in smer else vstopna_cena + (atr_info["atr"] * atr_mult)
            predlog_sl = max(0.00000001, predlog_sl)
            st.metric(f"ATR (14) na {tf_atr} [{atr_info['vir']}]", f"${atr_info['atr']:.6f}", f"{atr_info['atr_pct']:.2f}% cene")
        else:
            predlog_sl = vstopna_cena * 0.97 if "LONG" in smer else vstopna_cena * 1.03
            st.warning("ATR ni na voljo, uporabljen 3% odmik.")

    sl_cena = st.number_input("Stop Loss cena ($) — predlagano po ATR (lahko prilagodiš)", min_value=0.00000001, value=float(predlog_sl), format="%.6f")

    razlika_sl = abs(vstopna_cena - sl_cena)
    sl_odmik_pct = (razlika_sl / vstopna_cena) * 100.0 if vstopna_cena > 0 else 0.0

    if razlika_sl <= 0 or sl_odmik_pct <= 0:
        st.error("Stop Loss cena mora biti različna od vstopne cene.")
        return

    if ("LONG" in smer and sl_cena >= vstopna_cena) or ("SHORT" in smer and sl_cena <= vstopna_cena):
        st.error("Pri LONG mora biti Stop Loss pod vstopno ceno, pri SHORT pa nad vstopno ceno!")
        return

    max_izguba_usd = kapital * (tveganje_pct / 100.0)
    kolicina_kovancev = max_izguba_usd / razlika_sl
    vrednost_pozicije_usd = kolicina_kovancev * vstopna_cena

    # Konzervativen predlog vzvoda: SL naj porabi največ ~40% lastnega vložka (margin), da likvidacija ostane varno daleč
    varni_vzvod = max(1, min(20, int(40.0 / sl_odmik_pct))) if sl_odmik_pct > 0 else 1
    potreben_margin_usd = vrednost_pozicije_usd / varni_vzvod
    delez_racuna_margin_pct = (potreben_margin_usd / kapital) * 100.0

    tp_2r = vstopna_cena + (2.0 * razlika_sl) if "LONG" in smer else vstopna_cena - (2.0 * razlika_sl)
    tp_3r = vstopna_cena + (3.0 * razlika_sl) if "LONG" in smer else vstopna_cena - (3.0 * razlika_sl)

    st.divider()
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("💰 Skupna velikost pozicije", f"${vrednost_pozicije_usd:,.2f}", f"{kolicina_kovancev:,.4f} enot")
    m2.metric("🛡️ Lastni vložek (Margin)", f"${potreben_margin_usd:,.2f}", f"{delez_racuna_margin_pct:.1f}% računa")
    m3.metric("⚡ Priporočen varen Leverage", f"{varni_vzvod}x", f"SL odmik: {sl_odmik_pct:.2f}%")
    m4.metric("🛑 Maks. tveganje (1R)", f"-${max_izguba_usd:,.2f}", f"-{tveganje_pct:.2f}% računa")

    st.markdown(f"""
    **🎯 Ciljne ravni za izstop (Take Profit):**
    * **1 : 2 R:R (konzervativni cilj):** `${tp_2r:.6f}` *(dobiček: **+${max_izguba_usd * 2:,.2f}**)*
    * **1 : 3 R:R (razširjeni cilj):** `${tp_3r:.6f}` *(dobiček: **+${max_izguba_usd * 3:,.2f}**)*
    """)

    if st.button("📥 Prenesi ta izračun v 'Moji Tradei & Journal'", type="primary"):
        st.session_state["predlog_trade"] = {
            "kovanec": izbrani_sim,
            "smer": "LONG" if "LONG" in smer else "SHORT",
            "vstop": round(vstopna_cena, 6),
            "sl": round(sl_cena, 6),
            "tp": round(tp_2r, 6),
            "pozicija_usd": round(vrednost_pozicije_usd, 2),
            "margin_usd": round(potreben_margin_usd, 2),
            "vzvod": varni_vzvod,
            "tveganje_usd": round(max_izguba_usd, 2),
        }
        st.session_state["aktivni_modul"] = "TRADEI"
        st.rerun()
