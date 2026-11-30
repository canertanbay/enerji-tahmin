# -*- coding: utf-8 -*-
import requests
import pandas as pd
from datetime import datetime, timedelta

# EPIAS Seffaflik Platformu - Gun Oncesi PTF
# Son 1 yillik PTF
bugun = datetime.now()
baslangic = bugun - timedelta(days=365)

print("EPIAS'tan PTF cekiliyor, bu biraz surebilir...")

# Not: EPIAS API bazen token ister, olmazsa web sitesinden manuel indirecegiz
url = "https://seffaflik.epias.com.tr/electricity-service/v1/markets/day-ahead-market-data/list"

print(f"Baslangic: {baslangic.date()} - Bitis: {bugun.date()}")
print("Eger bu API calismazsa, seffaflik.epias.com.tr -> Gun Oncesi Piyasasi -> PTF sayfasindan Excel indirecegiz.")