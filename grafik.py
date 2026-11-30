# -*- coding: utf-8 -*-
import pandas as pd
import matplotlib.pyplot as plt

tahmin = pd.read_csv("tahmin.csv", parse_dates=["ds"])
ham = pd.read_csv("tuketim_ham.csv")
ham['ds'] = pd.to_datetime(ham['date']).dt.tz_localize(None)

# son 14 gun gercek + gelecek 7 gun tahmin
son_tarih = ham['ds'].max()
bas = son_tarih - pd.Timedelta(days=14)
bit = son_tarih + pd.Timedelta(days=7)

g = tahmin[(tahmin['ds'] >= bas) & (tahmin['ds'] <= bit)]
h = ham[(ham['ds'] >= bas) & (ham['ds'] <= son_tarih)]

plt.figure(figsize=(14, 6))
plt.plot(h['ds'], h['consumption'], label='Gercek', color='black', linewidth=1)
plt.plot(g['ds'], g['yhat'], label='Tahmin', color='#0072B2', linewidth=2)
plt.fill_between(g['ds'], g['yhat_lower'], g['yhat_upper'], color='#0072B2', alpha=0.2)
plt.axvline(son_tarih, color='red', linestyle='--', label='Bugun')
plt.title('Turkiye Elektrik Tuketim Tahmini - Son 14 Gun + Gelecek 7 Gun')
plt.ylabel('Tuketim (MWh)')
plt.legend()
plt.grid(alpha=0.3)
plt.tight_layout()
plt.savefig("tahmin_7gun.png", dpi=150)
print("tahmin_7gun.png kaydedildi!")