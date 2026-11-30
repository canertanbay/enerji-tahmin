# -*- coding: utf-8 -*-
import pandas as pd
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_percentage_error

# --- Veri ayni ---
ptf = pd.read_excel("ptf_ham.xlsx")
ptf['ds'] = pd.to_datetime(ptf['Tarih'].astype(str) + ' ' + ptf['Saat'].astype(str))
ptf = ptf.rename(columns={'PTF (TL/MWh)': 'y'})
ptf = ptf[['ds','y']]

tuk = pd.read_csv("tuketim_ham.csv")
tuk['ds'] = pd.to_datetime(tuk['date']).dt.tz_localize(None)
tuk = tuk.rename(columns={'consumption': 'tuketim'})
tuk = tuk[['ds','tuketim']]
df = pd.merge(ptf, tuk, on='ds', how='inner')

hava = pd.read_csv("hava_gecmis.csv")
hava['ds'] = pd.to_datetime(hava['time'])
hava = hava.drop(columns=['time'])
df = pd.merge(df, hava, on='ds', how='left')

df['sicaklik_w'] = df['sicaklik_istanbul']*0.5 + df['sicaklik_ankara']*0.3 + df['sicaklik_izmir']*0.2
df['HDD'] = np.maximum(18 - df['sicaklik_w'], 0)
df['CDD'] = np.maximum(df['sicaklik_w'] - 22, 0)
df['ruzgar_w'] = df['ruzgar_istanbul']*0.5 + df['ruzgar_ankara']*0.3 + df['ruzgar_izmir']*0.2

# --- Fiyat icin kritik ozellikler ---
df['saat'] = df['ds'].dt.hour
df['hafta_gunu'] = df['ds'].dt.day_of_week
df['hafta_sonu'] = (df['hafta_gunu'] >= 5).astype(int)

# Gecmis fiyat - En onemli ozellik! Dün bu saat kaçtý? Geçen hafta bu saat kaçtý?
df['lag_24'] = df['y'].shift(24)
df['lag_168'] = df['y'].shift(24*7)
df['lag_tuketim_24'] = df['tuketim'].shift(24)
df = df.dropna()

features = ['saat','hafta_gunu','hafta_sonu','tuketim','lag_tuketim_24','HDD','CDD','sicaklik_w','ruzgar_w','lag_24','lag_168']

kes = df['ds'].max() - pd.Timedelta(days=7)
train = df[df['ds'] <= kes]
test = df[df['ds'] > kes]

model = HistGradientBoostingRegressor(max_iter=500, learning_rate=0.05, max_depth=6, random_state=42)
model.fit(train[features], train['y'])

pred = model.predict(test[features])
mape = mean_absolute_percentage_error(test['y'], pred) * 100
mae = np.mean(np.abs(test['y'] - pred))

print(f"\n--- FIYAT V2 SONUC (Agac Modeli) ---")
print(f"V1 Prophet: %{25.43}")
print(f"V2 HGB:     %{mape:.2f} - Dogruluk %{100-mape:.2f}")
print(f"Ortalama hata: {mae:.0f} TL/MWh")

# Ozellik onemi - hangisi ise yariyor?
import pandas as pd
# HGB'de direk onem yok, permutation ile bakalim
from sklearn.inspection import permutation_importance
imp = permutation_importance(model, test[features], test['y'], n_repeats=5, random_state=42)
for i in imp.importances_mean.argsort()[::-1]:
    print(f"{features[i]}: {imp.importances_mean[i]:.0f}")