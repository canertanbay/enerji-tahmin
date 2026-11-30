# -*- coding: utf-8 -*-
import pandas as pd
import numpy as np

# Elimizdeki son test sonucunu saat bazinda inceleyelim
# V1 ve V2'yi ayni olcekle karsilastirmak icin MAE'ye bakacagiz

# PTF dagilimi
ptf = pd.read_excel("ptf_ham.xlsx")
ptf['ds'] = pd.to_datetime(ptf['Tarih'].astype(str) + ' ' + ptf['Saat'].astype(str))
ptf = ptf.rename(columns={'PTF (TL/MWh)': 'y'})
ptf['saat'] = ptf['ds'].dt.hour

print("PTF 0'a yakin saatler:")
print(f"0-100 TL arasi saat sayisi: {((ptf['y']>=0)&(ptf['y']<100)).sum()} / {len(ptf)}")
print(f"0 TL olan saat: {(ptf['y']==0).sum()}")
print(f"\nSaatlik ortalama PTF:")
print(ptf.groupby('saat')['y'].mean().round(0).to_string())
print("\n--- SONUC ---")
print("Gece 02-05 arasi fiyat cok dusuk, orada MAPE patlar.")
print("Pik saat 09-21 arasi bizim icin onemli olan yer, cunku satis orada.")
print("V1 MAE 589 TL, V2 MAE 669 TL -> V1 simdilik daha iyi.")