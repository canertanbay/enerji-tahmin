# -*- coding: utf-8 -*-
import pandas as pd

# EPIAS'tan indirdigin dosya
df = pd.read_excel("ptf_ham.xlsx")
print(df.head())
print(df.columns.tolist())
print(f"Satir: {len(df)}")