import pandas as pd
import numpy as np
import requests
from prophet import Prophet
from sklearn.ensemble import HistGradientBoostingRegressor

print("D+2 icin tahmin hazirlaniyor...")

# 1. Gecmis veri + model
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
df = df.reset_index(drop=True)

prophet = Prophet(daily_seasonality=True, weekly_seasonality=True, yearly_seasonality=True)
prophet.fit(df[['ds','y']])
df['yhat'] = prophet.predict(df[['ds']])['yhat']
df['residual'] = df['y'] - df['yhat']
features = ['saat','hafta_gunu','tuketim','HDD','CDD','sicaklik_w','ruzgar_w','lag_24','lag_168','yhat']
hgb = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_depth=4, random_state=42)
hgb.fit(df[features], df['residual'])

prophet_tuk = Prophet(daily_seasonality=True, weekly_seasonality=True, yearly_seasonality=True)
prophet_tuk.fit(df[['ds','tuketim']].rename(columns={'tuketim':'y'}))

# 2. Canli hava tahmini - Open-Meteo - D+2 ICIN 3 GUN LAZIM
def hava_cek(lat, lon):
    url = f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&hourly=temperature_2m,wind_speed_10m&forecast_days=3&timezone=Europe%2FIstanbul"
    r = requests.get(url).json()
    h = pd.DataFrame(r['hourly'])
    h['time'] = pd.to_datetime(h['time'])
    return h

print("Hava tahmini cekiliyor...")
ist = hava_cek(41.01, 28.98)
ank = hava_cek(39.93, 32.86)
izm = hava_cek(38.42, 27.14)

# 3. D+2 - 24 saat (YARIN DEGIL, OBUR GUN)
simdi = pd.Timestamp.now(tz='Europe/Istanbul')
if simdi.hour < 13:
    # Saat 13:00'ten once, D+1 (yarin) tahmin et
    hedef = simdi.normalize() + pd.Timedelta(days=1)
    print("Saat 13:00 oncesi, D+1 (yarin) tahmin ediliyor...")
else:
    # Saat 13:00 gecti, D+2 (obur gun) tahmin et
    hedef = simdi.normalize() + pd.Timedelta(days=2)
    print("Saat 13:00 sonrasi, D+2 (obur gun) tahmin ediliyor...")
saatler = pd.date_range(hedef, periods=24, freq='h', tz='Europe/Istanbul').tz_localize(None)
fut = pd.DataFrame({'ds': saatler})
fut = fut.merge(ist.rename(columns={'time':'ds','temperature_2m':'sicaklik_istanbul','wind_speed_10m':'ruzgar_istanbul'}), on='ds', how='left')
fut = fut.merge(ank.rename(columns={'time':'ds','temperature_2m':'sicaklik_ankara','wind_speed_10m':'ruzgar_ankara'}), on='ds', how='left')
fut = fut.merge(izm.rename(columns={'time':'ds','temperature_2m':'sicaklik_izmir','wind_speed_10m':'ruzgar_izmir'}), on='ds', how='left')

fut['sicaklik_w'] = fut['sicaklik_istanbul']*0.5 + fut['sicaklik_ankara']*0.3 + fut['sicaklik_izmir']*0.2
fut['HDD'] = np.maximum(18 - fut['sicaklik_w'], 0)
fut['CDD'] = np.maximum(fut['sicaklik_w'] - 22, 0)
fut['ruzgar_w'] = fut['ruzgar_istanbul']*0.5 + fut['ruzgar_ankara']*0.3 + fut['ruzgar_izmir']*0.2
fut['saat'] = fut['ds'].dt.hour
fut['hafta_gunu'] = fut['ds'].dt.day_of_week
fut['tuketim'] = prophet_tuk.predict(fut[['ds']])['yhat']
son_veri = df.set_index('ds')['y']

# D+2 DUZELTMESI: lag_24 = D+1 fiyati, excel'de yoksa bugunun (D+0) ayni saatini kullan
def lag_bul(d, saat_farki):
    v = son_veri.get(d - pd.Timedelta(hours=saat_farki), None)
    if v is None or pd.isna(v):
        # D+1 yoksa 48 saat oncesine (bugune) dus
        v = son_veri.get(d - pd.Timedelta(hours=48), son_veri.iloc[-1])
    return v

fut['lag_24'] = [lag_bul(d, 24) for d in fut['ds']]
fut['lag_168'] = [son_veri.get(d - pd.Timedelta(hours=168), son_veri.iloc[-1]) for d in fut['ds']]
fut['yhat'] = prophet.predict(fut[['ds']])['yhat']
fut['tahmin'] = fut['yhat'] + hgb.predict(fut[features])
# Dashboard ile ayni esik: 2600 (eskiden 3000 idi, tutarsizdi)
fut['hedge'] = np.where(fut['tahmin'] > 2600, 'HEDGE YAP', 'SPOT AL')

fut_out = fut[['ds','saat','sicaklik_w','tuketim','tahmin','hedge']].copy()
fut_out.to_csv("yarin_tahmin.csv", index=False)
print(fut_out.to_string(index=False))
print(f"\nD+2 ({hedef.date()}) en pahali saat:", fut_out.loc[fut_out['tahmin'].idxmax(), 'ds'], f"{fut_out['tahmin'].max():.0f} TL")
print(f"D+2 ortalama: {fut_out['tahmin'].mean():.0f} TL")
print("Kaydedildi: yarin_tahmin.csv - Artik D+2 tahmini tutuyor")