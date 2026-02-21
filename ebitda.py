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
# 🔐 DIZIONARIO CREDENZIALI CLIENTI
# =====================================================
users = {
    "cliente_rossi": "Password123!",
    "cliente_bianchi": "AltraPassword456!"
}

users_hashed = {user: hashlib.sha256(pwd.encode()).hexdigest() for user, pwd in users.items()}

def check_login(username, password):
    if username in users_hashed:
        return hashlib.sha256(password.encode()).hexdigest() == users_hashed[username]
    return False

# =====================================================
# SESSIONE LOGIN
# =====================================================
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False
    st.session_state.username = None

if not st.session_state.logged_in:
    st.title("Accesso Area Riservata")
    user_input = st.text_input("Username")
    pwd_input = st.text_input("Password", type="password")
    
    if st.button("Accedi"):
        if check_login(user_input, pwd_input):
            st.session_state.logged_in = True
            st.session_state.username = user_input
            st.success("Login effettuato")
            st.rerun()
        else:
            st.error("Credenziali non valide")
    st.stop()

# =====================================================
# APP PRINCIPALE
# =====================================================
st.title("Dashboard Analisi Economico-Finanziaria")
st.write(f"Benvenuto **{st.session_state.username}**")

# Parametri CSV
SEPARATORE = ";"
DECIMALE = ","
MIGLIAIA = "."
ENCODING = "latin1"

uploaded_file = st.file_uploader("Carica il file CSV", type=["csv"])

if uploaded_file:
    df = pd.read_csv(
        uploaded_file,
        sep=SEPARATORE,
        decimal=DECIMALE,
        thousands=MIGLIAIA,
        encoding=ENCODING
    )

    # =========================
    # COLONNE UTILI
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

    # =========================
    # CLASSIFICAZIONE COSTI/RICAVI
    # =========================
    df["Tipo"] = np.where(
        df["Codice sottoconto"].astype(str).str.startswith("7"), "COSTO",
        np.where(df["Codice sottoconto"].astype(str).str.startswith("5"), "RICAVO", "ALTRO")
    )

    df["Importo"] = np.where(
        df["Tipo"]=="COSTO", df["Imponibile movimento DARE"], df["Imponibile movimento AVERE"]
    )

    df = df[df["Tipo"].isin(["COSTO","RICAVO"])]

    # =========================
    # ALERT ±2σ
    # =========================
    mensile = df.groupby(["Codice sottoconto","Descrizione sottoconto","Tipo","Mese"], as_index=False)["Importo"].sum()

    statistiche = mensile.groupby(["Codice sottoconto","Descrizione sottoconto","Tipo"]).agg(
        media_mensile=("Importo","mean"),
        std_mensile=("Importo","std")
    ).reset_index()

    statistiche["soglia_alta"] = statistiche["media_mensile"] + 2*statistiche["std_mensile"]
    statistiche["soglia_bassa"] = statistiche["media_mensile"] - 2*statistiche["std_mensile"]

    controllo = mensile.merge(statistiche, on=["Codice sottoconto","Descrizione sottoconto","Tipo"], how="left")

    controllo["motivo_alert"] = np.select(
        [
            (controllo["Tipo"]=="COSTO") & (controllo["std_mensile"]>0) & (controllo["Importo"]>controllo["soglia_alta"]),
            (controllo["Tipo"]=="RICAVO") & (controllo["std_mensile"]>0) & (controllo["Importo"]<controllo["soglia_bassa"])
        ],
        ["Costo sopra la normalità","Ricavo sotto la normalità"],
        default=""
    )

    # =========================
    # EBITDA
    # =========================
    esclusi_ebitda = ["506","706","7070","7071","7072","7073","7074","7075","709","508","71","51",
                      "5018","5019","5020","5025","509","5014","7014","7015","5015","7016","5017"]
    df_operativo = df[~df["Codice sottoconto"].astype(str).str.startswith(tuple(esclusi_ebitda))]

    mensile_totale = df_operativo.groupby(["Tipo","Mese"], as_index=False)["Importo"].sum()
    ricavi = mensile_totale[mensile_totale["Tipo"]=="RICAVO"].set_index("Mese")["Importo"]
    costi = mensile_totale[mensile_totale["Tipo"]=="COSTO"].set_index("Mese")["Importo"]

    ebitda = pd.DataFrame({"Mese": range(1,13)})
    ebitda["Ricavi"] = [ricavi.get(m,0) for m in ebitda["Mese"]]
    ebitda["Costi"] = [costi.get(m,0) for m in ebitda["Mese"]]
    ebitda["EBITDA"] = ebitda["Ricavi"] - ebitda["Costi"]

    # =========================
    # FLUSSO DI CASSA
    # =========================
    df_cassa = df.copy()
    mask_cassa = (
        df_cassa["Codice sottoconto"].astype(str).str.startswith("1034") |
        df_cassa["Codice sottoconto"].astype(str).str.startswith("103500")
    )
    df_cassa = df_cassa[mask_cassa]

    flusso_cassa = df_cassa.groupby("Mese", as_index=False)["Importo"].sum()
    flusso_cassa.columns = ["Mese","Flusso_di_cassa"]
    flusso_cassa = flusso_cassa.set_index("Mese").reindex(range(1,13), fill_value=0).reset_index()

    # =========================
    # CCR
    # =========================
    ccr_df = flusso_cassa.merge(ebitda[["Mese","EBITDA"]], on="Mese", how="left")

    def nota(row):
        if row["Flusso_di_cassa"] < 0 and row["EBITDA"] < 0:
            return "Rischio insolvenza"
        elif row["Flusso_di_cassa"] > 0 and row["EBITDA"] < 0:
            return "Liquidità sostenuta da fattori non core"
        elif row["Flusso_di_cassa"] < 0 and row["EBITDA"] > 0:
            return "Reddito positivo operativo non trasformato in liquidità"
        else:
            return ""

    def calcola_ccr(row):
        if row["EBITDA"] != 0:
            return row["Flusso_di_cassa"]/row["EBITDA"]
        return np.nan

    ccr_df["CCR"] = ccr_df.apply(calcola_ccr, axis=1)
    ccr_df["NOTE"] = ccr_df.apply(nota, axis=1)

    # =========================
    # GENERAZIONE EXCEL IN MEMORIA
    # =========================
    output = BytesIO()
    with pd.ExcelWriter(output, engine="xlsxwriter") as writer:
        controllo.to_excel(writer, sheet_name="Alert", index=False)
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