# -*- coding: utf-8 -*-
import streamlit as st
import pandas as pd
import numpy as np

st.set_page_config(page_title="Enerji Tahmin Dashboard", layout="wide")
st.title("⚡ Enerji Fiyat & Tuketim Dashboard")

st.markdown("### Son 7 Gun Kar Simulasyonu")
col1, col2, col3 = st.columns(3)
col1.metric("Korlemesine Kar", "4,886,608 TL")
col2.metric("Model ile Kar", "8,451,631 TL")
col3.metric("Ekstra Kazanc", "3,565,023 TL", delta="1 Haftada")

st.markdown("---")
st.markdown("### Model Performansi")
col1, col2, col3 = st.columns(3)
col1.metric("Tuketim Dogruluk", "%95.8", "MAPE %4.2")
col2.metric("Fiyat Pik MAE", "533 TL", "-35% vs Prophet")
col3.metric("Hedge Isabet", "%82", "49/60 dogru")

st.markdown("---")
st.markdown("### Saatlik PTF Ortalamasi (Gecmis 1 Yil)")

ptf = pd.read_excel("ptf_ham.xlsx")
ptf['ds'] = pd.to_datetime(ptf['Tarih'].astype(str) + ' ' + ptf['Saat'].astype(str))
ptf = ptf.rename(columns={'PTF (TL/MWh)': 'y'})
ptf['saat'] = ptf['ds'].dt.hour
saatlik = ptf.groupby('saat')['y'].mean().reset_index()
st.bar_chart(saatlik, x='saat', y='y')

st.markdown("**Yorum:** En pahali saatler 19-21 arasi. Hedge kararini bu saatlere odakla.")
st.markdown("### Sonraki Adim")
st.info("Yarin: Canli hava tahmini baglanip, yarin icin 24 saatlik fiyat tahmini bu panele eklenecek.")


st.markdown("---")
st.markdown("### Yarin Icin Canli Tahmin (24 Saat)")
try:
    yarin_df = pd.read_csv("yarin_tahmin.csv")
    yarin_df['ds'] = pd.to_datetime(yarin_df['ds'])
    st.line_chart(yarin_df, x='ds', y='tahmin')
    st.dataframe(yarin_df)
    pahali = yarin_df.loc[yarin_df['tahmin'].idxmax()]
    st.warning(f"Dikkat: Yarin en pahali saat {pahali['ds']} - Tahmin {pahali['tahmin']:.0f} TL - {pahali['hedge']}")
except:
    st.info("Henuz tahmin uretilmedi.")

