# -*- coding: utf-8 -*-
import pandas as pd
import numpy as np
from prophet import Prophet
import matplotlib.pyplot as plt
from sklearn.metrics import mean_absolute_error, mean_squared_error

df = pd.read_csv("tuketim_ham.csv")
df['ds'] = pd.to_datetime(df['date']).dt.tz_localize(None)
df['y'] = df['consumption']
df = df[['ds','y']].sort_values('ds')

# Son 7 gun = test, gerisi = egitim
kes = df['ds'].max() - pd.Timedelta(days=7)
train = df[df['ds'] <= kes]
test = df[df['ds'] > kes]

print(f"Egitim: {len(train)} satir, Test: {len(test)} satir")

model = Prophet(daily_seasonality=True, weekly_seasonality=True, yearly_seasonality=True)
model.fit(train)

future = model.make_future_dataframe(periods=24*7, freq='h')
tahmin = model.predict(future)
tahmin = tahmin[tahmin['ds'] > kes][['ds','yhat']]

birles = pd.merge(test, tahmin, on='ds')
birles['hata'] = birles['y'] - birles['yhat']
birles['hata_yuzde'] = abs(birles['hata']) / birles['y'] * 100

mae = mean_absolute_error(birles['y'], birles['yhat'])
rmse = np.sqrt(mean_squared_error(birles['y'], birles['yhat']))
mape = birles['hata_yuzde'].mean()

print(f"\n--- SONUCLAR ---")
print(f"MAE: {mae:.0f} MWh")
print(f"RMSE: {rmse:.0f} MWh")
print(f"MAPE: %{mape:.2f} -> Dogruluk: %{100-mape:.2f}")

birles.to_csv("hata_olcum.csv", index=False)

plt.figure(figsize=(14,6))
plt.plot(birles['ds'], birles['y'], label='Gercek', color='black')
plt.plot(birles['ds'], birles['yhat'], label='Tahmin', color='#0072B2')
plt.title(f'Son 7 Gun Test - Dogruluk %{100-mape:.2f} (MAPE %{mape:.2f})')
plt.ylabel('Tuketim (MWh)')
plt.legend()
plt.grid(alpha=0.3)
plt.tight_layout()
plt.savefig("hata_grafigi.png", dpi=150)
print("hata_grafigi.png kaydedildi!")