# -*- coding: utf-8 -*-
import pandas as pd
import numpy as np

df = pd.read_csv("tuketim_ham.csv")
df['ds'] = pd.to_datetime(df['date']).dt.tz_localize(None)
df['y'] = df['consumption']

hava = pd.read_csv("hava_gecmis.csv")
hava['ds'] = pd.to_datetime(hava['time'])
df = pd.merge(df, hava, on='ds', how='left')

df['sicaklik_w'] = df['sicaklik_istanbul']*0.5 + df['sicaklik_ankara']*0.3 + df['sicaklik_izmir']*0.2

# Gercek korelasyon ne?
print("Sicaklik - Tuketim korelasyonu:", df[['sicaklik_w','y']].corr().iloc[0,1].round(3))
print("\nSon 7 gun sicaklik ort:", df.tail(24*7)['sicaklik_w'].mean().round(1))
print("Tum veri sicaklik ort:", df['sicaklik_w'].mean().round(1))
print("\nSon 7 gun tuketim ort:", df.tail(24*7)['y'].mean().round(0))
print("Tum veri tuketim ort:", df['y'].mean().round(0))

# Saatlik hata nerede?
print("\n--- NOT: Son hafta ozel bir hafta mi? ---")
print(df.tail(24*7)['ds'].dt.date.unique())