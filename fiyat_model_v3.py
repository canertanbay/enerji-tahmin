# -*- coding: utf-8 -*-
import pandas as pd
import numpy as np
from prophet import Prophet
from sklearn.ensemble import HistGradientBoostingRegressor

# --- Veri ---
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
df['saat'] = df['ds'].dt.hour
df['hafta_gunu'] = df['ds'].dt.day_of_week
df['lag_24'] = df['y'].shift(24)
df['lag_168'] = df['y'].shift(24*7)
df = df.dropna().copy()

kes = df['ds'].max() - pd.Timedelta(days=7)
train = df[df['ds'] <= kes].copy()
test = df[df['ds'] > kes].copy()

# 1. ADIM: Prophet trendi bulsun
prophet = Prophet(daily_seasonality=True, weekly_seasonality=True, yearly_seasonality=True)
prophet.fit(train[['ds','y']])
train_pred = prophet.predict(train[['ds']])[['ds','yhat']]
test_pred = prophet.predict(test[['ds']])[['ds','yhat']]

train = pd.merge(train, train_pred, on='ds')
test = pd.merge(test, test_pred, on='ds')
train['residual'] = train['y'] - train['yhat']
test['residual'] = test['y'] - test['yhat']

# 2. ADIM: Agac sadece hatayi duzeltsin
features = ['saat','hafta_gunu','tuketim','HDD','CDD','sicaklik_w','ruzgar_w','lag_24','lag_168','yhat']
hgb = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_depth=4, random_state=42)
hgb.fit(train[features], train['residual'])

test['yhat_hibrit'] = test['yhat'] + hgb.predict(test[features])

# Degerlendir - MAPE degil, MAE + Pik MAE
def degerlendir(gercek, tahmin, ad):
    mae = np.mean(np.abs(gercek - tahmin))
    print(f"{ad} - MAE: {mae:.0f} TL")
    return mae

print("\n--- FIYAT V3 HIBRIT ---")
degerlendir(test['y'], test['yhat'], "Prophet tek basina")
degerlendir(test['y'], test['yhat_hibrit'], "Hibrit (Prophet + Agac)")

# Pik saatler 09-22
pik = test[(test['saat']>=9)&(test['saat']<=22)]
print("\n--- PIK SAATLER (09-22) - Asil onemli olan ---")
degerlendir(pik['y'], pik['yhat'], "Prophet Pik")
degerlendir(pik['y'], pik['yhat_hibrit'], "Hibrit Pik")