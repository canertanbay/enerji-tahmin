# -*- coding: utf-8 -*-
import pandas as pd
import requests
from datetime import datetime, timedelta

base_url = "https://seffaflik.epias.com.tr/electricity-service/v1/consumption/data/real-time-consumption"

all_data = []
start = datetime(2023, 12, 1)
end = datetime(2026, 11, 30)
current = start

print("Veri cekiliyor...")

while current <= end:
    next_month = (current.replace(day=28) + timedelta(days=4)).replace(day=1)
    month_end = min(next_month - timedelta(days=1), end)

    params = {
        "startDate": current.strftime("%Y-%m-%dT00:00:00+03:00"),
        "endDate": month_end.strftime("%Y-%m-%dT23:59:59+03:00"),
        "region": "TR1",
        "page": 1
    }

    try:
        r = requests.get(base_url, params=params, timeout=30)
        data = r.json()
        items = data.get("items", [])
        print(f"{current.strftime('%Y-%m')} -> {len(items)} satir")
        all_data.extend(items)
    except Exception as e:
        print(f"Hata {current.strftime('%Y-%m')}: {e}")

    current = next_month

df = pd.DataFrame(all_data)
print(df.head())
print(f"Toplam: {len(df)} satir")
df.to_csv("tuketim_ham.csv", index=False)
print("tuketim_ham.csv kaydedildi!")