# -*- coding: utf-8 -*-
from playwright.sync_api import sync_playwright
import pandas as pd, datetime, json, time, os

USER = input("EPIAS kullanici adin: ")
PWD = input("EPIAS sifren: ")

with sync_playwright() as p:
    browser = p.chromium.launch(headless=False)  # Gozunle goreceksin
    page = browser.new_page(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36")
    print("Tarayici acildi, EPIAS giris sayfasina gidiliyor...")
    page.goto("https://giris.epias.com.tr/cas/login?service=https://seffaflik.epias.com.tr", timeout=60000)
    time.sleep(2)
    # Giris formu - EPÝAÞ'in klasik formu
    try:
        page.fill('input[name="username"]', USER)
        page.fill('input[name="password"]', PWD)
        page.click('button[type="submit"], input[type="submit"]')
    except Exception as e:
        print("Form bulunamadi, elle girmen gerekebilir:", e)
        print("Tarayicida elle giris yap, 30 saniye bekliyorum...")
        time.sleep(30)

    time.sleep(5)
    print("Giris yapildi, simdi PTF cekiliyor...")
    # Simdi ayni tarayici icinden API'yi cagir - cunku cookie tarayicida
    bugun = datetime.date.today()
    baslangic = bugun - datetime.timedelta(days=30)
    start_str = baslangic.strftime("%Y-%m-%dT00:00:00+03:00")
    end_str = bugun.strftime("%Y-%m-%dT23:59:59+03:00")
    url = f"https://seffaflik.epias.com.tr/transparency/service/market/day-ahead-market-price?startDate={start_str}&endDate={end_str}"
    resp = page.evaluate(f"async () => {{ const r = await fetch('{url}'); return await r.text(); }}")
    # resp string, json'a cevir
    try:
        j = json.loads(resp)
        items = j["body"]["dayAheadMarketPriceList"]
    except:
        print("API'den gelen cevap JSON degil, ilk 500 karakter:")
        print(resp[:500])
        browser.close()
        raise SystemExit

    df = pd.DataFrame(items)
    df['ds'] = pd.to_datetime(df['date'])
    df = df.rename(columns={'price': 'PTF (TL/MWh)'})
    df['Tarih'] = df['ds'].dt.strftime('%Y-%m-%d')
    df['Saat'] = df['ds'].dt.strftime('%H:%M')
    df[['Tarih','Saat','PTF (TL/MWh)']].to_excel("ptf_ham.xlsx", index=False)
    print(f"Tamam - {len(df)} satir yazildi, son veri: {df['ds'].max()}")
    browser.close()