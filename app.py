# -*- coding: utf-8 -*-
import streamlit as st
import pandas as pd
import numpy as np

st.set_page_config(page_title="Enerji Tahmin Dashboard", layout="wide")
st.title("⚡ Enerji Fiyat & Tüketim Dashboard")

# --- 1. GÜNLÜK ÖNERİ KUTUSU ---
st.markdown("### 📢 Bugünkü Öneri")

try:
    yarin_df_oneri = pd.read_csv("yarin_tahmin.csv")
    # Ortalama tahmini al
    ort_tahmin = yarin_df_oneri['tahmin'].mean()
    en_pahali_tahmin = yarin_df_oneri['tahmin'].max()
    
    # Mantık: Ortalama 2600 TL üstüyse kilitle, altındaysa bekle
    # Sen bu 2600 sayısını sonra beraber değiştiririz
    if ort_tahmin > 2600:
        st.error(f"🔒 **FİYATI ŞİMDİ KİLİTLE**\n\nYarın ortalama fiyat **{ort_tahmin:.0f} TL** bekleniyor. Fiyat yüksek kalacak. Bugünden alırsan kendini garantiye alırsın. En pahalı saatte {en_pahali_tahmin:.0f} TL'ye kadar çıkabilir.")
    else:
        st.success(f"⏳ **BEKLE, ANLIK AL**\n\nYarın ortalama fiyat **{ort_tahmin:.0f} TL** bekleniyor. Fiyat uygun. Acele etme, piyasadan anlık al, daha ucuza gelebilir.")
except:
    st.info("⏳ **BEKLE, ANLIK AL**\n\nHenüz yarın için tahmin üretilmedi. Tahmin gelince öneri otomatik burada çıkacak.")

st.markdown("---")
st.markdown("### Son 7 Gün Kar Simülasyonu")
col1, col2, col3 = st.columns(3)
col1.metric("Körlemesine Kar", "4,886,608 TL")
col2.metric("Model ile Kar", "8,451,631 TL")
col3.metric("Ekstra Kazanç", "3,565,023 TL", delta="1 Haftada")

st.markdown("---")
st.markdown("### Model Performansı")
col1, col2, col3 = st.columns(3)
col1.metric("Tüketim Doğruluk", "%95.8", "MAPE %4.2")
col2.metric("Fiyat Pik MAE", "533 TL", "-35% vs Prophet")
col3.metric("Hedge İsabet", "%82", "49/60 doğru")

st.markdown("---")
st.markdown("### Saatlik PTF Ortalaması (Geçmiş 1 Yıl)")

ptf = pd.read_excel("ptf_ham.xlsx")
ptf['ds'] = pd.to_datetime(ptf['Tarih'].astype(str) + ' ' + ptf['Saat'].astype(str))
ptf = ptf.rename(columns={'PTF (TL/MWh)': 'y'})
ptf['saat'] = ptf['ds'].dt.hour
saatlik = ptf.groupby('saat')['y'].mean().reset_index()
st.bar_chart(saatlik, x='saat', y='y')

st.markdown("**Yorum:** En pahalı saatler 19-21 arası. Kilitleme kararını bu saatlere odakla.")
st.markdown("### Sonraki Adım")
st.info("Yarın: Canlı hava tahmini bağlanıp, yarın için 24 saatlik fiyat tahmini bu panele eklenecek.")

st.markdown("---")
st.markdown("### Yarın İçin Canlı Tahmin (24 Saat)")
try:
    yarin_df = pd.read_csv("yarin_tahmin.csv")
    yarin_df['ds'] = pd.to_datetime(yarin_df['ds'])
    st.line_chart(yarin_df, x='ds', y='tahmin')
    st.dataframe(yarin_df)
    pahali = yarin_df.loc[yarin_df['tahmin'].idxmax()]
    st.warning(f"Dikkat: Yarın en pahalı saat {pahali['ds']} - Tahmin {pahali['tahmin']:.0f} TL")
except:
    st.info("Henüz tahmin üretilmedi.")