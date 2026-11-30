# -*- coding: utf-8 -*-
import pandas as pd
import numpy as np
from prophet import Prophet
from sklearn.ensemble import HistGradientBoostingRegressor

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

prophet = Prophet(daily_seasonality=True, weekly_seasonality=True, yearly_seasonality=True)
prophet.fit(train[['ds','y']])
train = pd.merge(train, prophet.predict(train[['ds']])[['ds','yhat']], on='ds')
test = pd.merge(test, prophet.predict(test[['ds']])[['ds','yhat']], on='ds')
train['residual'] = train['y'] - train['yhat']

features = ['saat','hafta_gunu','tuketim','HDD','CDD','sicaklik_w','ruzgar_w','lag_24','lag_168','yhat']
hgb = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_depth=4, random_state=42)
hgb.fit(train[features], train['residual'])
test['yhat_hibrit'] = test['yhat'] + hgb.predict(test[features])

SATIS_FIYATI = 3200
HEDGE_FIYATI = 3000
MIKTAR_MWH = 100

test['kar_A'] = (SATIS_FIYATI - test['y']) * MIKTAR_MWH
test['hedge_yap'] = test['yhat_hibrit'] > HEDGE_FIYATI
test['alis_fiyati_B'] = np.where(test['hedge_yap'], HEDGE_FIYATI, test['y'])
test['kar_B'] = (SATIS_FIYATI - test['alis_fiyati_B']) * MIKTAR_MWH

toplam_A = test['kar_A'].sum()
toplam_B = test['kar_B'].sum()
fark = toplam_B - toplam_A

print("\n" + "="*50)
print("KAR SIMULASYONU - Son 7 Gun, Saatte 100 MWh")
print("="*50)
print(f"Satis fiyati: {SATIS_FIYATI} TL/MWh")
print(f"Hedge fiyati: {HEDGE_FIYATI} TL/MWh")
print(f"\nA - Korlemesine (Hep Spot): {toplam_A:,.0f} TL kar")
print(f"B - Model ile (Hibrit):     {toplam_B:,.0f} TL kar")
print(f"\nFARK: {fark:,.0f} TL")
if fark > 0:
    print(f">>> Model 1 haftada {fark:,.0f} TL EKSTRA kazandirdi!")
    print(f">>> Yillik kabaca: {fark*52:,.0f} TL")
else:
    print(f">>> Model bu hafta zarar ettirdi, hedge esigini dusurmemiz lazim.")

print(f"\nHedge yapilan saat sayisi: {test['hedge_yap'].sum()} / {len(test)}")
print(f"Dogru hedge: {((test['hedge_yap']) & (test['y']>3000)).sum()}")
print(f"Yanlis hedge: {((test['hedge_yap']) & (test['y']<=3000)).sum()}")