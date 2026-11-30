# -*- coding: utf-8 -*-
import pandas as pd
import numpy as np
from prophet import Prophet
from sklearn.metrics import mean_absolute_error

# 1. Tuketim
df = pd.read_csv("tuketim_ham.csv")
df['ds'] = pd.to_datetime(df['date']).dt.tz_localize(None)
df['y'] = df['consumption']
df = df[['ds','y']]

# 2. Hava
hava = pd.read_csv("hava_gecmis.csv")
hava['ds'] = pd.to_datetime(hava['time'])
hava = hava.drop(columns=['time'])

df = pd.merge(df, hava, on='ds', how='left')

# 3. Tatil ozelligi - basit versiyon: Hafta sonu + resmi tatiller
# Simdilik sadece hafta sonu, resmi tatilleri bir sonraki adimda ekleyecegiz
df['hafta_sonu'] = (df['ds'].dt.day_of_week >= 5).astype(int)
# Sicaklik etkisi U seklinde: cok sicak ve cok soguk tuketimi artirir
df['sicaklik_ort'] = (df['sicaklik_istanbul'] + df['sicaklik_ankara'] + df['sicaklik_izmir']) / 3
df['sicaklik_kare'] = df['sicaklik_ort'] ** 2

# 4. Train / Test ayir
kes = df['ds'].max() - pd.Timedelta(days=7)
train = df[df['ds'] <= kes].copy()
test = df[df['ds'] > kes].copy()

model = Prophet(daily_seasonality=True, weekly_seasonality=True, yearly_seasonality=True)
model.add_regressor('sicaklik_ort')
model.add_regressor('sicaklik_kare')
model.add_regressor('ruzgar_istanbul')
model.add_regressor('hafta_sonu')

model.fit(train)

future = model.make_future_dataframe(periods=24*7, freq='h')
# future'a hava verisini ekle
future = pd.merge(future, df[['ds','sicaklik_ort','sicaklik_kare','ruzgar_istanbul','hafta_sonu']], on='ds', how='left')
future = future.bfill()

tahmin = model.predict(future)
tahmin = tahmin[tahmin['ds'] > kes][['ds','yhat']]
birles = pd.merge(test[['ds','y']], tahmin, on='ds')
mape = (abs(birles['y'] - birles['yhat']) / birles['y'] * 100).mean()

print(f"\n--- V2 SONUC ---")
print(f"ESKI MAPE: %4.18 - Dogruluk %95.82")
print(f"YENI MAPE: %{mape:.2f} - Dogruluk %{100-mape:.2f}")
print(f"iyilesme: %{4.18 - mape:.2f} puan")