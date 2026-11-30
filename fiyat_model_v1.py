# -*- coding: utf-8 -*-
import pandas as pd
import numpy as np
from prophet import Prophet

# 1. PTF
ptf = pd.read_excel("ptf_ham.xlsx")
ptf['ds'] = pd.to_datetime(ptf['Tarih'].astype(str) + ' ' + ptf['Saat'].astype(str))
ptf = ptf.rename(columns={'PTF (TL/MWh)': 'y'})
ptf = ptf[['ds','y']]

# 2. Tuketim
tuk = pd.read_csv("tuketim_ham.csv")
tuk['ds'] = pd.to_datetime(tuk['date']).dt.tz_localize(None)
tuk = tuk.rename(columns={'consumption': 'tuketim'})
tuk = tuk[['ds','tuketim']]
df = pd.merge(ptf, tuk, on='ds', how='inner')

# 3. Hava
hava = pd.read_csv("hava_gecmis.csv")
hava['ds'] = pd.to_datetime(hava['time'])
hava = hava.drop(columns=['time'])
df = pd.merge(df, hava, on='ds', how='left')

# Ozellikler
df['sicaklik_w'] = df['sicaklik_istanbul']*0.5 + df['sicaklik_ankara']*0.3 + df['sicaklik_izmir']*0.2
df['HDD'] = np.maximum(18 - df['sicaklik_w'], 0)
df['CDD'] = np.maximum(df['sicaklik_w'] - 22, 0)
# Ruzgar burada onemli! Ruzgar artarsa fiyat duser
df['ruzgar_w'] = df['ruzgar_istanbul']*0.5 + df['ruzgar_ankara']*0.3 + df['ruzgar_izmir']*0.2

print(f"Birlesmis veri: {len(df)} satir")
print(f"Tarih: {df['ds'].min()} - {df['ds'].max()}")
print(f"PTF ort: {df['y'].mean():.0f} TL, max: {df['y'].max():.0f}, min: {df['y'].min():.0f}")

# Train / Test - son 7 gun
kes = df['ds'].max() - pd.Timedelta(days=7)
train = df[df['ds'] <= kes].copy()
test = df[df['ds'] > kes].copy()

model = Prophet(daily_seasonality=True, weekly_seasonality=True, yearly_seasonality=True)
model.add_regressor('tuketim')
model.add_regressor('HDD')
model.add_regressor('CDD')
model.add_regressor('ruzgar_w')
model.fit(train)

future = model.make_future_dataframe(periods=24*7, freq='h')
future = pd.merge(future, df[['ds','tuketim','HDD','CDD','ruzgar_w']], on='ds', how='left')
future = future.bfill()

tahmin = model.predict(future)
tahmin = tahmin[tahmin['ds'] > kes][['ds','yhat']]
birles = pd.merge(test[['ds','y']], tahmin, on='ds')
mape = (abs(birles['y'] - birles['yhat']) / birles['y'] * 100).mean()

print(f"\n--- FIYAT V1 SONUC ---")
print(f"MAPE: %{mape:.2f} - Dogruluk %{100-mape:.2f}")
print(f"Ortalama mutlak hata: {abs(birles['y']-birles['yhat']).mean():.0f} TL/MWh")