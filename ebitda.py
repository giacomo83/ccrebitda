"""
Dashboard Analisi Economico-Finanziaria
A cura di Giacomo Bertè - Tutti i diritti riservati
"""

import streamlit as st
import pandas as pd
import numpy as np
from io import BytesIO
import hashlib

# =====================================================
# 🔐 LOGIN MULTI-UTENTE
# =====================================================

users = {
    "cliente_rossi": "Password123!",
    "cliente_bianchi": "AltraPassword456!"
}

users_hashed = {u: hashlib.sha256(p.encode()).hexdigest() for u, p in users.items()}

def check_login(username, password):
    if username in users_hashed:
        return hashlib.sha256(password.encode()).hexdigest() == users_hashed[username]
    return False

if "logged_in" not in st.session_state:
    st.session_state.logged_in = False
    st.session_state.username = None

if not st.session_state.logged_in:
    st.title("Accesso Area Riservata")
    u = st.text_input("Username")
    p = st.text_input("Password", type="password")

    if st.button("Accedi"):
        if check_login(u, p):
            st.session_state.logged_in = True
            st.session_state.username = u
            st.success("Login effettuato")
            st.rerun()
        else:
            st.error("Credenziali non valide")
    st.stop()

# =====================================================
# 📊 APP PRINCIPALE
# =====================================================

st.title("Dashboard Analisi Economico-Finanziaria")
st.write(f"Benvenuto **{st.session_state.username}**")

SEPARATORE = ";"
DECIMALE = ","
MIGLIAIA = "."
ENCODING = "latin1"

uploaded_file = st.file_uploader("Carica il file CSV", type=["csv"])

if uploaded_file:

    # =========================
    # LETTURA FILE
    # =========================
    df = pd.read_csv(
        uploaded_file,
        sep=SEPARATORE,
        decimal=DECIMALE,
        thousands=MIGLIAIA,
        encoding=ENCODING
    )

    df_originale = df.copy()

    # =========================
    # PULIZIA BASE
    # =========================
    df = df[[
        "Codice sottoconto",
        "Descrizione sottoconto",
        "Mese",
        "Imponibile movimento DARE",
        "Imponibile movimento AVERE"
    ]]

    df["Mese"] = df["Mese"].astype(int)
    df["Imponibile movimento DARE"] = pd.to_numeric(df["Imponibile movimento DARE"], errors="coerce").fillna(0)
    df["Imponibile movimento AVERE"] = pd.to_numeric(df["Imponibile movimento AVERE"], errors="coerce").fillna(0)

    # =====================================================
    # 📊 AREA ECONOMICA (EBITDA)
    # =====================================================

    df["Tipo"] = np.where(
        df["Codice sottoconto"].astype(str).str.startswith("7"), "COSTO",
        np.where(df["Codice sottoconto"].astype(str).str.startswith("5"), "RICAVO", "ALTRO")
    )

    df["Importo"] = np.where(
        df["Tipo"] == "COSTO",
        df["Imponibile movimento DARE"],
        df["Imponibile movimento AVERE"]
    )

    df_economico = df[df["Tipo"].isin(["COSTO", "RICAVO"])]

    mensile_totale = df_economico.groupby(["Tipo","Mese"], as_index=False)["Importo"].sum()

    ricavi = mensile_totale[mensile_totale["Tipo"]=="RICAVO"].set_index("Mese")["Importo"]
    costi = mensile_totale[mensile_totale["Tipo"]=="COSTO"].set_index("Mese")["Importo"]

    ebitda = pd.DataFrame({"Mese": range(1,13)})
    ebitda["Ricavi"] = [ricavi.get(m,0) for m in ebitda["Mese"]]
    ebitda["Costi"] = [costi.get(m,0) for m in ebitda["Mese"]]
    ebitda["EBITDA"] = ebitda["Ricavi"] - ebitda["Costi"]

    # =====================================================
    # 💰 AREA FINANZIARIA (FLUSSO CASSA)
    # =====================================================

    df_cassa = df_originale.copy()

    df_cassa["Codice sottoconto"] = df_cassa["Codice sottoconto"].astype(str).str.strip()
    df_cassa["Mese"] = df_cassa["Mese"].astype(int)

    df_cassa["DARE"] = pd.to_numeric(df_cassa["Imponibile movimento DARE"], errors="coerce").fillna(0)
    df_cassa["AVERE"] = pd.to_numeric(df_cassa["Imponibile movimento AVERE"], errors="coerce").fillna(0)

    mask_cassa = df_cassa["Codice sottoconto"].str.startswith("1034")
    df_cassa = df_cassa[mask_cassa]

    df_cassa["Flusso"] = df_cassa["AVERE"] - df_cassa["DARE"]

    flusso_cassa = df_cassa.groupby("Mese", as_index=False)["Flusso"].sum()
    flusso_cassa = flusso_cassa.set_index("Mese").reindex(range(1,13), fill_value=0).reset_index()
    flusso_cassa.columns = ["Mese","Flusso_di_cassa"]

    # =====================================================
    # 📈 CCR
    # =====================================================

    ccr_df = flusso_cassa.merge(ebitda[["Mese","EBITDA"]], on="Mese", how="left")

    ccr_df["CCR"] = np.where(
        ccr_df["EBITDA"] != 0,
        ccr_df["Flusso_di_cassa"] / ccr_df["EBITDA"],
        np.nan
    )

    # =====================================================
    # 📊 GRAFICI
    # =====================================================

    st.subheader("Andamento EBITDA")
    st.line_chart(ebitda.set_index("Mese")[["EBITDA"]])

    st.subheader("Andamento Flusso di Cassa")
    st.line_chart(flusso_cassa.set_index("Mese")[["Flusso_di_cassa"]])

    st.subheader("Cash Conversion Ratio (CCR)")
    st.line_chart(ccr_df.set_index("Mese")[["CCR"]])

    # =====================================================
    # 📥 EXPORT EXCEL
    # =====================================================

    output = BytesIO()
    with pd.ExcelWriter(output, engine="xlsxwriter") as writer:
        ebitda.to_excel(writer, sheet_name="EBITDA", index=False)
        flusso_cassa.to_excel(writer, sheet_name="Flusso di cassa", index=False)
        ccr_df.to_excel(writer, sheet_name="CCR", index=False)

    st.success("Dashboard generata con successo ✅")

    st.download_button(
        label="Scarica Dashboard Excel",
        data=output.getvalue(),
        file_name="dashboard_finanziaria.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )

    st.markdown("<hr>", unsafe_allow_html=True)
    st.caption("A cura di Giacomo Bertè - Tutti i diritti riservati")