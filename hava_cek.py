# -*- coding: utf-8 -*-
import requests
import pandas as pd

# 3 sehir: Istanbul, Ankara, Izmir
sehirler = {
    "istanbul": (41.0082, 28.9784),
    "ankara": (39.9334, 32.8597),
    "izmir": (38.4192, 27.1287)
}

tum_veri = None

for isim, (lat, lon) in sehirler.items():
    url = "https://archive-api.open-meteo.com/v1/archive"
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": "2023-01-01",
        "end_date": "2026-11-30",
        "hourly": "temperature_2m,wind_speed_10m,precipitation,relative_humidity_2m",
        "timezone": "Europe/Istanbul"
    }
    print(f"{isim} cekiliyor...")
    r = requests.get(url, params=params).json()
    df = pd.DataFrame(r['hourly'])
    df['time'] = pd.to_datetime(df['time'])
    df = df.rename(columns={
        'temperature_2m': f'sicaklik_{isim}',
        'wind_speed_10m': f'ruzgar_{isim}',
        'precipitation': f'yagis_{isim}',
        'relative_humidity_2m': f'nem_{isim}'
    })
    if tum_veri is None:
        tum_veri = df
    else:
        tum_veri = pd.merge(tum_veri, df, on='time')

tum_veri.to_csv("hava_gecmis.csv", index=False)
print(f"Bitti! {len(tum_veri)} satir")
print(tum_veri.head())