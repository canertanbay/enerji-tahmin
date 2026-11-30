# -*- coding: utf-8 -*-
from eptr2 import EPTR2
import pandas as pd

eptr = EPTR2(use_dotenv=True, recycle_tgt=True)

print("Veri cekiliyor...")

parcalar = [
    ("2023-12-01", "2024-11-30"),
    ("2024-12-01", "2025-11-30"),
    ("2025-12-01", "2026-11-30"),
]

tum = []
for bas, bit in parcalar:
    print(f"{bas} -> {bit} cekiliyor...")
    df = eptr.call("rt-cons", start_date=bas, end_date=bit)
    print(f"  {len(df)} satir geldi")
    tum.append(df)

son = pd.concat(tum, ignore_index=True)
print(son.head())
print(f"Toplam: {len(son)} satir")
son.to_csv("tuketim_ham.csv", index=False)
print("tuketim_ham.csv kaydedildi!")