# -*- coding: utf-8 -*-
import streamlit as st
import pandas as pd
import numpy as np
import datetime
import os
import requests

st.set_page_config(page_title="PTF Tahmin - Kayseri", layout="wide")
st.title("⚡ PTF Tahmin - GÖP")
st.caption("Kayseri | EPİAŞ PTF + Hava Durumu + 3 Model")

# ================= VERI YUKLE =================
@st.cache_data(ttl=1800)
def veri_yukle():
    ptf = pd.read_excel("ptf_ham.xlsx")
    # Kolon isimlerini esnek oku
    ptf.columns = [str(c).strip() for c in ptf.columns]
    # Tarih + Saat birlestir
    if 'Tarih' in ptf.columns and 'Saat' in ptf.columns:
        ptf['ds'] = pd.to_datetime(ptf['Tarih'].astype(str) + ' ' + ptf['Saat'].astype(str), errors='coerce')
    elif 'ds' in ptf.columns:
        ptf['ds'] = pd.to_datetime(ptf['ds'], errors='coerce')
    else:
        ptf['ds'] = pd.to_datetime(ptf.iloc[:, 0], errors='coerce')
    # PTF kolonu
    ptf_col = None
    for c in ptf.columns:
        if 'PTF' in c or c == 'y' or 'Fiyat' in c:
            ptf_col = c
            break
    if ptf_col is None:
        ptf_col = ptf.columns[2]
    ptf = ptf.rename(columns={ptf_col: 'y'})
    ptf = ptf[['ds', 'y']].dropna().sort_values('ds').reset_index(drop=True)
    return ptf

@st.cache_data(ttl=1800)
def hava_yukle():
    # Open-Meteo - Ucretsiz, anahtarsiz - Kayseri
    try:
        url = "https://api.open-meteo.com/v1/forecast"
        params = {
            "latitude": 38.72, "longitude": 35.48,
            "hourly": "temperature_2m,wind_speed_10m",
            "forecast_days": 3,
            "timezone": "Europe/Istanbul"
        }
        r = requests.get(url, params=params, timeout=15)
        j = r.json()
        df = pd.DataFrame({
            'ds': pd.to_datetime(j['hourly']['time']),
            'sicaklik': j['hourly']['temperature_2m'],
            'ruzgar': j['hourly']['wind_speed_10m']
        })
        return df
    except Exception as e:
        return pd.DataFrame()

# ================= MODEL EGITIMI - CACHE'LI =================
@st.cache_resource
def modelleri_egit(ptf_df):
    from prophet import Prophet
    # Prophet icin gunluk + saatlik hazirlik
    df_p = ptf_df.copy()
    # Prophet
    m_prophet = Prophet(daily_seasonality=True, weekly_seasonality=True, yearly_seasonality=False)
    m_prophet.fit(df_p[['ds', 'y']])
    # Klasik - Son 7 gun ayni saat ortalamasi
    # Akilli - Son 7 gun + hava duzeltmesi icin veriyi dondur
    return m_prophet

# ================= ANA AKIS =================
ptf = veri_yukle()
if ptf is None or len(ptf) == 0:
    st.error("ptf_ham.xlsx okunamadi veya bos.")
    st.stop()

hava_df = hava_yukle()
simdi = datetime.datetime.now()
son_veri = ptf['ds'].max()
st.info(f"Son gerceklesen veri: {son_veri.strftime('%d %b %Y %H:%M')} | Toplam {len(ptf)} satir | Hava: {'Bagli' if len(hava_df)>0 else 'Yok'}")

# Sidebar - Hedef tarih secimi
st.sidebar.header("Ayarlar")
varsayilan_hedef = (son_veri + datetime.timedelta(days=1)).date()
hedef_tarih = st.sidebar.date_input("Hedef Tarih", value=varsayilan_hedef)
hedef_tarih = pd.to_datetime(hedef_tarih)

# Hedef gun saatleri
hedef_saatler = pd.date_range(start=hedef_tarih, periods=24, freq='h')
hedef_df = pd.DataFrame({'ds': hedef_saatler})

# 1. PROPHET TAHMINI
m_prophet = modelleri_egit(ptf)
forecast = m_prophet.predict(hedef_df[['ds']])
prophet_tahmin = forecast['yhat'].values

# 2. KLASIK TAHMIN - Son 7 gun ayni saat ort.
klasik_tahmin = []
for saat in range(24):
    # Hedef tarihten onceki 7 gunde ayni saat
    mask = (ptf['ds'].dt.hour == saat) & (ptf['ds'] < hedef_tarih) & (ptf['ds'] >= hedef_tarih - datetime.timedelta(days=7))
    val = ptf.loc[mask, 'y'].mean()
    if np.isnan(val):
        val = ptf['y'].mean()
    klasik_tahmin.append(val)
klasik_tahmin = np.array(klasik_tahmin)

# 3. AKILLI TAHMIN - Klasik + Hava duzeltmesi + Son gun trendi
akilli_tahmin = klasik_tahmin.copy()
if len(hava_df) > 0:
    # Hedef gun hava
    hava_hedef = hava_df[(hava_df['ds'].dt.date == hedef_tarih.date())]
    if len(hava_hedef) >= 24:
        # Sicaklik yuksekse talep artar, PTF artar - basit katsayi
        # Ortalama sicakliktan sapma
        ort_sic = hava_df['sicaklik'].mean()
        for i in range(24):
            sapma = hava_hedef.iloc[i]['sicaklik'] - ort_sic
            # Her 1 derece sapma %1.2 etki
            akilli_tahmin[i] = klasik_tahmin[i] * (1 + sapma * 0.012)
# Son 1 gun trendi - son 24 saat ortalamasi ile 7 gun ortalamasi farki
son_24_ort = ptf.tail(24)['y'].mean()
son_7_ort = ptf.tail(24*7)['y'].mean()
trend_fark = (son_24_ort - son_7_ort) / son_7_ort if son_7_ort != 0 else 0
trend_fark = np.clip(trend_fark, -0.15, 0.15)
akilli_tahmin = akilli_tahmin * (1 + trend_fark)

# Sonuc tablosu
hedef_all = pd.DataFrame({
    'Saat': hedef_saatler.strftime('%H:%M'),
    'ds': hedef_saatler,
    'Klasik': klasik_tahmin.round(0),
    'Prophet': prophet_tahmin.round(0),
    'Akilli': akilli_tahmin.round(0),
})
hedef_all['Ortalama'] = hedef_all[['Klasik', 'Prophet', 'Akilli']].mean(axis=1).round(0)

# ================= GOSTERIM =================
col1, col2, col3, col4 = st.columns(4)
col1.metric("Klasik Ort.", f"{hedef_all['Klasik'].mean():,.0f} TL/MWh")
col2.metric("Prophet Ort.", f"{hedef_all['Prophet'].mean():,.0f} TL/MWh")
col3.metric("Akilli Ort.", f"{hedef_all['Akilli'].mean():,.0f} TL/MWh")
col4.metric("Genel Ort.", f"{hedef_all['Ortalama'].mean():,.0f} TL/MWh")

st.subheader(f"{hedef_tarih.strftime('%d %B %Y')} - Saatlik Tahmin")
st.line_chart(hedef_all.set_index('Saat')[['Klasik', 'Prophet', 'Akilli']])
st.dataframe(hedef_all[['Saat', 'Klasik', 'Prophet', 'Akilli', 'Ortalama']], use_container_width=True, hide_index=True)

# Gecmis + Tahmin birlesik grafik
st.subheader("Gecmis Gerceklesen + Tahmin")
gecmis_goster = ptf.tail(24*3).copy()
gecmis_goster['tip'] = 'Gerceklesen'
tahmin_goster = pd.DataFrame({'ds': hedef_saatler, 'y': hedef_all['Ortalama'].values, 'tip': 'Tahmin'})
birlesik = pd.concat([gecmis_goster, tahmin_goster])
st.line_chart(birlesik.set_index('ds')[['y']])

# Hava
if len(hava_df) > 0:
    st.subheader("Kayseri Hava Tahmini (Open-Meteo)")
    st.line_chart(hava_df.set_index('ds')[['sicaklik']])

# ================= LOG BIRIKTIRME =================
try:
    log_dosyasi = "tahmin_log.csv"
    log_satir = pd.DataFrame([{
        'calisma_zamani': simdi.strftime('%Y-%m-%d %H:%M'),
        'hedef_tarih': str(hedef_tarih.date()),
        'klasik_ort': round(float(hedef_all['Klasik'].mean()), 1),
        'prophet_ort': round(float(hedef_all['Prophet'].mean()), 1),
        'akilli_ort': round(float(hedef_all['Akilli'].mean()), 1),
        'hava_sicaklik_ort': round(float(hava_df['sicaklik'].mean()), 1) if len(hava_df) > 0 else None,
    }])
    if os.path.exists(log_dosyasi):
        eski = pd.read_csv(log_dosyasi)
        yeni = pd.concat([eski, log_satir], ignore_index=True)
        yeni.to_csv(log_dosyasi, index=False)
    else:
        log_satir.to_csv(log_dosyasi, index=False)
except Exception:
    pass

# ================= GECMIS PERFORMANS =================
st.subheader("Gecmis Performans - Son 7 Gunluk Hata")
# Son 7 gunde her gun icin klasik modelin hatasini goster
try:
    hatalar = []
    for gun_geriye in range(1, 8):
        gun = (son_veri.normalize() - datetime.timedelta(days=gun_geriye))
        gercek = ptf[ptf['ds'].dt.date == gun.date()]['y']
        if len(gercek) >= 20:
            # O gun icin onceki 7 gun ortalamasi ile tahmin etmis olsaydik
            onceki = ptf[(ptf['ds'] < gun) & (ptf['ds'] >= gun - datetime.timedelta(days=7))]
            tahmin = onceki.groupby(onceki['ds'].dt.hour)['y'].mean().values
            if len(tahmin) == 24 and len(gercek) == 24:
                mape = np.mean(np.abs(gercek.values - tahmin) / gercek.values) * 100
                hatalar.append({'Tarih': gun.strftime('%d %b'), 'MAPE %': round(mape, 1), 'Gercek Ort.': round(gercek.mean(), 0), 'Tahmin Ort.': round(tahmin.mean(), 0)})
    if hatalar:
        st.dataframe(pd.DataFrame(hatalar), use_container_width=True, hide_index=True)
except Exception as e:
    st.caption(f"Performans hesaplanamadi: {e}")

# Indirme
csv = hedef_all.to_csv(index=False).encode('utf-8')
st.download_button("Tahmini CSV Olarak Indir", csv, file_name=f"ptf_tahmin_{hedef_tarih.date()}.csv", mime="text/csv")