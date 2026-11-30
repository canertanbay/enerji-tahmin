# -*- coding: utf-8 -*-
import pandas as pd
import numpy as np
from prophet import Prophet

df = pd.read_csv("tuketim_ham.csv")
df['ds'] = pd.to_datetime(df['date']).dt.tz_localize(None)
df['y'] = df['consumption']
df = df[['ds','y']]

hava = pd.read_csv("hava_gecmis.csv")
hava['ds'] = pd.to_datetime(hava['time'])
hava = hava.drop(columns=['time'])
df = pd.merge(df, hava, on='ds', how='left')

# --- DUZELTILMIS OZELLIKLER ---
# Agirlikli sicaklik: Istanbul %50, Ankara %30, Izmir %20 (nufus + sanayi)
df['sicaklik_w'] = df['sicaklik_istanbul']*0.5 + df['sicaklik_ankara']*0.3 + df['sicaklik_izmir']*0.2

# Isitma / Sogutma Derece Gunu - Enerji sektorunun standart yontemi
# 18 derece konfor noktasi
df['HDD'] = np.maximum(18 - df['sicaklik_w'], 0)  # Soguksa isitma lazim
df['CDD'] = np.maximum(df['sicaklik_w'] - 22, 0)  # Sicaksa klima lazim

df['hafta_sonu'] = (df['ds'].dt.day_of_week >= 5).astype(int)

kes = df['ds'].max() - pd.Timedelta(days=7)
train = df[df['ds'] <= kes].copy()
test = df[df['ds'] > kes].copy()

model = Prophet(daily_seasonality=True, weekly_seasonality=True, yearly_seasonality=True)
model.add_regressor('HDD')
model.add_regressor('CDD')
model.add_regressor('hafta_sonu')
model.fit(train)

future = model.make_future_dataframe(periods=24*7, freq='h')
future = pd.merge(future, df[['ds','HDD','CDD','hafta_sonu']], on='ds', how='left')
future = future.bfill()

tahmin = model.predict(future)
tahmin = tahmin[tahmin['ds'] > kes][['ds','yhat']]
birles = pd.merge(test[['ds','y']], tahmin, on='ds')
mape = (abs(birles['y'] - birles['yhat']) / birles['y'] * 100).mean()

print(f"\n--- V3 SONUC ---")
print(f"V1 (sadece takvim): %4.18")
print(f"V2 (ham hava):      %4.51")
print(f"V3 (HDD/CDD):       %{mape:.2f} - Dogruluk %{100-mape:.2f}")