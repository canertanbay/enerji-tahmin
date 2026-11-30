# -*- coding: utf-8 -*-
import pandas as pd
from prophet import Prophet
import matplotlib.pyplot as plt

df = pd.read_csv("tuketim_ham.csv")
print(df.head())
print(df.columns.tolist())

# prophet icin ds ve y lazim
df['ds'] = pd.to_datetime(df['date']).dt.tz_localize(None)
df['y'] = df['consumption']
df = df[['ds', 'y']].sort_values('ds')

print(f"Egitim verisi: {len(df)} satir, {df['ds'].min()} -> {df['ds'].max()}")

model = Prophet(daily_seasonality=True, weekly_seasonality=True, yearly_seasonality=True)
model.fit(df)
print("Model egitildi!")

future = model.make_future_dataframe(periods=24*7, freq='h')
tahmin = model.predict(future)

tahmin[['ds', 'yhat', 'yhat_lower', 'yhat_upper']].to_csv("tahmin.csv", index=False)
print("tahmin.csv kaydedildi!")

fig = model.plot(tahmin)
plt.savefig("tahmin_grafigi.png")
print("Grafik kaydedildi!")