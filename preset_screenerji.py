import streamlit as st
import pandas as pd
import numpy as np


def prikazi_preset_screenerje(df):
    if df is None or df.empty:
        st.warning("Najprej osveži podatke trga v zgornjem meniju.")
        return

    df_delovni = df.copy()
    for col in ("1D EMA200 %", "1W EMA30 %", "1D HMA9 %", "1D HMA21 %", "Squeeze 1H %", "Od EMA21 %", "Od VWMA21 1H %", "VWAP 1H %", "VWAP 15m %", "Cena 15m %", "Cena 1h %", "Cena 4h %", "Cena 24h %", "RVOL 1H", "RVOL 4H", "RVOL 1D", "OI 4h %", "OI 24h %", "Skupni Fut Vol (M $)", "Skupni OI (M $)", "Bin Funding %", "MEXC Funding %", "Stoch K (15m)", "Stoch D (15m)", "Stoch K (1H)", "Stoch D (1H)", "Stoch K (1D)", "Stoch D (1D)", "RSI (15m)", "RSI (1H)", "RSI MA (1H)"):
        if col in df_delovni.columns:
            df_delovni[col] = pd.to_numeric(df_delovni[col], errors="coerce")

    def _ef_funding(row):
        mf = row.get("MEXC Funding %")
        bf = row.get("Bin Funding %")
        if pd.notna(mf):
            return float(mf)
        if pd.notna(bf):
            return float(bf)
        return np.nan

    df_delovni["Funding %"] = df_delovni.apply(_ef_funding, axis=1)

    def _mtf_velikost(row):
        o1h = "P > E21 > E50" in str(row.get("Order 1H", ""))
        o4h = "P > E21 > E50" in str(row.get("Order 4H", ""))
        o1d = "P > E21 > E50" in str(row.get("Order 1D", ""))
        st_ok = int(o1h) + int(o4h) + int(o1d)
        if st_ok == 3:
            return "1.0x Polna (3/3)"
        elif st_ok == 2:
            return "0.5x Polovička (2/3)"
        return "0.25x Opazovalna"

    df_delovni["Velikost (MTF)"] = df_delovni.apply(_mtf_velikost, axis=1)

    btc_vrst = df_delovni[df_delovni["Kovanec"] == "BTCUSDT"]
    btc_24h = float(btc_vrst["Cena 24h %"].iloc[0]) if (not btc_vrst.empty and pd.notna(btc_vrst["Cena 24h %"].iloc[0])) else 0.0
    df_delovni["RS vs BTC 24h %"] = (df_delovni["Cena 24h %"] - btc_24h).round(2)

    top_uni = df_delovni.sort_values("Skupni Fut Vol (M $)", ascending=False).head(150)
    velj_1d = top_uni[top_uni["1D EMA200 %"].notna()]
    velj_1w = top_uni[top_uni["1W EMA30 %"].notna()]
    nad_1d_pct = round((velj_1d["1D EMA200 %"] > 0).mean() * 100.0, 1) if not velj_1d.empty else 0.0
    nad_1w_pct = round((velj_1w["1W EMA30 %"] > 0).mean() * 100.0, 1) if not velj_1w.empty else 0.0

    if nad_1d_pct >= 35.0:
        rezim_txt = "🟢 RISK-ON (Bikovski trg)"
        rezim_nasvet = "Vsi sklopi imajo ugodno okolje. Prednost imajo Mreža 1 (Pullback) in Mreža 3 (Preboji)."
    elif nad_1d_pct >= 18.0:
        rezim_txt = "🟡 NEVTRALNO / SELEKTIVNO"
        rezim_nasvet = "Trg je razdeljen. Najvišjo kakovost imata Mreža 1 (Pullback) in Mreža 2 (Squeeze + negativen/nizek Funding)."
    else:
        rezim_txt = "🔴 RISK-OFF (Obrambni režim)"
        rezim_nasvet = "Širina trga pod 18 % — večina prebojev propade. Najvarnejši izbor je Mreža 1 (Pullback pri voditeljih)."

    k1, k2, k3, k4 = st.columns([1.4, 1.1, 1.1, 1.1])
    k1.metric("🧭 Kompas režima (Top 150)", rezim_txt, f"BTC 24h: {btc_24h:+.2f}%")
    k2.metric("🏛️ Nad 1D EMA200", f"{nad_1d_pct:.1f}%", f"{int((velj_1d['1D EMA200 %'] > 0).sum())} / {len(velj_1d)} kovancev")
    k3.metric("🌍 Nad 1W EMA30", f"{nad_1w_pct:.1f}%", f"{int((velj_1w['1W EMA30 %'] > 0).sum())} / {len(velj_1w)} kovancev")
    k4.metric("👑 Premaguje BTC (24h)", f"{int((top_uni['RS vs BTC 24h %'] > 0).sum())} / {len(top_uni)}", "Relativna moč > BTC")
    st.caption(f"💡 **Smernica kompasa:** {rezim_nasvet} *(Vsi screenerji so vedno odklenjeni za tvoj pregled.)*")

    st.markdown("---")
    c_sklop, c_mreza, c_mexc = st.columns([1.6, 2.4, 1.0])
    with c_sklop:
        sklop = st.radio(
            "Izberi sklop:",
            ["1️⃣ Sklop A: Makro & Voditelji", "2️⃣ Sklop B: Večdnevni Swing (Mreže)", "3️⃣ Sklop C: 1H Intraday", "4️⃣ Sklop D: Long into Short & Likvidnost"],
            horizontal=False
        )
    with c_mreza:
        if sklop.startswith("1️⃣"):
            izbor = st.selectbox("Preset Screener:", [
                "1. 🏛️ 1D Bikovski režim (P > 1D EMA200)",
                "2. 👑 Makro voditelji (P > 1W EMA30 & Močnejši od BTC)"
            ])
        elif sklop.startswith("2️⃣"):
            izbor = st.selectbox("Preset Screener:", [
                "3. 🧲 Mreža 1 (Glavna): Zdrav odboj k EMA 21 (Pullback)",
                "4. 🕸️ Mreža 2: Tiha akumulacija & Stiskanje (Squeeze + OI)",
                "5. 🌱 Mreža 3: Svež 1D preboj strukture (Breakout)",
                "8. 💎 Mreža 4: Dno & Blato — Zgodnji obrat iz kapitulacije",
                "9. 🔄 Mreža 5: Strukturni preobrat (P < 1D E50/E200, P > 1D HMA21, 4H H21 > VWMA21 & E50)"
            ])
        elif sklop.startswith("3️⃣"):
            izbor = st.selectbox("Preset Screener:", [
                "6. ⚡ Intraday 1: Zagon nad VWAP (Trend Runner)",
                "7. 🔥 Intraday 2: Zgodnji OI + RVOL impulz (+0.5% do +3.5%)"
            ])
        else:
            izbor = st.selectbox("Preset Screener:", [
                "10. 🚀 Faza 1–2 LONG: Squeeze & OI Build-up Preboj",
                "11. 🔥 Faza 3 OPOZORILO: Vrhunec evforije (Exit Liquidity)",
                "12. 🔻 Faza 4 SHORT: Mean Reversion (Long Flush obrat)"
            ])

    with c_mexc:
        st.write("")
        samo_mexc_fut = st.checkbox("Samo MEXC Futures", value=True, key="preset_samo_mexc")

    if samo_mexc_fut and "Na MEXC Fut" in df_delovni.columns:
        df_delovni = df_delovni[df_delovni["Na MEXC Fut"] == True]

    likv = df_delovni["Skupni Fut Vol (M $)"].fillna(0) >= 3.0

    if izbor.startswith("1."):
        rez = df_delovni[likv & (df_delovni["1D EMA200 %"] > 0)].sort_values("1D EMA200 %", ascending=False)
        opis_vstop = "Cena nad 1D EMA200 + likvidnost ≥ 3 M$."
        zakaj_deluje = "1D EMA200 loči dolgoročni bikovski trend od medvedjega. Kovanci nad njo imajo podporo institucij in algoritmov; če ta delež na trgu raste, imajo dolgi posli bistveno višjo verjetnost uspeha."
        pravila_izhod = "Kompas za splošno moč trga in izbiro kovancev v dolgoročnem dnevnem trendu."
    elif izbor.startswith("2."):
        rez = df_delovni[(df_delovni["Skupni Fut Vol (M $)"].fillna(0) >= 5.0) & (df_delovni["1W EMA30 %"] > 0) & (df_delovni["RS vs BTC 24h %"] > 0)].sort_values("RS vs BTC 24h %", ascending=False)
        opis_vstop = "Cena nad 1W EMA30 + premaguje BTC v zadnjih 24h + Fut Vol ≥ 5 M$."
        zakaj_deluje = "Kovanci, ki držijo tedensko strukturo nad 1W EMA30 in hkrati rastejo hitreje od Bitcoina, privabljajo svež kapital. Pri popravkih BTC pogosto prvi odbijejo navzgor. Pazi: ne kupuj po +25 % sveči, ampak jih shrani za Mrežo 1."
        pravila_izhod = "Najmočnejši makro voditelji — idealen seznam kandidatov za čakanje na zdrav odboj (Mreža 1)."
    elif izbor.startswith("3."):
        rez = df_delovni[
            likv &
            (df_delovni["1D EMA200 %"] > 0) &
            (df_delovni["Order 1D"].astype(str).str.contains("P > E21 > E50")) &
            (df_delovni["Od EMA21 %"].between(-2.0, 2.0)) &
            (df_delovni["RVOL 1H"] <= 1.05) &
            (df_delovni["Stoch K (1H)"] > df_delovni["Stoch D (1H)"])
        ].sort_values("Top Priložnost", ascending=False)
        opis_vstop = "P > 1D EMA200 + 1D bikovski Order + cena ob 1H EMA21 (-2 % do +2 %) + umirjen volumen (RVOL 1H ≤ 1.05) + obrat Stoch K > D (1H)."
        zakaj_deluje = "Najzanesljivejša strategija z najboljšim R/R: kupuješ obstoječi dnevni trend točno ob vrnitvi k drseči sredini EMA21, kjer se volumen med padcem posuši (ni panične prodaje), 1H Stoch pa že nakazuje obrat navzgor."
        pravila_izhod = "🛑 SL: pod swing low odboja - 0.5 ATR | ⏱️ Časovni stop: 5 sveč (4H) brez odboja | ✅ +1R: premik SL na vstop."
    elif izbor.startswith("4."):
        rez = df_delovni[
            likv &
            (df_delovni["Squeeze 1H %"] <= 2.8) &
            (df_delovni["Cena 24h %"].between(-2.5, 3.5)) &
            (df_delovni["1D HMA21 %"] > 0) &
            (df_delovni["OI 24h %"] >= 2.0) &
            (df_delovni["Funding %"].fillna(0) <= 0.025)
        ].sort_values("OI 24h %", ascending=False)
        opis_vstop = "Squeeze 1H ≤ 2.8 % + cena miruje (-2.5 % do +3.5 %) + P > 1D HMA21 + OI 24h ≥ +2 % + Funding ≤ +0.025 %."
        zakaj_deluje = "Ozko stiskanje cene ob rastočem Open Interestu pomeni kopičenje vzvoda pred eksplozijo. Filter Funding ≤ +0.025 % izloči prenatrpane longe, zato ima preboj navzgor pogosto gorivo kratkih pozicij (Short Squeeze). Pazi: obvezno spoštuj 3-dnevni časovni stop!"
        pravila_izhod = "🛑 SL: pod dnom baze - 0.5 ATR | ⏱️ Časovni stop: 3 dni brez preboja | ✅ +1R: premik SL na vstop."
    elif izbor.startswith("5."):
        rez = df_delovni[
            likv &
            (df_delovni["Preboj 1H"] == "DA") &
            (df_delovni["1D HMA21 %"].between(0.0, 7.0)) &
            (df_delovni["RVOL 1D"] >= 1.6) &
            (df_delovni["Stoch K (1D)"] > df_delovni["Stoch D (1D)"])
        ].sort_values("RVOL 1D", ascending=False)
        opis_vstop = "Preboj 1H == DA + svež preboj 1D HMA21 (0 % do +7 %) + močan dnevni volumen (RVOL 1D ≥ 1.6) + Stoch K > D (1D)."
        zakaj_deluje = "Preboj iz konsolidacije, podprt z najmanj 1.6x dnevnim volumnom in dnevnim Stoch zagonom, pogosto sproži večdnevni val. Preveri na 1D grafu, da nad ceno ni takojšnjega močnega tedenskega upora."
        pravila_izhod = "🛑 SL: pod prebojno svečo - 0.5 ATR | ⏱️ Časovni stop: 2 dneva brez nadaljevanja | ✅ +1R: SL na vstop + 50 % delni TP."
    elif izbor.startswith("8."):
     rez = df_delovni[
         likv &
         (df_delovni["1D EMA200 %"] < -15.0) &
         (df_delovni["1D HMA9 %"] > 0.0) &
         (df_delovni["RVOL 1D"] >= 1.5) &
         (df_delovni["Stoch K (1D)"] > df_delovni["Stoch D (1D)"]) &
         (df_delovni["Funding %"].fillna(0) <= 0.01)
     ].sort_values("RVOL 1D", ascending=False)
     opis_vstop = "Globoko pod 1D EMA200 (< -15 %) + prvi preboj 1D HMA9 (> 0 %) + RVOL 1D ≥ 1.5 + Stoch K > D (1D) + Funding ≤ +0.01 %."
     zakaj_deluje = "Lovljenje najdonosnejših obratov iz kapitulacije, še preden kovanec doseže 1D EMA50/200. Preboj 1D HMA9 ob 1.5x dnevnem volumnu in negativnem/nizkem fundingu pogosto sproži oster Short Squeeze iz večtedenskega dna."
     pravila_izhod = "🛑 SL: pod absolutnim dnom zadnjih 7 dni - 0.5 ATR | ⏱️ Časovni stop: 3 dni brez preboja 1D HMA21 | ✅ +1R: premik SL na vstop."
    elif izbor.startswith("9."):
        for ob_c, def_v in (("1D EMA50 %", np.nan), ("4H H21>VW21&E50", False)):
            if ob_c not in df_delovni.columns:
                df_delovni[ob_c] = def_v
        df_delovni["1D EMA50 %"] = pd.to_numeric(df_delovni["1D EMA50 %"], errors="coerce")
        rez = df_delovni[
            likv &
            (df_delovni["1D EMA200 %"] < 0.0) &
            (df_delovni["1D EMA50 %"] < 0.0) &
            (df_delovni["1D HMA21 %"] > 0.0) &
            (df_delovni["4H H21>VW21&E50"] == True)
        ].sort_values("RVOL 1D", ascending=False)
        opis_vstop = "P < 1D EMA200 & 1D EMA50 (še v makro bazi) + P > 1D HMA21 + na 4H je HMA21 > VWMA21 in HMA21 > EMA50."
        zakaj_deluje = "Ujame srednjo fazo obračanja trenda iz dna: dnevni graf je še pod EMA50/200 (množica še spi), vendar je cena že nad 1D HMA21, na 4H grafu pa je hiter trend (HMA21) že premagal tako volumensko uteženo povprečje (VWMA21) kot EMA50."
        pravila_izhod = "🛑 SL: pod 4H swing low / EMA50 - 0.5 ATR | ⏱️ Časovni stop: 3 dni brez napada na 1D EMA50 | ✅ +1R: premik SL na vstop."
    elif izbor.startswith("6."):
        rez = df_delovni[
            likv &
            (df_delovni["VWAP 1H %"].between(0.1, 3.5)) &
            (df_delovni["VWAP 15m %"] > 0) &
            (df_delovni["RVOL 1H"] >= 1.4) &
            (df_delovni["Stoch K (1H)"] > df_delovni["Stoch D (1H)"]) &
            (df_delovni["RSI Status"] == "NAD MA")
        ].sort_values("RVOL 1H", ascending=False)
        opis_vstop = "VWAP 1H (+0.1 % do +3.5 %) + VWAP 15m > 0 % + RVOL 1H ≥ 1.4 + Stoch K > D (1H) + RSI nad MA (1H)."
        zakaj_deluje = "Cena je nad 15m in 1H VWAP (povprečno ceno dnevnih kupcev), kar pomeni, da imajo kupci nadzor nad sejo, hkrati pa cena še ni pobegnila več kot 3.5 % nad VWAP. Najbolje deluje v aktivnih evropskih in ameriških trgovalnih urah."
        pravila_izhod = "🛑 SL: pod 1H swing low - 0.5 ATR | ⏱️ Časovni stop: 4 ure brez premika | ✅ +1R: premik SL na vstop."
    elif izbor.startswith("10."):
        rez = df_delovni[
            likv &
            (df_delovni["Squeeze 1H %"] <= 2.8) &
            (df_delovni["OI 4h %"] >= 2.0) &
            (df_delovni["RVOL 1H"] >= 1.5) &
            (df_delovni["Stoch K (1H)"] > df_delovni["Stoch D (1H)"]) &
            (df_delovni["Od VWMA21 1H %"].between(0.0, 5.0)) &
            (df_delovni["Funding %"].fillna(0) <= 0.03)
        ].sort_values("OI 4h %", ascending=False)
        opis_vstop = "Squeeze 1H ≤ 2.8 % + OI 4h ≥ +2.0 % + RVOL 1H ≥ 1.5 + Stoch K > D (1H) + cena tik nad VWMA21 1H (0 % do +5 %) + Funding ≤ +0.03 %."
        zakaj_deluje = "Faza 1–2 (Nabiranje goriva -> Preboj): V ozki konsolidaciji se polni bazen likvidnosti (OI narašča), nevtralen/nizek funding pa preprečuje prenatrpanost. Ko RVOL ≥ 1.5 in Stoch K > D potisneta ceno nad vrh razpona, se sprožijo stop-lossi kratkih pozicij (Short Squeeze)."
        pravila_izhod = "🛑 SL: pod dnom 1H stisnjenosti - 0.5 ATR | 🎯 TP1: ko cena doseže +8 % nad VWMA21 1H (Faza 3) | ✅ +1R: premik SL na vstop."
    elif izbor.startswith("11."):
        rez = df_delovni[
            likv &
            (df_delovni["Od VWMA21 1H %"] >= 8.0) &
            (df_delovni["Od EMA21 %"] >= 6.0) &
            (df_delovni["RSI (1H)"] >= 75.0) &
            (df_delovni["RVOL 1H"] >= 2.5)
        ].sort_values("Od VWMA21 1H %", ascending=False)
        opis_vstop = "Ekstremna raztegnjenost nad VWMA21 1H (≥ +8 %) in EMA21 (≥ +6 %) + RSI (1H) ≥ 75 + RVOL 1H ≥ 2.5."
        zakaj_deluje = "Faza 3 (Vrhunec evforije / Exit Liquidity): Mali trgovci panično kupujejo zelene sveče daleč stran od povprečne cene dneva (VWMA21), Smart Money pa v njihovo likvidnost zapira svoje longe. Tukaj NE odpiraj novih longov, ampak zakleni dobiček in čakaj na potrditev obrata za Fazo 4."
        pravila_izhod = "💰 Zapri preostale Longe (75–100 %) | 👀 Prestavi kovanec na opazovalno listo za Fazo 4 Short (čakaj na Stoch K < D na 15m/1H)."
    elif izbor.startswith("12."):
        rez = df_delovni[
            likv &
            (df_delovni["Od VWMA21 1H %"] >= 5.0) &
            (df_delovni["Stoch K (15m)"] < df_delovni["Stoch D (15m)"]) &
            (df_delovni["Stoch K (1H)"] < df_delovni["Stoch D (1H)"]) &
            (df_delovni["Stoch K (1H)"] >= 65.0) &
            (df_delovni["Funding %"].fillna(0) >= 0.01)
        ].sort_values("Od VWMA21 1H %", ascending=False)
        opis_vstop = "Cena še visoko nad VWMA21 1H (≥ +5 %) + pozitiven Funding (≥ +0.01 %) + obrat Stoch K < D na 15m IN 1H iz zgornjega območja (Stoch K 1H ≥ 65)."
        zakaj_deluje = "Faza 4 (Short Mean Reversion / Long Flush): Ko zmanjka novih kupcev in je funding pozitiven (preveč poznih longov plačuje obresti), dvojni križ Stoch K < D na 15m in 1H nakaže začetek vračanja proti volumenski sredini (VWMA21 1H / EMA21 1H) in prisilno zapiranje poznih longov."
        pravila_izhod = "🛑 SL: tik nad vrhom zadnjega 15m/1H stenja + 0.5 ATR | 🎯 TP1: vrnitev na EMA21 (1H) | 🎯 TP2: vrnitev na VWMA21 (1H)."

    else:
        rez = df_delovni[
            likv &
            (df_delovni["Cena 1h %"].between(0.5, 3.5)) &
            (df_delovni["RVOL 1H"] >= 1.7) &
            (df_delovni["OI 4h %"] >= 1.5) &
            (df_delovni["Funding %"].fillna(0) <= 0.03) &
            (df_delovni["Cena 24h %"] < 18.0)
        ].sort_values("RVOL 1H", ascending=False)
        opis_vstop = "Zgodnji premik 1h (+0.5 % do +3.5 %) + RVOL 1H ≥ 1.7 + OI 4h ≥ +1.5 % + Funding ≤ +0.03 % + Cena 24h < +18 %."
        zakaj_deluje = "Namesto lovljenja že izčrpanih +10 % sveč ujameš sam začetek 1-urnega impulza (+0.5 % do +3.5 %), kjer svež denar (OI 4h ↑) in visok volumen (RVOL ≥ 1.7) šele začenjata premik. Izogibaj se nočnim mrtvim uram z nizko likvidnostjo."
        pravila_izhod = "🛑 SL: pod 15m strukturo - 0.5 ATR | ⏱️ Časovni stop: 3 ure brez nadaljevanja | ✅ +1R: 50 % TP1 + SL na vstop."

    st.info(
        f"**📌 Kriteriji vstopa:** {opis_vstop}\n\n"
        f"**🧠 Zakaj deluje & Na kaj paziti:** {zakaj_deluje}\n\n"
        f"**🛡️ Pravila izhoda & upravljanja:** {pravila_izhod}"
    )
    st.markdown(f"**Najdenih kandidatov:** `{len(rez)}`")
  

    zeljeni_st = [
        "Kovanec", "Graf", "MEXC Fut", "MEXC Spot", "CMC",
        "Velikost (MTF)", "Top Priložnost", "Cena ($)", "RS vs BTC 24h %",
        "1D EMA200 %", "1W EMA30 %", "1D HMA21 %", "Od EMA21 %", "VWAP 1H %", "Squeeze 1H %",
        "RVOL 1H", "RVOL 1D", "OI 4h %", "OI 24h %", "Funding %",
        "Cena 1h %", "Cena 24h %", "Skupni Fut Vol (M $)", "Order 1H", "Order 4H", "Order 1D"
    ]
    prikaz_st = [c for c in zeljeni_st if c in rez.columns]

    st.dataframe(
        rez[prikaz_st],
        use_container_width=True,
        hide_index=True,
        height=560,
        column_config={
            "Graf": st.column_config.LinkColumn("Graf", display_text="📈 TV"),
            "MEXC Fut": st.column_config.LinkColumn("MEXC Fut", display_text="⚡ Fut"),
            "MEXC Spot": st.column_config.LinkColumn("MEXC Spot", display_text="💱 Spot"),
            "CMC": st.column_config.LinkColumn("CMC", display_text="🪙 CMC"),
            "Cena ($)": st.column_config.NumberColumn("Cena ($)", format="$%.6g"),
        }
    )
