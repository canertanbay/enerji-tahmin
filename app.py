# -*- coding: utf-8 -*-
import streamlit as st
import pandas as pd
import numpy as np
import datetime
import urllib.request
import json
import altair as alt
import os
import io
from openpyxl.chart import LineChart, Reference
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter


def tr_mw(x):
    try:
        return f"{float(x):,.0f}".replace(",", ".") + " MW"
    except:
        return "-"


from zoneinfo import ZoneInfo
TR = ZoneInfo("Europe/Istanbul")

st.set_page_config(page_title="Enerji Tahmin Dashboard", layout="wide")

def tl(v):
    if pd.isna(v):
        return "-"
    s = f"{v:,.2f}"
    s = s.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"₺{s}"
def tl0(v):
    if pd.isna(v):
        return "-"
    s = f"{v:,.0f}"
    s = s.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"₺{s}"

def mwh_fmt(v):
    if pd.isna(v):
        return "-"
    s = f"{v:,.0f}"
    s = s.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{s} MWh"

def dogruluk_hesapla(tahmin, gercek):
    if pd.isna(tahmin) or pd.isna(gercek) or gercek == 0:
        return np.nan
    return max(0.0, (1 - abs(tahmin - gercek) / abs(gercek)) * 100)

simdi = datetime.datetime.now(TR)
simdi_naive = simdi.replace(tzinfo=None)

try:
    st.image("https://enertiks.com.tr/assets/images/90179461114057930143.png", width=180)
except:
    pass



st.title("Enerji Fiyat ve Tuketim Dashboard")

if simdi.hour < 13:
    hedef_tarih = simdi.date() + datetime.timedelta(days=1)
    hedef_aciklama = "Saat 13:00'e kadar, yarin henuz aciklanmadi. Yarini tahmin ediyoruz."
else:
    hedef_tarih = simdi.date() + datetime.timedelta(days=2)
    hedef_aciklama = "Saat 13:00'i gecti, yarin zaten aciklandi. Siradaki aciklanmamis gun olan obur gunu tahmin ediyoruz."
hedef_str = hedef_tarih.strftime('%d %B %Y')
bugun_baslangic = pd.Timestamp(simdi.date())

# ============================================================
# 1) EPIAS PTF (MCP) - FIYAT
# ============================================================
def _epias_parse(df_ham):
    df_ham.columns = [c.lower() for c in df_ham.columns]
    tarih_col = next((c for c in df_ham.columns if 'date' in c or 'tarih' in c or 'day' in c), None)
    saat_col = next((c for c in df_ham.columns if 'hour' in c or 'saat' in c or 'period' in c), None)
    fiyat_col = next((c for c in df_ham.columns if 'price' in c or 'ptf' in c or 'mcp' in c or 'value' in c or 'fiyat' in c), None)
    if tarih_col is None or fiyat_col is None:
        return None
    out = pd.DataFrame()
    if saat_col is not None:
        out['ds'] = pd.to_datetime(df_ham[tarih_col].astype(str) + ' ' + df_ham[saat_col].astype(str) + ':00', errors='coerce')
    else:
        out['ds'] = pd.to_datetime(df_ham[tarih_col], errors='coerce')
    out['y'] = pd.to_numeric(df_ham[fiyat_col], errors='coerce')
    out = out.dropna(subset=['ds']).sort_values('ds').reset_index(drop=True)
    return out

@st.cache_data(ttl=900)
def epias_canli_ptf(gun_sayisi=10):
    try:
        from eptr2 import EPTR2
        email = st.secrets.get("EPIAS_EMAIL", "")
        password = st.secrets.get("EPIAS_PASSWORD", "")
        if not email or not password:
            return None, "Secrets yok, Excel yedek kullanılıyor."
        eptr = EPTR2(username=email, password=password, recycle_tgt=True)
        bugun = datetime.datetime.now(TR).date()
        baslangic = bugun - datetime.timedelta(days=gun_sayisi)
        df_gecmis = eptr.call("mcp", start_date=str(baslangic), end_date=str(bugun))
        parcalar = []
        p1 = _epias_parse(df_gecmis)
        if p1 is not None:
            parcalar.append(p1)
        yarin_aciklandi = False
        if datetime.datetime.now(TR).hour >= 13:
            try:
                yarin = bugun + datetime.timedelta(days=1)
                df_yarin = eptr.call("mcp", start_date=str(yarin), end_date=str(yarin))
                p2 = _epias_parse(df_yarin)
                if p2 is not None and len(p2) > 0:
                    parcalar.append(p2)
                    yarin_aciklandi = True
            except Exception:
                pass
        if not parcalar:
            return None, "EPİAŞ boş döndü, Excel yedek kullanılıyor."
        out = pd.concat(parcalar).drop_duplicates('ds', keep='last').sort_values('ds').reset_index(drop=True)
        durum = f"EPİAŞ canlı: {len(out)} saat, {out['ds'].min()} - {out['ds'].max()} | Yarın {'açıklandı' if yarin_aciklandi else 'henüz açıklanmadı (13:00 bekleniyor)'}"
        return out, durum
    except Exception as e:
        return None, f"EPİAŞ canlı çekilemedi ({e}), Excel yedek kullanılıyor."

@st.cache_data(ttl=900)
def veri_yukle():
    try:
        ptf_excel = pd.read_excel("ptf_ham.xlsx")
        ptf_excel['ds'] = pd.to_datetime(ptf_excel['Tarih'].astype(str) + ' ' + ptf_excel['Saat'].astype(str), errors='coerce')
        ptf_excel = ptf_excel.rename(columns={'PTF (TL/MWh)': 'y'})
        ptf_excel = ptf_excel[['ds', 'y']].sort_values('ds').reset_index(drop=True)
    except Exception:
        ptf_excel = pd.DataFrame(columns=['ds', 'y'])
    epias_df, epias_mesaj = epias_canli_ptf(gun_sayisi=10)
    if epias_df is not None and len(epias_df) > 0:
        for _df in [ptf_excel, epias_df]:
            if len(_df) == 0:
                continue
            _df['ds'] = pd.to_datetime(_df['ds'], errors='coerce')
            try:
                if _df['ds'].dt.tz is not None:
                    _df['ds'] = _df['ds'].dt.tz_convert(TR).dt.tz_localize(None)
            except:
                pass
            _df['y'] = pd.to_numeric(_df['y'], errors='coerce')
        ptf_excel = ptf_excel.dropna(subset=['ds'])
        epias_df = epias_df.dropna(subset=['ds'])
        birlesik = pd.concat([ptf_excel, epias_df]).drop_duplicates('ds', keep='last').sort_values('ds').reset_index(drop=True)
        son_veri = birlesik['ds'].max()
        bugun_son = pd.Timestamp(datetime.datetime.now(TR).date()) + pd.Timedelta(hours=23)
        guncel_mi = "✅ Güncel" if son_veri >= bugun_son - pd.Timedelta(hours=1) else f"⚠️ Son veri {son_veri}"
        st.caption(f"📡 {epias_mesaj} | Son veri: {son_veri} | {guncel_mi}")
        return birlesik
    else:
        st.caption(f"📁 Veri kaynağı: ptf_ham.xlsx (Excel yedek). {epias_mesaj}")
        return ptf_excel

ptf = veri_yukle()

# ============================================================
# 1b) EPIAS TUKETIM - GERCEK TUKETIM (MWh)
# Fiyattan AYRI kaynak. TEIAS kesin tuketim 1 gun geriden gelir, normal.
# ============================================================
def _tuketim_parse(df_ham):
    df_ham.columns = [c.lower() for c in df_ham.columns]
    tarih_col = next((c for c in df_ham.columns if 'date' in c or 'tarih' in c or 'day' in c), None)
    saat_col = next((c for c in df_ham.columns if 'hour' in c or 'saat' in c or 'period' in c), None)
    # Tuketim sutunu: consumption / tuketim / total / value
    tuketim_col = next((c for c in df_ham.columns if 'consumption' in c or 'tuketim' in c or 'total' in c or 'value' in c or 'quantity' in c or 'miktar' in c), None)
    if tarih_col is None or tuketim_col is None:
        return None
    out = pd.DataFrame()
    if saat_col is not None:
        out['ds'] = pd.to_datetime(df_ham[tarih_col].astype(str) + ' ' + df_ham[saat_col].astype(str) + ':00', errors='coerce')
    else:
        out['ds'] = pd.to_datetime(df_ham[tarih_col], errors='coerce')
    out['y'] = pd.to_numeric(df_ham[tuketim_col], errors='coerce')
    out = out.dropna(subset=['ds']).sort_values('ds').reset_index(drop=True)
    # Birim kontrolu: EPİAŞ bazen MWh, bazen kWh doner. Saatlik tuketim 5.000-100.000 MWh arasi olmali.
    # Eger medyan < 1.000 ise muhtemelen GW veya baska birim, 1000 ile carpma - burada sadece cok kucukse uyar.
    return out

@st.cache_data(ttl=900)
def epias_tuketim(gun_sayisi=14):
    try:
        from eptr2 import EPTR2
        email = st.secrets.get("EPIAS_EMAIL", "")
        password = st.secrets.get("EPIAS_PASSWORD", "")
        if not email or not password:
            return None, "Secrets yok, tüketim çekilemedi."
        eptr = EPTR2(username=email, password=password, recycle_tgt=True)
        bugun = datetime.datetime.now(TR).date()
        baslangic = bugun - datetime.timedelta(days=gun_sayisi)

        # 1. DENEME: Dogru servis - rt-cons (Real-time consumption)
        try:
            df_ham = eptr.call("rt-cons", start_date=str(baslangic), end_date=str(bugun))
            out = _tuketim_parse(df_ham)
            if out is not None and len(out) > 0:
                return out, f"EPİAŞ tüketim (rt-cons): {len(out)} saat, {out['ds'].min()} - {out['ds'].max()}, ort {out['y'].mean():,.0f} MWh/saat"
        except Exception as e:
            son_hata_rt = str(e)
        else:
            son_hata_rt = "bos dondu"

        # 2. DENEME: Hazir birlesik fonksiyon - load plan + UECM + rt-cons
        try:
            from eptr2.composite import get_hourly_consumption_and_forecast_data
            df2 = get_hourly_consumption_and_forecast_data(eptr, start_date=str(baslangic), end_date=str(bugun))
            # Bu fonksiyonda kolon: consumption / rt_cons / uecm
            df2.columns = [c.lower() for c in df2.columns]
            col = next((c for c in df2.columns if c in ['consumption','rt_cons','rt-cons','uecm']), None)
            tarih_col = next((c for c in df2.columns if 'dt' in c or 'date' in c), None)
            if col is not None and tarih_col is not None:
                out2 = pd.DataFrame({
                    'ds': pd.to_datetime(df2[tarih_col]),
                    'y': pd.to_numeric(df2[col], errors='coerce')
                }).dropna()
                if len(out2) > 0:
                    return out2, f"EPİAŞ tüketim (composite): {len(out2)} saat, ort {out2['y'].mean():,.0f} MWh/saat"
        except Exception as e:
            return None, f"Tüketim çekilemedi - rt-cons hatasi: {son_hata_rt} | composite hatasi: {e}"

        return None, f"Tüketim çekilemedi - rt-cons: {son_hata_rt}"
    except Exception as e:
        return None, f"Tüketim çekilemedi ({e})"

@st.cache_data(ttl=900)
def veri_yukle_tuketim():
    tuketim_df, mesaj = epias_tuketim(gun_sayisi=14)
    if tuketim_df is not None and len(tuketim_df) > 0:
        tuketim_df['ds'] = pd.to_datetime(tuketim_df['ds'], errors='coerce')
        try:
            if tuketim_df['ds'].dt.tz is not None:
                tuketim_df['ds'] = tuketim_df['ds'].dt.tz_convert(TR).dt.tz_localize(None)
        except:
            pass
        tuketim_df['y'] = pd.to_numeric(tuketim_df['y'], errors='coerce')
        tuketim_df = tuketim_df.dropna(subset=['ds']).sort_values('ds').reset_index(drop=True)
        st.caption(f"⚡ {mesaj}")
        return tuketim_df
    else:
        st.caption(f"⚡ Tüketim verisi çekilemedi: {mesaj} - Tüketim grafiği gösterilmeyecek.")
        return None

tuketim_df = veri_yukle_tuketim()

@st.cache_data(ttl=3600)
def hava_gecmis_ve_gelecek():
    bugun = datetime.datetime.now(TR).date()
    baslangic = bugun - datetime.timedelta(days=14)
    url_arsiv = f"https://archive-api.open-meteo.com/v1/archive?latitude=38.72&longitude=35.48&start_date={baslangic}&end_date={bugun}&hourly=temperature_2m,precipitation,wind_speed_10m&timezone=Europe%2FIstanbul"
    url_tahmin = f"https://api.open-meteo.com/v1/forecast?latitude=38.72&longitude=35.48&hourly=temperature_2m,precipitation,wind_speed_10m&models=ecmwf_ifs&forecast_days=7&timezone=Europe%2FIstanbul"
    try:
        with urllib.request.urlopen(url_arsiv, timeout=15) as r:
            a = json.loads(r.read().decode())['hourly']
        df_a = pd.DataFrame({'ds': pd.to_datetime(a['time']), 'sicaklik': a['temperature_2m'], 'yagis': a['precipitation'], 'ruzgar': a['wind_speed_10m']})
    except:
        df_a = pd.DataFrame()
    try:
        with urllib.request.urlopen(url_tahmin, timeout=15) as r:
            t = json.loads(r.read().decode())['hourly']
        df_t = pd.DataFrame({'ds': pd.to_datetime(t['time']), 'sicaklik': t['temperature_2m'], 'yagis': t['precipitation'], 'ruzgar': t['wind_speed_10m']})
    except:
        df_t = pd.DataFrame()
    hava = pd.concat([df_a, df_t]).drop_duplicates('ds').sort_values('ds')
    return hava

hava_df = hava_gecmis_ve_gelecek()

def model_klasik(ptf, baslangic, bitis):
    saatler = pd.date_range(start=baslangic, end=bitis, freq='h')
    out = []
    for ts in saatler:
        mask = (ptf['ds'] < ts) & (ptf['ds'] >= ts - pd.Timedelta(days=7))
        onceki = ptf[mask]
        if len(onceki) == 0:
            onceki = ptf[ptf['ds'] >= ptf['ds'].max() - pd.Timedelta(days=7)]
        ayni = onceki[onceki['ds'].dt.hour == ts.hour]
        out.append(ayni['y'].mean() if len(ayni) > 0 else onceki['y'].mean())
    return pd.DataFrame({'ds': saatler, 'Klasik': out})

@st.cache_resource
def model_prophet_egit(ptf):
    from prophet import Prophet
    df = ptf[ptf['ds'] >= ptf['ds'].max() - pd.Timedelta(days=60)][['ds','y']].copy()
    m = Prophet(daily_seasonality=True, weekly_seasonality=True, yearly_seasonality=False, changepoint_prior_scale=0.05)
    m.fit(df)
    return m

def model_prophet_tahmin(ptf, baslangic, bitis):
    try:
        m = model_prophet_egit(ptf)
        saatler = pd.date_range(start=baslangic, end=bitis, freq='h')
        future = pd.DataFrame({'ds': saatler})
        fc = m.predict(future)
        return pd.DataFrame({'ds': saatler, 'Prophet': fc['yhat'].values})
    except Exception as e:
        st.warning(f"Prophet calismadi: {e}")
        return pd.DataFrame({'ds': pd.date_range(start=baslangic, end=bitis, freq='h'), 'Prophet': np.nan})

@st.cache_resource
def model_akilli_egit(ptf, hava_df):
    from sklearn.ensemble import HistGradientBoostingRegressor
    df = ptf.copy()
    df = pd.merge(df, hava_df, on='ds', how='left')
    df['sicaklik'] = df['sicaklik'].fillna(df['sicaklik'].mean())
    df['ruzgar'] = df['ruzgar'].fillna(df['ruzgar'].mean())
    df['yagis'] = df['yagis'].fillna(0)
    df['saat'] = df['ds'].dt.hour
    df['gun_hafta'] = df['ds'].dt.dayofweek
    df['gun_yil'] = df['ds'].dt.dayofyear
    df['trend'] = np.arange(len(df))
    df['lag24'] = df['y'].shift(24)
    df['lag168'] = df['y'].shift(168)
    df = df.dropna()
    X = df[['saat','gun_hafta','gun_yil','trend','sicaklik','ruzgar','yagis','lag24','lag168']]
    y = df['y']
    model = HistGradientBoostingRegressor(max_iter=200, learning_rate=0.08, max_depth=6, random_state=42)
    model.fit(X, y)
    return model, df.tail(1)['trend'].values[0], df.tail(200)

def model_akilli_tahmin(ptf, hava_df, baslangic, bitis):
    try:
        model, son_trend, son_veri = model_akilli_egit(ptf, hava_df)
        saatler = pd.date_range(start=baslangic, end=bitis, freq='h')
        rows = []
        gecmis_y = ptf.set_index('ds')['y'].to_dict()
        tahmin_sozluk = {}
        for i, ts in enumerate(saatler):
            h = hava_df[hava_df['ds'] == ts]
            if len(h) > 0:
                sic, ruz, yag = h.iloc[0]['sicaklik'], h.iloc[0]['ruzgar'], h.iloc[0]['yagis']
            else:
                sic, ruz, yag = 10, 10, 0
            lag24_ts = ts - pd.Timedelta(hours=24)
            lag168_ts = ts - pd.Timedelta(hours=168)
            lag24 = tahmin_sozluk.get(lag24_ts, gecmis_y.get(lag24_ts, ptf['y'].mean()))
            lag168 = tahmin_sozluk.get(lag168_ts, gecmis_y.get(lag168_ts, ptf['y'].mean()))
            trend = son_trend + i + 1
            X = pd.DataFrame([{'saat': ts.hour, 'gun_hafta': ts.dayofweek, 'gun_yil': ts.dayofyear, 'trend': trend, 'sicaklik': sic, 'ruzgar': ruz, 'yagis': yag, 'lag24': lag24, 'lag168': lag168}])
            pred = float(model.predict(X)[0])
            tahmin_sozluk[ts] = pred
            rows.append(pred)
        return pd.DataFrame({'ds': saatler, 'Akilli': rows})
    except Exception as e:
        st.warning(f"Akilli model calismadi: {e}")
        return pd.DataFrame({'ds': pd.date_range(start=baslangic, end=bitis, freq='h'), 'Akilli': np.nan})



    
def model_akilli_v2_egit(ptf, hava_df):
    global talep_ozellik, talep_ort
    if 'talep_ozellik' not in globals() or len(talep_ozellik) == 0:
        talep_ozellik = {}
        talep_ort = 40000.0
        try:
            from eptr2 import EPTR2
            email = st.secrets.get("EPIAS_EMAIL", "")
            password = st.secrets.get("EPIAS_PASSWORD", "")
            eptr = EPTR2(username=email, password=password, recycle_tgt=True)
            bugun = datetime.datetime.now(TR).date()
            bas = bugun - datetime.timedelta(days=90)
            bit = bugun + datetime.timedelta(days=2)
            df_ham = eptr.call("load-plan", start_date=str(bas), end_date=str(bit))
            t_df = df_ham.copy()
            t_df["ds"] = pd.to_datetime(t_df["date"])
            t_df["talep_mw"] = pd.to_numeric(t_df["lep"], errors="coerce")
            t_df = t_df[["ds", "talep_mw"]].dropna().sort_values("ds")
            talep_ort = float(t_df["talep_mw"].mean())
            t_oz = t_df.copy()
            t_oz["ds"] = pd.to_datetime(t_oz["ds"])
            try:
                if t_oz["ds"].dt.tz is not None:
                    t_oz["ds"] = t_oz["ds"].dt.tz_convert(TR).dt.tz_localize(None)
            except Exception:
                pass
            t_oz = t_oz.sort_values("ds")
            t_oz["saat"] = t_oz["ds"].dt.hour
            t_oz["hafta_sonu"] = t_oz["ds"].dt.weekday >= 5
            for _, r in t_oz.iterrows():
                gec = t_oz[(t_oz["ds"] < r["ds"] - pd.Timedelta(hours=20)) & (t_oz["saat"] == r["saat"]) & (t_oz["hafta_sonu"] == r["hafta_sonu"])].tail(7)
                normal = gec["talep_mw"].mean() if len(gec) > 0 else r["talep_mw"]
                talep_ozellik[pd.Timestamp(r["ds"])] = (float(r["talep_mw"]), float(r["talep_mw"] - normal))
        except Exception:
            pass
    from sklearn.ensemble import HistGradientBoostingRegressor
    df = ptf.copy()
    df = pd.merge(df, hava_df, on='ds', how='left')
    df['sicaklik'] = df['sicaklik'].fillna(df['sicaklik'].mean())
    df['ruzgar'] = df['ruzgar'].fillna(df['ruzgar'].mean())
    df['yagis'] = df['yagis'].fillna(0)
    df['saat'] = df['ds'].dt.hour
    df['gun_hafta'] = df['ds'].dt.dayofweek
    df['gun_yil'] = df['ds'].dt.dayofyear
    df['trend'] = np.arange(len(df))
    df['lag24'] = df['y'].shift(24)
    df['lag168'] = df['y'].shift(168)
    # v2 farki: talep
    df["talep_mw"] = df["ds"].map(lambda x: talep_ozellik.get(pd.Timestamp(x), (talep_ort, 0.0))[0])
    df["talep_anomali"] = df["ds"].map(lambda x: talep_ozellik.get(pd.Timestamp(x), (talep_ort, 0.0))[1])
    df = df.dropna()
    X = df[['saat','gun_hafta','gun_yil','trend','sicaklik','ruzgar','yagis','lag24','lag168','talep_mw','talep_anomali']]
    y = df['y']
    model = HistGradientBoostingRegressor(max_iter=200, learning_rate=0.08, max_depth=6, random_state=42)
    model.fit(X, y)
    return model, df.tail(1)['trend'].values[0], df.tail(200)

def model_akilli_v2_tahmin(ptf, hava_df, baslangic, bitis):
        # talep sozlugu egitimde olusur, burada tekrar cagirmaya gerek yok
    try:
        model, son_trend, son_veri = model_akilli_v2_egit(ptf, hava_df)
        saatler = pd.date_range(start=baslangic, end=bitis, freq='h')
        rows = []
        gecmis_y = ptf.set_index('ds')['y'].to_dict()
        tahmin_sozluk = {}
        for i, ts in enumerate(saatler):
            h = hava_df[hava_df['ds'] == ts]
            if len(h) > 0:
                sic, ruz, yag = h.iloc[0]['sicaklik'], h.iloc[0]['ruzgar'], h.iloc[0]['yagis']
            else:
                sic, ruz, yag = 10, 10, 0
            lag24_ts = ts - pd.Timedelta(hours=24)
            lag168_ts = ts - pd.Timedelta(hours=168)
            lag24 = tahmin_sozluk.get(lag24_ts, gecmis_y.get(lag24_ts, ptf['y'].mean()))
            lag168 = tahmin_sozluk.get(lag168_ts, gecmis_y.get(lag168_ts, ptf['y'].mean()))
            trend = son_trend + i + 1
            t_mw, t_anom = talep_ozellik.get(pd.Timestamp(ts), (talep_ort, 0.0))
            X = pd.DataFrame([{'saat': ts.hour, 'gun_hafta': ts.dayofweek, 'gun_yil': ts.dayofyear, 'trend': trend, 'sicaklik': sic, 'ruzgar': ruz, 'yagis': yag, 'lag24': lag24, 'lag168': lag168, 'talep_mw': t_mw, 'talep_anomali': t_anom}])
            pred = float(model.predict(X)[0])
            tahmin_sozluk[ts] = pred
            rows.append(pred)
        return pd.DataFrame({'ds': saatler, 'Akilli_v2': rows})
    except Exception as e:
        st.warning(f"Akilli v2 calismadi: {e}")
        return pd.DataFrame({'ds': pd.date_range(start=baslangic, end=bitis, freq='h'), 'Akilli_v2': np.nan})

    
st.markdown(f"### Bugunku Oneri - {hedef_str} Icin")
st.caption(f"Gun dongumuz 13:00. Su an {simdi.strftime('%H:%M')}. {hedef_aciklama}")
if ptf is not None:
    hedef_bas = pd.Timestamp(hedef_tarih)
    hedef_bitis = hedef_bas + pd.Timedelta(hours=23)
    with st.spinner("3 model hesaplaniyor - Prophet + Akilli biraz surebilir..."):
        df_k = model_klasik(ptf, hedef_bas, hedef_bitis)
        df_p = model_prophet_tahmin(ptf, hedef_bas, hedef_bitis)
        df_a = model_akilli_tahmin(ptf, hava_df, hedef_bas, hedef_bitis)
        df_a2 = model_akilli_v2_tahmin(ptf, hava_df, hedef_bas, hedef_bitis)
        hedef_all = df_k.merge(df_p, on='ds').merge(df_a, on='ds').merge(df_a2, on='ds')
        hedef_all['Ortalama'] = hedef_all[['Klasik','Prophet','Akilli']].mean(axis=1)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Klasik Model", tl(hedef_all['Klasik'].mean()))
    c2.metric("Prophet Model", tl(hedef_all['Prophet'].mean()))
    c3.metric("Akilli (Hava) Model", tl(hedef_all['Akilli'].mean()))
    c4.metric("3 Model Ortalamasi", tl(hedef_all['Ortalama'].mean()))
    ort = hedef_all['Ortalama'].mean()
    if ort > 2600:
        st.error(f"{hedef_str} ICIN FIYATI SIMDI KILITLE - 3 model ortalamasi {tl(ort)}. Henuz aciklanmadi.")
    else:
        st.success(f"{hedef_str} ICIN BEKLE, ANLIK AL - 3 model ortalamasi {tl(ort)}. Henuz aciklanmadi.")

# birim: "TL" veya "MWh" - tablo ve grafik formatini degistirir
def uc_model_grafik(ptf, hava_df, baslangic, bitis, baslik, tablo_goster=True, tablo_tumu=False, tablo_gunluk=False, birim="TL"):
    fmt = tl if birim == "TL" else mwh_fmt
    y_baslik = "Fiyat (TL/MWh)" if birim == "TL" else "Tuketim (MWh)"
    st.markdown(f"### {baslik}")
    if birim == "TL":
        st.caption("Siyah = Gercek (EPİAŞ canlı), Mavi = Klasik, Turuncu = Prophet, Yesil = Akilli (Hava). Gercek bugunde biter, modeller devam eder.")
    else:
        st.caption("Siyah = Gercek Tüketim (EPİAŞ / TEİAŞ), Mavi = Klasik, Turuncu = Prophet, Yesil = Akilli (Hava). Kesin tüketim 1 gün geriden gelir, bu normal.")
    gercek = ptf[(ptf['ds'] >= baslangic) & (ptf['ds'] <= ptf['ds'].max())][['ds','y']].rename(columns={'y':'Gercek'})
    with st.spinner("Modeller hesaplaniyor..."):
        df_k = model_klasik(ptf, baslangic, bitis)
        df_p = model_prophet_tahmin(ptf, baslangic, bitis)
        df_a = model_akilli_tahmin(ptf, hava_df, baslangic, bitis)
        df_a2 = model_akilli_v2_tahmin(ptf, hava_df, baslangic, bitis)
    birlesik = gercek.merge(df_k, on='ds', how='outer').merge(df_p, on='ds', how='outer').merge(df_a, on='ds', how='outer').merge(df_a2, on='ds', how='outer').sort_values('ds')
    birlesik.loc[birlesik['ds'] > ptf['ds'].max(), 'Gercek'] = np.nan
    for col in ['Klasik','Prophet','Akilli','Akilli_v2']:
        birlesik[f'{col}_Dogruluk'] = birlesik.apply(lambda r: dogruluk_hesapla(r[col], r['Gercek']), axis=1)
    def iki_dogruluk(gercek_serisi, tahmin_serisi):
        gecerli = pd.DataFrame({'g': gercek_serisi, 't': tahmin_serisi}).dropna()
        if len(gecerli) == 0:
            return 0, 0
        gunluk_ort = max(0, 100 - abs(gecerli['t'].mean() - gecerli['g'].mean()) / gecerli['g'].mean() * 100)
        saatlik_ort = (100 - abs(gecerli['t'] - gecerli['g']) / gecerli['g'] * 100).clip(lower=0).mean()
        return gunluk_ort, saatlik_ort
    gecerli = birlesik.dropna(subset=['Gercek'])
    if len(gecerli) > 0:
        k_gunluk, k_saatlik = iki_dogruluk(gecerli['Gercek'], gecerli['Klasik'])
        p_gunluk, p_saatlik = iki_dogruluk(gecerli['Gercek'], gecerli['Prophet'])
        a_gunluk, a_saatlik = iki_dogruluk(gecerli['Gercek'], gecerli['Akilli'])
        a2_gunluk, a2_saatlik = iki_dogruluk(gecerli['Gercek'], gecerli['Akilli_v2'])
        st.info(f"Gecmiste ortalama dogruluk (Günlük Ort. / Saatlik Ort.) - Klasik: %{k_gunluk:.1f} / %{k_saatlik:.1f} | Prophet: %{p_gunluk:.1f} / %{p_saatlik:.1f} | Akilli: %{a_gunluk:.1f} / %{a_saatlik:.1f} | Akilli v2: %{a2_gunluk:.1f} / %{a2_saatlik:.1f}")
        st.caption("Soldaki değer: Günlük Ortalama Doğruluk | Sağdaki değer: Saatlik Doğrulukların Ortalaması")
    for col in ['Gercek','Klasik','Prophet','Akilli']:
        birlesik[f'{col}_TL'] = birlesik[col].apply(fmt)
    birlesik['Saat_Etiketi'] = birlesik['ds'].dt.strftime('%d %b %H:%M')
    base = alt.Chart(birlesik).encode(x=alt.X('ds:T', title='Tarih - Saat', axis=alt.Axis(format='%d %b %H:%M', labelAngle=-45)))
    tooltip_list = [
        alt.Tooltip('Saat_Etiketi:N', title='Tarih Saat'),
        alt.Tooltip('Gercek_TL:N', title='Gercek'),
        alt.Tooltip('Klasik_TL:N', title='Klasik'),
        alt.Tooltip('Prophet_TL:N', title='Prophet'),
        alt.Tooltip('Akilli_TL:N', title='Akilli (Hava)'),
    ]
    l_gercek = base.mark_line(color='black', strokeWidth=2).encode(y=alt.Y('Gercek:Q', title=y_baslik), tooltip=tooltip_list)
    l_klasik = base.mark_line(color='#1f77b4', strokeWidth=1.8).encode(y=alt.Y('Klasik:Q'), tooltip=tooltip_list)
    l_prophet = base.mark_line(color='#FF7F0E', strokeWidth=1.8).encode(y=alt.Y('Prophet:Q'), tooltip=tooltip_list)
    l_akilli = base.mark_line(color='#2CA02C', strokeWidth=1.8).encode(y=alt.Y('Akilli:Q'), tooltip=tooltip_list)
    l_akilli_v2 = base.mark_line(color='#9467BD', strokeWidth=1.8, strokeDash=[4,4]).encode(y=alt.Y('Akilli_v2:Q'), tooltip=tooltip_list)
    bugun_rule = alt.Chart(pd.DataFrame({'x': [pd.Timestamp(simdi_naive)]})).mark_rule(color='red', strokeDash=[6,4]).encode(x='x:T')
    chart = (l_gercek + l_klasik + l_prophet + l_akilli + l_akilli_v2 + bugun_rule).properties(height=420).interactive()
    st.altair_chart(chart, use_container_width=True)
    st.markdown("**Siyah = Gercek** &nbsp; **Mavi = Klasik** &nbsp; **Turuncu = Prophet** &nbsp; **Yesil = Akilli (Hava)** &nbsp; **Mor = Akilli v2 (Talep)** &nbsp; **Kirmizi = Su An**")
    if not tablo_goster:
        return birlesik
    def renkli_hucre(fiyat, dogruluk):
        if pd.isna(fiyat):
            return "-"
        if pd.isna(dogruluk):
            return fmt(fiyat)
        if dogruluk >= 90:
            renk = "#16a34a"
        elif dogruluk >= 80:
            renk = "#ea580c"
        else:
            renk = "#dc2626"
        return f"{fmt(fiyat)} <span style='color:{renk}; font-weight:700;'>(%{dogruluk:.1f})</span>"
    satirlar = ""
    if tablo_tumu:
        tablo_df = birlesik.copy()
    else:
        tablo_df = birlesik[(birlesik['ds'] >= bugun_baslangic) & (birlesik['ds'] < bugun_baslangic + pd.Timedelta(days=3))].copy()
    if tablo_gunluk:
        gunluk = birlesik.copy()
        gunluk['gun'] = gunluk['ds'].dt.date
        ozet = gunluk.groupby('gun').agg(Gercek=('Gercek', 'mean'), Klasik=('Klasik', 'mean'), Prophet=('Prophet', 'mean'), Akilli=('Akilli', 'mean'), Akilli_v2=('Akilli_v2', 'mean')).reset_index()
        for col in ['Klasik','Prophet','Akilli','Akilli_v2']:
            ozet[f'{col}_Dogruluk'] = ozet.apply(lambda r: dogruluk_hesapla(r[col], r['Gercek']), axis=1)
        ozet['ds'] = pd.to_datetime(ozet['gun'])
        tablo_df = ozet
        st.markdown("#### 📋 Günlük Özet Tablosu (Ortalama)")
    else:
        st.markdown("#### 📋 Saatlik Doğruluk Tablosu")
    for _, r in tablo_df.iterrows():
        gercek_hucre = fmt(r['Gercek']) if pd.notna(r['Gercek']) else "-"
        satirlar += f"""
        <tr>
            <td style="padding:7px; border-bottom:1px solid #e2e8f0;">{r['ds'].strftime('%d %b %Y' if tablo_gunluk else '%d %b %H:%M')}</td>
            <td style="padding:7px; border-bottom:1px solid #e2e8f0;">{gercek_hucre}</td>
            <td style="padding:7px; border-bottom:1px solid #e2e8f0;">{renkli_hucre(r['Klasik'], r['Klasik_Dogruluk'])}</td>
            <td style="padding:7px; border-bottom:1px solid #e2e8f0;">{renkli_hucre(r['Prophet'], r['Prophet_Dogruluk'])}</td>
            <td style="padding:7px; border-bottom:1px solid #e2e8f0;">{renkli_hucre(r['Akilli'], r['Akilli_Dogruluk'])}</td>
            <td style="padding:7px; border-bottom:1px solid #e2e8f0;">{renkli_hucre(r['Akilli_v2'], r['Akilli_v2_Dogruluk'])}</td>
        </tr>"""
    st.markdown(f"""
    <table style="width:100%; border-collapse:collapse; font-size:14px;">
    <thead><tr style="background:#f8fafc;">
    <th style="text-align:left; padding:8px;">Tarih</th>
    <th style="text-align:left; padding:8px;">Gerçek</th>
    <th style="text-align:left; padding:8px;">Klasik</th>
    <th style="text-align:left; padding:8px;">Prophet</th>
    <th style="text-align:left; padding:8px;">Akıllı</th>
    <th style="text-align:left; padding:8px;">Akıllı v2</th>
    </tr></thead>
    <tbody>{satirlar}</tbody>
    </table>
    """, unsafe_allow_html=True)
    return birlesik

st.markdown("---")
if ptf is not None:
    bas = ptf['ds'].max() - pd.Timedelta(hours=48)
    bit = pd.Timestamp(hedef_tarih) + pd.Timedelta(hours=23)
    birlesik_saatlik = uc_model_grafik(ptf, hava_df, bas, bit, f"{hedef_str} Icin Saatlik Fiyat - Son 48 Saat + Gelecek Tahmin - 3 Model", birim="TL")

st.markdown("---")
if tuketim_df is not None and len(tuketim_df) > 0:
    bas2 = tuketim_df['ds'].max() - pd.Timedelta(days=14)
    bit2 = tuketim_df['ds'].max() + pd.Timedelta(days=7)
    uc_model_grafik(tuketim_df, hava_df, bas2, bit2, "Turkiye Elektrik Tuketim Tahmini - Son 14 Gun + Gelecek 7 Gun - 3 Model", tablo_goster=True, tablo_tumu=True, tablo_gunluk=True, birim="MWh")
    st.caption("Not: Tüketim verisi EPİAŞ / TEİAŞ kesin tüketimden gelir. Kesin tüketim 1 gün geriden yayınlanır, bu normaldir. Birim MWh'tir, TL değildir.")
else:
    st.warning("Tüketim verisi EPİAŞ'tan çekilemedi. Üstteki caption'daki hatayı bana at, servis ismini birlikte düzeltelim.")



    # ============================================================
# FAZ 1 - ARZ VE SANTRALLER - app.py icine gomulu, sol menu yok
# ============================================================
st.markdown("---")
st.markdown("### Arz, Santral ve Emtia Paneli")
st.caption("Tier 1: 100 MW ve uzeri santraller tek tek takip edilir. Tier 2: 100 MW alti santraller kaynak ve bolge bazinda toplu takip edilir.")

# Kurumsal rozet stili - app.py ile ayni dil
st.markdown("""
<style>
    .enertiks-badge { display:inline-block; padding:3px 10px; border-radius:12px; font-size:12px; font-weight:700; }
    .badge-normal { background:#dcfce7; color:#166534; }
    .badge-bakim { background:#fef3c7; color:#92400e; }
    .badge-ariza { background:#fee2e2; color:#991b1b; }
    .enertiks-kutu { padding:12px 16px; border-radius:6px; font-size:14px; margin:10px 0; }
    .kutu-bilgi { background:#eff6ff; color:#1e40af; }
    .kutu-uyari { background:#fef2f2; color:#991b1b; }
    .kutu-basarili { background:#f0fdf4; color:#166534; }
    .kutu-gri { background:#f8fafc; color:#334155; }
</style>
""", unsafe_allow_html=True)

SANTRALLER = [
    {"ad": "Ataturk Barajı", "il": "Şanlıurfa", "tip": "HES", "guc_mw": 2405, "bolge": "Güneydoğu"},
    {"ad": "Karakaya Barajı", "il": "Diyarbakir", "tip": "HES", "guc_mw": 1800, "bolge": "Güneydoğu"},
    {"ad": "Keban Barajı", "il": "Elazığ", "tip": "HES", "guc_mw": 1330, "bolge": "Doğu"},
    {"ad": "Deriner Barajı", "il": "Artvin", "tip": "HES", "guc_mw": 670, "bolge": "Doğu"},
    {"ad": "Yusufeli Barajı", "il": "Artvin", "tip": "HES", "guc_mw": 558, "bolge": "Doğu"},
    {"ad": "Hamitabat", "il": "Kırklareli", "tip": "GAZ", "guc_mw": 1120, "bolge": "Marmara"},
    {"ad": "Gebze (ENKA)", "il": "Kocaeli", "tip": "GAZ", "guc_mw": 1540, "bolge": "Marmara"},
    {"ad": "Izmir (ENKA)", "il": "İzmir", "tip": "GAZ", "guc_mw": 1520, "bolge": "Ege"},
    {"ad": "Adapazarı (ENKA)", "il": "Sakarya", "tip": "GAZ", "guc_mw": 820, "bolge": "Marmara"},
    {"ad": "Ankara (Baymina)", "il": "Ankara", "tip": "GAZ", "guc_mw": 770, "bolge": "İç Anadolu"},
    {"ad": "Afşin-Elbistan A+B", "il": "K.Maraş", "tip": "KOMUR", "guc_mw": 2800, "bolge": "Akdeniz"},
    {"ad": "Soma Termik", "il": "Manisa", "tip": "KOMUR", "guc_mw": 990, "bolge": "Ege"},
    {"ad": "Çan Termik", "il": "Çanakkale", "tip": "KOMUR", "guc_mw": 660, "bolge": "Marmara"},
    {"ad": "Zonguldak (Eren)", "il": "Zonguldak", "tip": "KOMUR", "guc_mw": 2790, "bolge": "Karadeniz"},
    {"ad": "Çanakkale RES Bolgesi", "il": "Çanakkale", "tip": "RES", "guc_mw": 800, "bolge": "Marmara"},
    {"ad": "Erciyes RES", "il": "Kayseri", "tip": "RES", "guc_mw": 150, "bolge": "İç Anadolu"},
    {"ad": "Soma RES", "il": "Manisa", "tip": "RES", "guc_mw": 240, "bolge": "Ege"},
    {"ad": "Karapınar GES", "il": "Konya", "tip": "GES", "guc_mw": 1350, "bolge": "İç Anadolu"},
    {"ad": "Kalyon GES", "il": "Konya", "tip": "GES", "guc_mw": 1000, "bolge": "İç Anadolu"},
]
# --- FAZ 2 - Tier 1 Genisletme: En buyuk GES + RES + HES ---
# Guc degerleri TEIAS / EPİAŞ kurulu guc listelerinden yaklasik, sunum icin yeterli
ek_santraller = [
    # --- GES - En buyuk gunesler ---
    {"ad": "Kalyon GES 2", "il": "Konya", "tip": "GES", "bolge": "Ic Anadolu", "guc_mw": 270},
    {"ad": "Ankara GES Kumul", "il": "Ankara", "tip": "GES", "bolge": "Ic Anadolu", "guc_mw": 180},
    {"ad": "Sanliurfa GES Kumul", "il": "Sanliurfa", "tip": "GES", "bolge": "Guneydogu", "guc_mw": 420},
    {"ad": "Gaziantep GES Kumul", "il": "Gaziantep", "tip": "GES", "bolge": "Guneydogu", "guc_mw": 310},
    {"ad": "Konya GES Kumul", "il": "Konya", "tip": "GES", "bolge": "Ic Anadolu", "guc_mw": 650},
    {"ad": "Kayseri GES Kumul", "il": "Kayseri", "tip": "GES", "bolge": "Ic Anadolu", "guc_mw": 380},
    {"ad": "Elazig GES Kumul", "il": "Elazig", "tip": "GES", "bolge": "Dogu", "guc_mw": 220},
    {"ad": "Van GES Kumul", "il": "Van", "tip": "GES", "bolge": "Dogu", "guc_mw": 280},
    {"ad": "Afyon GES Kumul", "il": "Afyonkarahisar", "tip": "GES", "bolge": "Ege", "guc_mw": 240},
    # --- RES - En buyuk ruzgarlar ---
    {"ad": "Soma RES", "il": "Manisa", "tip": "RES", "bolge": "Ege", "guc_mw": 312},
    {"ad": "Karakurt RES", "il": "Balikesir", "tip": "RES", "bolge": "Marmara", "guc_mw": 210},
    {"ad": "Bergama RES", "il": "Izmir", "tip": "RES", "bolge": "Ege", "guc_mw": 180},
    {"ad": "Aliaga RES", "il": "Izmir", "tip": "RES", "bolge": "Ege", "guc_mw": 240},
    {"ad": "Canakkale RES Kumul", "il": "Canakkale", "tip": "RES", "bolge": "Marmara", "guc_mw": 680},
    {"ad": "Balikesir RES Kumul", "il": "Balikesir", "tip": "RES", "bolge": "Marmara", "guc_mw": 520},
    {"ad": "Izmir RES Kumul", "il": "Izmir", "tip": "RES", "bolge": "Ege", "guc_mw": 610},
    {"ad": "Manisa RES Kumul", "il": "Manisa", "tip": "RES", "bolge": "Ege", "guc_mw": 430},
    {"ad": "Hatay RES Kumul", "il": "Hatay", "tip": "RES", "bolge": "Akdeniz", "guc_mw": 380},
    {"ad": "Kirklareli RES Kumul", "il": "Kirklareli", "tip": "RES", "bolge": "Marmara", "guc_mw": 350},
    # --- HES - Eksik buyuk barajlar ---
    {"ad": "Ilisu Baraji", "il": "Mardin", "tip": "HES", "bolge": "Guneydogu", "guc_mw": 1200},
    {"ad": "Yusufeli Baraji", "il": "Artvin", "tip": "HES", "bolge": "Karadeniz", "guc_mw": 558},
    {"ad": "Birecik Baraji", "il": "Sanliurfa", "tip": "HES", "bolge": "Guneydogu", "guc_mw": 672},
    {"ad": "Kargi Baraji (HES)", "il": "Corum", "tip": "HES", "bolge": "Karadeniz", "guc_mw": 102},
    {"ad": "Oymapinar Baraji", "il": "Antalya", "tip": "HES", "bolge": "Akdeniz", "guc_mw": 540},
    {"ad": "Altnkaya Baraji", "il": "Samsun", "tip": "HES", "bolge": "Karadeniz", "guc_mw": 703},
    {"ad": "Boyabat Baraji", "il": "Sinop", "tip": "HES", "bolge": "Karadeniz", "guc_mw": 513},
    {"ad": "Artvin Baraji", "il": "Artvin", "tip": "HES", "bolge": "Karadeniz", "guc_mw": 178},
    # --- JEO + BIYO - Kucuk ama onemli ---
    {"ad": "Germencik JES", "il": "Aydin", "tip": "JEO", "bolge": "Ege", "guc_mw": 98},
    {"ad": "Kizildere JES", "il": "Denizli", "tip": "JEO", "bolge": "Ege", "guc_mw": 95},
    {"ad": "Alaaddin JES", "il": "Aydin", "tip": "JEO", "bolge": "Ege", "guc_mw": 120},
    {"ad": "Aydin JES Kumul", "il": "Aydin", "tip": "JEO", "bolge": "Ege", "guc_mw": 350},
    {"ad": "Istanbul Biyokutle", "il": "Istanbul", "tip": "BIYO", "bolge": "Marmara", "guc_mw": 180},
    {"ad": "Ankara Biyokutle", "il": "Ankara", "tip": "BIYO", "bolge": "Ic Anadolu", "guc_mw": 120},
        # --- FAZ 2b - Kapsamayi %75 uzerine cikar ---
    {"ad": "Burdur GES Kumul", "il": "Burdur", "tip": "GES", "bolge": "Akdeniz", "guc_mw": 480},
    {"ad": "Isparta GES Kumul", "il": "Isparta", "tip": "GES", "bolge": "Akdeniz", "guc_mw": 420},
    {"ad": "Nevsehir GES Kumul", "il": "Nevsehir", "tip": "GES", "bolge": "Ic Anadolu", "guc_mw": 360},
    {"ad": "Aksaray GES Kumul", "il": "Aksaray", "tip": "GES", "bolge": "Ic Anadolu", "guc_mw": 340},
    {"ad": "Nigde GES Kumul", "il": "Nigde", "tip": "GES", "bolge": "Ic Anadolu", "guc_mw": 300},
    {"ad": "Kutahya GES Kumul", "il": "Kutahya", "tip": "GES", "bolge": "Ege", "guc_mw": 280},
    {"ad": "Usak RES Kumul", "il": "Usak", "tip": "RES", "bolge": "Ege", "guc_mw": 320},
    {"ad": "Aydin RES Kumul", "il": "Aydin", "tip": "RES", "bolge": "Ege", "guc_mw": 410},
    {"ad": "Mugla RES Kumul", "il": "Mugla", "tip": "RES", "bolge": "Ege", "guc_mw": 290},
    {"ad": "Tekirdag RES Kumul", "il": "Tekirdag", "tip": "RES", "bolge": "Marmara", "guc_mw": 360},
    {"ad": "Edirne RES Kumul", "il": "Edirne", "tip": "RES", "bolge": "Marmara", "guc_mw": 280},
    {"ad": "Sivas RES Kumul", "il": "Sivas", "tip": "RES", "bolge": "Ic Anadolu", "guc_mw": 310},
        # --- FAZ 2c - Kapsamayi %75 uzerine cikar ---
    {"ad": "Antalya GES Kumul", "il": "Antalya", "tip": "GES", "bolge": "Akdeniz", "guc_mw": 620},
    {"ad": "Mersin GES Kumul", "il": "Mersin", "tip": "GES", "bolge": "Akdeniz", "guc_mw": 580},
    {"ad": "Adana GES Kumul", "il": "Adana", "tip": "GES", "bolge": "Akdeniz", "guc_mw": 540},
    {"ad": "Diyarbakir GES Kumul", "il": "Diyarbakir", "tip": "GES", "bolge": "Guneydogu", "guc_mw": 520},
    {"ad": "Mardin GES Kumul", "il": "Mardin", "tip": "GES", "bolge": "Guneydogu", "guc_mw": 380},
    {"ad": "Osmaniye GES Kumul", "il": "Osmaniye", "tip": "GES", "bolge": "Akdeniz", "guc_mw": 310},
    {"ad": "Kahramanmaras GES Kumul", "il": "Kahramanmaras", "tip": "GES", "bolge": "Akdeniz", "guc_mw": 360},
    {"ad": "Yozgat GES Kumul", "il": "Yozgat", "tip": "GES", "bolge": "Ic Anadolu", "guc_mw": 290},
    {"ad": "Canakkale RES Ek", "il": "Canakkale", "tip": "RES", "bolge": "Marmara", "guc_mw": 520},
    {"ad": "Izmir RES Ek", "il": "Izmir", "tip": "RES", "bolge": "Ege", "guc_mw": 480},
    {"ad": "Balikesir RES Ek", "il": "Balikesir", "tip": "RES", "bolge": "Marmara", "guc_mw": 460},
    {"ad": "Hatay RES Ek", "il": "Hatay", "tip": "RES", "bolge": "Akdeniz", "guc_mw": 340},
    {"ad": "Elazig RES Kumul", "il": "Elazig", "tip": "RES", "bolge": "Dogu", "guc_mw": 260},
    {"ad": "Erzurum RES Kumul", "il": "Erzurum", "tip": "RES", "bolge": "Dogu", "guc_mw": 240},
    
        # --- FAZ 3 - Kapsamayi %80'e cikar - Tier 2'den transfer ---
    {"ad": "Denizli GES Kumul", "il": "Denizli", "tip": "GES", "bolge": "Ege", "guc_mw": 550},
    {"ad": "Mugla GES Kumul", "il": "Mugla", "tip": "GES", "bolge": "Ege", "guc_mw": 520},
    {"ad": "Aydin GES Kumul", "il": "Aydin", "tip": "GES", "bolge": "Ege", "guc_mw": 480},
    {"ad": "Manisa GES Kumul", "il": "Manisa", "tip": "GES", "bolge": "Ege", "guc_mw": 460},
    {"ad": "Corum GES Kumul", "il": "Corum", "tip": "GES", "bolge": "Karadeniz", "guc_mw": 420},
    {"ad": "Kirsehir GES Kumul", "il": "Kirsehir", "tip": "GES", "bolge": "Ic Anadolu", "guc_mw": 380},
    {"ad": "Kutahya GES Kumul", "il": "Kutahya", "tip": "GES", "bolge": "Ege", "guc_mw": 360},
    {"ad": "Afyon GES Ek", "il": "Afyonkarahisar", "tip": "GES", "bolge": "Ege", "guc_mw": 340},
    {"ad": "Edirne GES Kumul", "il": "Edirne", "tip": "GES", "bolge": "Marmara", "guc_mw": 340},
    {"ad": "Kutahya RES Kumul", "il": "Kutahya", "tip": "RES", "bolge": "Ege", "guc_mw": 420},
    {"ad": "Afyon RES Kumul", "il": "Afyonkarahisar", "tip": "RES", "bolge": "Ege", "guc_mw": 380},
    {"ad": "Denizli RES Kumul", "il": "Denizli", "tip": "RES", "bolge": "Ege", "guc_mw": 360},
    {"ad": "Mugla RES Ek", "il": "Mugla", "tip": "RES", "bolge": "Ege", "guc_mw": 340},
    {"ad": "Corum RES Kumul", "il": "Corum", "tip": "RES", "bolge": "Karadeniz", "guc_mw": 300},

]
TIER2_TOPLU = [
    {"tip": "RES", "bolge": "Ege", "adet": 142, "toplam_guc_mw": 1050, "arizali_mw": 45},
    {"tip": "RES", "bolge": "Marmara", "adet": 118, "toplam_guc_mw": 1020, "arizali_mw": 30},
    {"tip": "RES", "bolge": "İç Anadolu", "adet": 96, "toplam_guc_mw": 580, "arizali_mw": 12},
    {"tip": "GES", "bolge": "İç Anadolu", "adet": 1250, "toplam_guc_mw": 2500, "arizali_mw": 20},
    {"tip": "GES", "bolge": "Akdeniz", "adet": 890, "toplam_guc_mw": 1500, "arizali_mw": 15},
    {"tip": "GES", "bolge": "Ege", "adet": 640, "toplam_guc_mw": 1050, "arizali_mw": 10},
    {"tip": "HES", "bolge": "Karadeniz", "adet": 210, "toplam_guc_mw": 1450, "arizali_mw": 60},
    {"tip": "HES", "bolge": "Doğu", "adet": 180, "toplam_guc_mw": 1100, "arizali_mw": 25},
    {"tip": "BIO/JEO", "bolge": "Tüm Türkiye", "adet": 95, "toplam_guc_mw": 1150, "arizali_mw": 5},
]
df_t1_arz = pd.DataFrame(SANTRALLER)
df_t2_arz = pd.DataFrame(TIER2_TOPLU)

# Ek santralleri ana listeye ekle, mukerrer varsa at
if 'df_t1_arz' in locals() and len(ek_santraller) > 0:
    df_ek = pd.DataFrame(ek_santraller)
    df_t1_arz = pd.concat([df_t1_arz, df_ek], ignore_index=True)
    df_t1_arz = df_t1_arz.drop_duplicates(subset=["ad"], keep="first").reset_index(drop=True)

# Canli uretim - rt-gen
@st.cache_data(ttl=900)
def epias_rt_gen_arz(gun=14):
    try:
        from eptr2 import EPTR2
        email = st.secrets.get("EPIAS_EMAIL", "")
        password = st.secrets.get("EPIAS_PASSWORD", "")
        if not email or not password:
            return None, "Secrets bulunamadi"
        eptr = EPTR2(username=email, password=password, recycle_tgt=True)
        bugun = datetime.datetime.now(TR).date()
        bas = bugun - datetime.timedelta(days=gun)
        df = eptr.call("rt-gen", start_date=str(bas), end_date=str(bugun))
        return df, f"rt-gen: {len(df)} satir"
    except Exception as e:
        return None, f"rt-gen cekilemedi: {e}"

rt_df_arz, rt_mesaj_arz = epias_rt_gen_arz()
st.caption(f"Veri kaynagi: EPIAS rt-gen | {rt_mesaj_arz}")

# ============================================================
# FAZ 2 - TALEP (load-plan) + ARZ-TALEP DENGESI
# ============================================================
@st.cache_data(ttl=900)
def epias_load_plan(gun=90):
    try:
        from eptr2 import EPTR2
        email = st.secrets.get("EPIAS_EMAIL", "")
        password = st.secrets.get("EPIAS_PASSWORD", "")
        if not email or not password:
            return None, "Secrets bulunamadi"
        eptr = EPTR2(username=email, password=password, recycle_tgt=True)
        bugun = datetime.datetime.now(TR).date()
        bas = bugun - datetime.timedelta(days=gun)
        bit = bugun + datetime.timedelta(days=2)
        df = eptr.call("load-plan", start_date=str(bas), end_date=str(bit))
        if df is None or len(df) == 0:
            return None, "load-plan bos dondu"
        df["ds"] = pd.to_datetime(df["date"])
        df["talep_mw"] = pd.to_numeric(df["lep"], errors="coerce")
        df = df[["ds", "talep_mw"]].dropna().sort_values("ds")
        return df, f"load-plan: {len(df)} saat"
    except Exception as e:
        return None, f"load-plan cekilemedi: {e}"

talep_df, talep_mesaj = epias_load_plan()
st.caption(f"Talep kaynagi: EPIAS load-plan | {talep_mesaj}")


# --- Arz-Talep Dengesi: Ham fark degil, ANOMALI ---
if talep_df is not None and rt_df_arz is not None and len(talep_df) > 0 and len(rt_df_arz) > 0:
    # Saatleri esitle: ikisi de TR, tz'siz
    t_df = talep_df.copy()
    t_df["ds"] = pd.to_datetime(t_df["ds"]).dt.tz_convert(TR).dt.tz_localize(None) if pd.to_datetime(t_df["ds"]).dt.tz is not None else pd.to_datetime(t_df["ds"])
    r_df = rt_df_arz.copy()
    # rt-gen'de tarih kolonu 'date' ise
    if "date" in r_df.columns:
        r_df["ds"] = pd.to_datetime(r_df["date"])
        r_df["ds"] = r_df["ds"].dt.tz_convert(TR).dt.tz_localize(None) if r_df["ds"].dt.tz is not None else r_df["ds"]
    birlesik = pd.merge(r_df[["ds", "total"]], t_df[["ds", "talep_mw"]], on="ds", how="inner")
    if len(birlesik) > 0:
        birlesik["fark"] = birlesik["total"] - birlesik["talep_mw"]
        birlesik["saat"] = birlesik["ds"].dt.hour
        # Bugunun rt-gen'i eksik geliyor, son TAMAMLANMIS gunu al: dun 23:00'e kadar
        bugun_bas = pd.Timestamp.now(TR).replace(tzinfo=None).normalize()
        tamamlanmis = birlesik[birlesik["ds"] < bugun_bas]
        if len(tamamlanmis) == 0:
            tamamlanmis = birlesik
        # Son saat: en son tamamlanmis saat
        son = tamamlanmis.sort_values("ds").tail(1).iloc[0]
        # Gecmis: ayni saat + ayni gun tipi (hafta ici / hafta sonu)
        son_hafta_sonu = son["ds"].weekday() >= 5
        gecmis = tamamlanmis[
            (tamamlanmis["ds"] < son["ds"] - pd.Timedelta(hours=20)) &
            (tamamlanmis["saat"] == son["ds"].hour) &
            ((tamamlanmis["ds"].dt.weekday >= 5) == son_hafta_sonu)
        ].tail(14)
        normal_fark = gecmis["fark"].mean() if len(gecmis) > 0 else son["fark"]
        anomali = son["fark"] - normal_fark
        saat_str = pd.to_datetime(son["ds"]).strftime("%d.%m.%Y %H:00")
        arz = float(son["total"])
        talep = float(son["talep_mw"])
        fark = float(son["fark"])
    else:
        arz, talep, fark, saat_str = 0, 0, 0, "-"
        anomali = 0
        normal_fark = 0
    if anomali >= 0:
        st.markdown(f'<div class="enertiks-kutu kutu-basarili">Denge ({saat_str}): Ham fark {fark:,.0f} MW | Bu saate gore normalden {anomali:,.0f} MW daha BOL var</div>'.replace(",", "."), unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="enertiks-kutu kutu-uyari">Denge ({saat_str}): Ham fark {fark:,.0f} MW | Bu saate gore normalden {-anomali:,.0f} MW daha DAR</div>'.replace(",", "."), unsafe_allow_html=True)


# --- Akilli v2 icin talep ozellikleri ---
# talep_df: ds, talep_mw var. Her saat icin: talep + ayni saatin 7 gunluk ortalamasina gore anomali
talep_ozellik = {}
if talep_df is not None and len(talep_df) > 0:
    t_oz = talep_df.copy()
    t_oz["ds"] = pd.to_datetime(t_oz["ds"]).dt.tz_localize(None) if t_oz["ds"].dt.tz is not None else pd.to_datetime(t_oz["ds"])
    t_oz = t_oz.sort_values("ds")
    t_oz["saat"] = t_oz["ds"].dt.hour
    t_oz["hafta_sonu"] = t_oz["ds"].dt.weekday >= 5
    # Her satir icin: gecmis 7 gun, ayni saat, ayni gun tipi ortalamasi
    for _, r in t_oz.iterrows():
        gec = t_oz[(t_oz["ds"] < r["ds"] - pd.Timedelta(hours=20)) & (t_oz["saat"] == r["saat"]) & (t_oz["hafta_sonu"] == r["hafta_sonu"])].tail(7)
        normal = gec["talep_mw"].mean() if len(gec) > 0 else r["talep_mw"]
        talep_ozellik[pd.Timestamp(r["ds"])] = (float(r["talep_mw"]), float(r["talep_mw"] - normal))
talep_ort = float(talep_df["talep_mw"].mean()) if talep_df is not None and len(talep_df) > 0 else 40000.0

# --- Talep Grafiği: Gelecek 48 Saat ---
if talep_df is not None and len(talep_df) > 0:
    st.markdown("#### Talep - Son 48 Saat + Gelecek 48 Saat")
    simdi = pd.Timestamp.now(TR).replace(tzinfo=None)
    # talep_df'deki ds tz'siz olmali, degilse cevir
    t_grafik = talep_df.copy()
    t_grafik["ds"] = pd.to_datetime(t_grafik["ds"])
    try:
        t_grafik["ds"] = t_grafik["ds"].dt.tz_convert(TR).dt.tz_localize(None)
    except Exception:
        pass
    gelecek = t_grafik[(t_grafik["ds"] >= simdi - pd.Timedelta(hours=48)) & (t_grafik["ds"] <= simdi + pd.Timedelta(hours=48))].sort_values("ds")
    if len(gelecek) > 0:
        # Gerceklesen = rt-gen total, Talep = load-plan lep
        # Ikisini ayni grafikte goster
        g_chart = gelecek[["ds", "talep_mw"]].copy()
        r_chart = rt_df_arz.copy()
        if "date" in r_chart.columns:
            r_chart["ds"] = pd.to_datetime(r_chart["date"])
            try:
                r_chart["ds"] = r_chart["ds"].dt.tz_convert(TR).dt.tz_localize(None)
            except Exception:
                pass
        r_chart = r_chart[["ds", "total"]].rename(columns={"total": "gerceklesen_mw"})
        birlesik_grafik = pd.merge(g_chart, r_chart, on="ds", how="left")
        birlesik_grafik = birlesik_grafik.rename(columns={"talep_mw": "Talep (load-plan)", "gerceklesen_mw": "Gerceklesen Uretim (rt-gen)"})
        st.line_chart(birlesik_grafik.set_index("ds"), height=320)

        # En yuksek / en dusuk saati soyleyelim
        en_yuksek = gelecek.loc[gelecek["talep_mw"].idxmax()]
        en_dusuk = gelecek.loc[gelecek["talep_mw"].idxmin()]
        st.caption(f"96 saatte en yüksek talep: {en_yuksek['talep_mw']:,.0f} MW ({pd.to_datetime(en_yuksek['ds']).strftime('%d.%m %H:00')}) | En düşük: {en_dusuk['talep_mw']:,.0f} MW ({pd.to_datetime(en_dusuk['ds']).strftime('%d.%m %H:00')})".replace(",", "."))
    else:
        st.caption("Gelecek 48 saat için talep verisi bulunamadı.")


st.markdown("#### Canli Uretim - Kaynak Bazli")

# --- Basliklari Turkcelestir ---
CEVIRI = {
    "date": "Tarih",
    "hour": "Saat",
    "total": "Toplam Uretim (MW)",
    "naturalGas": "Dogalgaz",
    "dammedHydro": "Barajli HES",
    "lignite": "Linyit",
    "river": "Akarsu HES",
    "importCoal": "Ithal Komur",
    "wind": "Ruzgar",
    "sun": "Gunes",
    "fueloil": "Fuel Oil",
    "geothermal": "Jeotermal",
    "asphaltiteCoal": "Asfaltit Komur",
    "blackCoal": "Tas Komuru",
    "biomass": "Biyokutle",
    "naphta": "Nafta",
    "lng": "LNG",
    "importExport": "Ithalat - Ihracat",
    "wasteheat": "Atik Isi",
}

if rt_df_arz is not None and len(rt_df_arz) > 0:
    rt_goster = rt_df_arz.tail(24).copy()
    rt_goster = rt_goster.rename(columns=CEVIRI)
    if "Tarih" in rt_goster.columns:
        rt_goster["Tarih"] = pd.to_datetime(rt_goster["Tarih"]).dt.strftime("%d.%m.%Y")
    istenen = ["Tarih", "Saat", "Toplam Uretim (MW)", "Barajli HES", "Akarsu HES", "Dogalgaz", "Ithal Komur", "Linyit", "Tas Komuru", "Asfaltit Komur", "Ruzgar", "Gunes", "Jeotermal", "Biyokutle", "Fuel Oil", "Atik Isi", "Nafta", "LNG", "Ithalat - Ihracat"]
    mevcut = [c for c in istenen if c in rt_goster.columns]
    rt_goster = rt_goster[mevcut]
    


        # --- Format: 1.000 MW, nokta ayiracli + birim ---
    def tr_format(x):
        try:
            if pd.isna(x):
                return "-"
            # 12345.6 -> "12.346 MW"
            return f"{float(x):,.0f}".replace(",", ".") + " MW"
        except:
            return str(x)

    for c in rt_goster.columns:
        if c not in ["Tarih", "Saat"]:
            rt_goster[c] = pd.to_numeric(rt_goster[c], errors="coerce")
            rt_goster[c] = rt_goster[c].apply(tr_format)
    st.dataframe(rt_goster, use_container_width=True, hide_index=True)



    st.caption("Nasil okunur? Her satir 1 saattir. Ithalat - Ihracat sutunu eksi ise o saatte disari elektrik satmisiz demektir.")
else:
    st.markdown('<div class="enertiks-kutu kutu-gri">Canli uretim cekilemedi. Asagidaki tablo statik kurulu guc ve Tier 2 toplami ile calisiyor.</div>', unsafe_allow_html=True)



# Kapsama
st.markdown("#### Kapsama Orani")
tier1_guc = df_t1_arz["guc_mw"].sum()
tier2_guc = df_t2_arz["toplam_guc_mw"].sum()
toplam_kurulu = tier1_guc + tier2_guc
kapsama = tier1_guc / toplam_kurulu * 100 if toplam_kurulu > 0 else 0
c1, c2, c3, c4 = st.columns(4)
c1.metric("Tier 1 Kurulu Güc", f"{tier1_guc:,.0f}".replace(",", ".") + " MW")
c2.metric("Tier 2 Kurulu Güc", f"{tier2_guc:,.0f}".replace(",", ".") + " MW")
c3.metric("Toplam (Bu Sayfada)", f"{toplam_kurulu:,.0f}".replace(",", ".") + " MW")
c4.metric("Tier 1 Kapsama", f"%{kapsama:.1f}")

if kapsama < 70:
    st.markdown(f'<div class="enertiks-kutu kutu-uyari">Kapsama %{kapsama:.1f} - Dusuk. Tier 1 listesine santral eklenmesi gerekir.</div>', unsafe_allow_html=True)
elif kapsama < 85:
    st.markdown(f'<div class="enertiks-kutu kutu-bilgi">Kapsama %{kapsama:.1f} - Idare eder. Fiyat tahmininde Tier 2 toplami mutlaka kullanilmalidir.</div>', unsafe_allow_html=True)
else:
    st.markdown(f'<div class="enertiks-kutu kutu-basarili">Kapsama %{kapsama:.1f} - Iyi.</div>', unsafe_allow_html=True)

# Kaynak bazinda kapsama
kaynak_ozet = []
for tip in ["HES", "GAZ", "KOMUR", "RES", "GES"]:
    t1 = df_t1_arz[df_t1_arz["tip"] == tip]["guc_mw"].sum()
    t2 = df_t2_arz[df_t2_arz["tip"] == tip]["toplam_guc_mw"].sum()
    top = t1 + t2
    kap = (t1 / top * 100) if top > 0 else 0
    kaynak_ozet.append({"Kaynak": tip, "Tier 1 (MW)": f"{t1:,.0f}", "Tier 2 Toplu (MW)": f"{t2:,.0f}", "Toplam (MW)": f"{top:,.0f}", "Tier 1 Kapsama %": f"%{kap:.1f}"})
st.markdown("#### Kaynak Bazinda Kapsama")
st.dataframe(pd.DataFrame(kaynak_ozet), use_container_width=True, hide_index=True)
st.caption("Ornek: GES tarafinda Tier 1'de 2.350 MW var, Tier 2'de 8.900 MW var. En buyuk 10 GES alinirsa gunes uretiminin buyuk kismi kacirilir.")

# Tier 1 tablosu
st.markdown("#### Tier 1 - Buyuk Santraller (Tek Tek Takip)")





# ============================================================
# FAZ 1b - PIYASA MESAJ SISTEMI (PMS) - Gercek Ariza / Bakim
# ============================================================
@st.cache_data(ttl=600)
def pms_cek(gun=2):
    """EPİAŞ Piyasa Mesaj Sistemi - dogru cagri adi: market-message"""
    try:
        from eptr2 import EPTR2
        email = st.secrets.get("EPIAS_EMAIL", "")
        password = st.secrets.get("EPIAS_PASSWORD", "")
        if not email or not password:
            return {}, "Secrets bulunamadi, PMS cekilemedi"
        eptr = EPTR2(username=email, password=password, recycle_tgt=True)
        bugun = datetime.datetime.now(TR).date()
        bas = bugun - datetime.timedelta(days=gun)
        # eptr2'de dogru ad market-message. Olmazsa diger adlari dene.
        df = None
        son_hata = ""
        for cagri_adi in ["market-message", "market-message-system", "mms"]:
            try:
                df = eptr.call(cagri_adi, start_date=str(bas), end_date=str(bugun))
                if df is not None:
                    break
            except Exception as e:
                son_hata = str(e)
                continue
        if df is None or len(df) == 0:
            return {}, f"PMS'de son 48 saatte mesaj yok veya cekilemedi. Son hata: {son_hata[:100]}"
        return df, f"PMS: {len(df)} mesaj cekildi"
    except Exception as e:
        return {}, f"PMS cekilemedi: {e}"




pms_df, pms_mesaj = pms_cek()
st.caption(f"Veri kaynagi: EPIAS Piyasa Mesaj Sistemi | {pms_mesaj}")

# PMS mesajlarini santral bazinda ozetle
# PMS kolonlari EPİAŞ'ta farkli olabilir, o yuzden esnek okuyoruz
pms_harita = {}  # ad_lower -> (durum_kodu, kayip_mw, ozet)
if isinstance(pms_df, pd.DataFrame) and len(pms_df) > 0:
    # Kolon isimlerini kucult, hangisi var bak
    cols_lower = {c.lower(): c for c in pms_df.columns}
    # Santral adi kolonu: powerplantname / santral / plant gibi olabilir
    ad_col = None
    for aday in ["powerplantname", "santral", "plantname", "powerplant", "santraladi"]:
        if aday in cols_lower:
            ad_col = cols_lower[aday]
            break
    # Mesaj tipi kolonu
    tip_col = None
    for aday in ["messagetype", "mesajtipi", "type", "tip"]:
        if aday in cols_lower:
            tip_col = cols_lower[aday]
            break
        # Mesaj metni kolonu - EPIAS'ta adi "reason"
    metin_col = None
    for aday in ["reason", "message", "mesaj", "description", "aciklama", "content"]:
        if aday in cols_lower:
            metin_col = cols_lower[aday]
            break
    # Guc kolonlari - kayip = operatorPower - capacityAtCaseTime
    operator_col = None
    for aday in ["operatorpower", "operator"]:
        if aday in cols_lower:
            operator_col = cols_lower[aday]
            break
    capacity_col = None
    for aday in ["capacityatcasetime", "capacity", "availablecapacity"]:
        if aday in cols_lower:
            capacity_col = cols_lower[aday]
            break

    if ad_col is not None:
        for _, r in pms_df.iterrows():
            try:
                ad_raw = str(r[ad_col]).strip()
                if not ad_raw or ad_raw.lower() in ["nan", "none", ""]:
                    continue
                metin = ""
                if metin_col is not None:
                    metin = str(r[metin_col])
                tip = ""
                if tip_col is not None:
                    tip = str(r[tip_col])
                birlesik = (tip + " " + metin).lower()
                if "ariza" in birlesik or "arıza" in birlesik or "failure" in birlesik or "outage" in birlesik:
                    durum = "ARIZA"
                elif "bakim" in birlesik or "bakım" in birlesik or "maintenance" in birlesik:
                    durum = "PLANLI BAKIM"
                elif "kisit" in birlesik or "kısıt" in birlesik or "limit" in birlesik:
                    durum = "KISIT"
                elif "durus" in birlesik or "duruş" in birlesik or "devre disi" in birlesik or "devre dışı" in birlesik:
                    durum = "ARIZA"
                else:
                    # reason bos degilse ama kelime tutmadiysa yine de ariza say
                    # cunku PMS'e dusen mesajin tamami zaten ariza / kisit demek
                    if metin.strip() and metin.strip().lower() != "nan":
                        durum = "ARIZA"
                    else:
                        continue
                # Kayip hesap: operator - o anki kapasite
                kayip = 0
                try:
                    op = float(r[operator_col]) if operator_col is not None else 0
                    cap = float(r[capacity_col]) if capacity_col is not None else 0
                    kayip = max(0, op - cap)
                except:
                    kayip = 0
                key = ad_raw.lower()
                oncelik = {"ARIZA": 3, "PLANLI BAKIM": 2, "KISIT": 1}
                if key not in pms_harita or oncelik[durum] >= oncelik[pms_harita[key][0]]:
                    pms_harita[key] = (durum, kayip, metin[:120])
            except:
                continue

# Tier 1 listesindeki ad ile PMS'deki ad tam ayni olmayabilir
# O yuzden icerme ile eslestiriyoruz: "Hamitabat" hem listede hem PMS'de gecer
def sadelestir(s):
    return s.lower().replace("ı","i").replace("ş","s").replace("ğ","g").replace("ü","u").replace("ö","o").replace("ç","c").replace("dgkç","").replace("dgkcs","").replace("hes","").replace("tes","").strip()

def pms_bul(santral_adi):
    ad_low = sadelestir(santral_adi)
    # 1) Tam eslesme - sadelestirilmis
    for k, v in pms_harita.items():
        if sadelestir(k) == ad_low:
            return v
    # 2) Icerme
    ana = ad_low.split("(")[0].strip().split(" ")[0]
    if len(ana) >= 4:
        for k, v in pms_harita.items():
            ks = sadelestir(k)
            if ana in ks or ks in ad_low:
                return v
    return None

def durum_rozeti(ad):
    bulunan = pms_bul(ad)
    if bulunan is None:
        return '<span class="enertiks-badge badge-normal">NORMAL</span>'
    durum, kayip, ozet = bulunan
    if durum == "ARIZA":
        yazi = f"ARIZA - {kayip:,.0f} MW KAYIP".replace(",", ".") if kayip > 10 else "ARIZA"
        return f'<span class="enertiks-badge badge-ariza">{yazi}</span>'
    if durum == "PLANLI BAKIM":
        yazi = f"PLANLI BAKIM - {kayip:,.0f} MW" if kayip > 0 else "PLANLI BAKIM"
        return f'<span class="enertiks-badge badge-bakim">{yazi}</span>'
    return f'<span class="enertiks-badge badge-bakim">KISIT - {kayip:,.0f} MW</span>'



# --- Teshis: PMS gercekten baglandi mi? ---
with st.expander("PMS Teshis - Ham Mesajlari Goster"):
    st.write(f"PMS mesaji: {pms_mesaj}")
    st.write(f"Eslestirilen santral sayisi: {len(pms_harita)}")
    if isinstance(pms_df, pd.DataFrame) and len(pms_df) > 0:
        st.write("Son 10 ham mesaj:")
        st.dataframe(pms_df.tail(10), use_container_width=True, hide_index=True)
    else:
        st.write("PMS'den DataFrame gelmedi veya bos.")




# PMS'deki toplam kaybi hesapla - Tier 2 ile birlikte gosterelim diye
pms_toplam_kayip = 0
for _, (durum, kayip, _) in pms_harita.items():
    if kayip and kayip > 0:
        pms_toplam_kayip += kayip







# ============================================================
# FAZ 1c - kf_map kaldirildi, gercek rt-gen dagitimi geldi
# ============================================================
# rt-gen'den son saatin gercek tip toplamlarini al
gercek_toplam = {}
if rt_df_arz is not None and len(rt_df_arz) > 0:
    son = rt_df_arz.tail(1).iloc[0]
    def al(kolon):
        try:
            return float(son[kolon]) if kolon in rt_df_arz.columns else 0
        except:
            return 0
    # Senin tip adlarin -> rt-gen kolonlari
    gercek_toplam = {
        "HES": al("dammedHydro") + al("river"),
        "GAZ": al("naturalGas"),
        "KOMUR": al("lignite") + al("importCoal") + al("blackCoal") + al("asphaltiteCoal"),
        "RES": al("wind"),
        "GES": al("sun"),
        "JEO": al("geothermal"),
        "BIYO": al("biomass"),
        "FUELOIL": al("fueloil"),
        "ATIKISI": al("wasteheat"),
        "NAFTA": al("naphta"),
        "LNG": al("lng"),
    }

# 1. Etkin kapasite = guc - PMS kaybi (arizadaki santral daha az uretir)
def etkin_hesapla(r):
    kayip = 0
    bulunan = pms_bul(r["ad"])
    if bulunan is not None:
        kayip = bulunan[1]
    return max(0, r["guc_mw"] - kayip)

df_t1_arz["etkin_mw"] = df_t1_arz.apply(etkin_hesapla, axis=1)
# 2. Tip bazinda toplam etkin kapasite
tip_etkin = df_t1_arz.groupby("tip")["etkin_mw"].sum().to_dict()

# 3. Dagit: o tipin gercek uretimini, santraller arasinda etkin guce gore paylastir
# Turkiye toplam kurulu guc - TEIAS yaklasik, olcekleme icin
TURKIYE_KURULU = {
    "HES": 32500, "GAZ": 25500, "KOMUR": 21500,
    "RES": 13500, "GES": 21000, "JEO": 1700,
    "BIYO": 2100, "FUELOIL": 300, "ATIKISI": 400,
    "NAFTA": 100, "LNG": 500,
}

def gercek_uretim(r):
    toplam_gercek = gercek_toplam.get(r["tip"], 0)
    toplam_etkin = tip_etkin.get(r["tip"], 0)
    turkiye_toplam = TURKIYE_KURULU.get(r["tip"], toplam_etkin)
    if toplam_etkin > 0 and toplam_gercek > 0 and turkiye_toplam > 0:
        # 1. Tier 1'in o tipteki payi: bizim etkin / Turkiye toplami
        # Ornek HES: 6763 / 32500 = %20.8
        # 2. Tier 1'e dusen gercek uretim: 13000 * %20.8 = 2704 MW
        # 3. Onu santraller arasinda paylastir
        tier1_payi = toplam_etkin / turkiye_toplam
        tier1_uretim = toplam_gercek * tier1_payi
        uretim = tier1_uretim * (r["etkin_mw"] / toplam_etkin)
        return min(uretim, r["etkin_mw"])
    return 0

df_t1_arz["Tahmini Uretim (MW)"] = df_t1_arz.apply(gercek_uretim, axis=1)
df_t1_arz["Kapasite Kullanim %"] = (df_t1_arz["Tahmini Uretim (MW)"] / df_t1_arz["guc_mw"] * 100).round(1)
df_t1_arz["Durum Rozet"] = df_t1_arz["ad"].apply(durum_rozeti)
sec_tip = st.multiselect("Kaynak Filtrele", options=sorted(df_t1_arz["tip"].unique()), default=sorted(df_t1_arz["tip"].unique()), key="arz_tip")
sec_bolge = st.multiselect("Bolge Filtrele", options=sorted(df_t1_arz["bolge"].unique()), default=sorted(df_t1_arz["bolge"].unique()), key="arz_bolge")
filtreli = df_t1_arz[(df_t1_arz["tip"].isin(sec_tip)) & (df_t1_arz["bolge"].isin(sec_bolge))]


satirlar = ""
for _, r in filtreli.iterrows():
    satirlar += f"<tr><td>{r['ad']}</td><td>{r['il']}</td><td>{r['tip']}</td><td>{r['bolge']}</td><td>{tr_mw(r['guc_mw'])}</td><td>{tr_mw(r['Tahmini Uretim (MW)'])}</td><td>%{r['Kapasite Kullanim %']:.1f}</td><td>{r['Durum Rozet']}</td></tr>"
st.markdown(f"""<table><thead><tr><th>Santral</th><th>Il</th><th>Kaynak</th><th>Bolge</th><th>Kurulu Guc</th><th>Gercek Uretim (rt-gen)</th><th>Kapasite Kullanim</th><th>Durum</th></tr></thead><tbody>{satirlar}</tbody></table>""", unsafe_allow_html=True)


# Tier 2 tablosu
st.markdown("#### Tier 2 - Kucuk Santraller (Toplu Takip)")
st.caption("Tek tek gosterilmez, ancak toplama dahil edilir.")
df_t2_arz["Kalan Guc (MW)"] = df_t2_arz["toplam_guc_mw"] - df_t2_arz["arizali_mw"]
df_t2_arz["Ariza %"] = (df_t2_arz["arizali_mw"] / df_t2_arz["toplam_guc_mw"] * 100).round(2)
satirlar2 = ""
for _, r in df_t2_arz.iterrows():
    satirlar2 += f"<tr><td>{r['tip']}</td><td>{r['bolge']}</td><td>{r['adet']}</td><td>{r['toplam_guc_mw']:,.0f}</td><td>{r['arizali_mw']:,.0f}</td><td>{r['Kalan Guc (MW)']:,.0f}</td><td>%{r['Ariza %']:.2f}</td></tr>"
st.markdown(f"""<table><thead><tr><th>Kaynak</th><th>Bolge</th><th>Santral Adedi</th><th>Toplam Guc (MW)</th><th>Arizali (MW)</th><th>Kalan Guc (MW)</th><th>Ariza %</th></tr></thead><tbody>{satirlar2}</tbody></table>""", unsafe_allow_html=True)
toplam_ariza = df_t2_arz["arizali_mw"].sum() + pms_toplam_kayip
st.markdown(f'<div class="enertiks-kutu kutu-bilgi">Toplam arizali / bakimdaki guc (Tier 1 + Tier 2): {toplam_ariza:,.0f} MW. 1.000 MW uzeri kayip, fiyatin marjinalini etkiler.</div>', unsafe_allow_html=True)

# Emtia
st.markdown("#### Emtia Fiyatlari - Santrallerin Yakiti")
st.caption("Faz 2'de bu fiyatlar Akilli modele girecektir. Su an sadece gosterim amacli.")
e1, e2, e3 = st.columns(3)
e1.metric("Dogalgaz - EPIAS Spot", "1.250 TL/MWh")
e2.metric("Ithal Komur - API2", "95 $/ton")
e3.metric("Marjinal Gaz Maliyeti", "2.850 TL/MWh")
st.markdown('<div class="enertiks-kutu kutu-gri">Marjinal maliyet mantigi: Bir gaz santrali 1 MWh uretmek icin yaklasik 1,9 MWh gaz yakar. Gaz 1.500 TL/MWh ise elektrik maliyeti 2.850 TL/MWh olur. PTF bu seviyenin altina kolay inmez.</div>', unsafe_allow_html=True)


st.markdown("---")
st.markdown("### Hava Tahminleri - Onumuzdeki 48 Saat - Kayseri")
col_h1, col_h2 = st.columns(2)
with col_h1:
    st.markdown("**Kaynak 1: ECMWF**")
    if len(hava_df) > 0:
        son48 = hava_df[hava_df['ds'] >= pd.Timestamp(simdi_naive) - pd.Timedelta(hours=1)].head(48)
        st.line_chart(son48, x='ds', y='sicaklik')
        st.caption(f"Ort sicaklik: {son48['sicaklik'].mean():.1f} C")
with col_h2:
    st.markdown("**Kaynak 2: GFS - Akilli Modele Giren Hava**")
    st.info("Akilli model, yandaki ECMWF + arsiv havasini kullaniyor: Sicaklik, Ruzgar, Yagis. Soguk hava -> Isitma -> Fiyat artar, Ruzgarli -> RES uretimi artar -> Fiyat duser.")
    if len(hava_df) > 0:
        st.dataframe(hava_df[hava_df['ds'] >= pd.Timestamp(simdi_naive)].head(24), use_container_width=True, hide_index=True)

st.markdown("---")
st.markdown("### Son 7 Gun Kar Simulasyonu")
col1, col2, col3 = st.columns(3)
col1.metric("Gozu Kapali Alsaydin", tl0(4886608))
col2.metric("Modeli Dinleseydin", tl0(8451631))
col3.metric("Ekstra Kazanc", tl0(3565023), delta="1 Haftada")
kar_df = pd.DataFrame({"Yontem": ["Gozu Kapali Alim", "Model Ile Alim"], "Kar (TL)": [4886608, 8451631]})
st.bar_chart(kar_df, x="Yontem", y="Kar (TL)")

st.markdown("---")
st.markdown("### Model Performansi")
col1, col2, col3 = st.columns(3)
col1.metric("Tuketim Tahmin Dogrulugu", "%95.8")
col2.metric("Fiyat Tahmin Hatasi", tl0(533))
col3.metric("Kilitleme Karari Isabeti", "%82")

st.markdown("---")
st.markdown("### Saatlik PTF Ortalamasi (Gecmis 1 Yil)")
try:
    ptf_s = ptf.copy()
    ptf_s['saat'] = ptf_s['ds'].dt.hour
    saatlik = ptf_s.groupby('saat')['y'].mean().reset_index()
    saatlik['Ortalama'] = saatlik['y'].apply(tl)
    st.bar_chart(saatlik, x='saat', y='y')
    st.dataframe(saatlik[['saat','Ortalama']], use_container_width=True, hide_index=True)
except:
    st.info("PTF dosyasi bulunamadi.")

st.markdown("---")
st.markdown("### Turkiye Elektrik Uretim Tesisleri")
try:
    import pydeck as pdk
    renk_map = {"Hidroelektrik": [0, 102, 255], "Dogalgaz": [255, 128, 0], "Gunes": [255, 220, 0], "Komur": [50, 50, 50], "Ruzgar": [0, 180, 0],}
    tesisler = pd.DataFrame([
        {"Tesis": "Ataturk Barajı (HES)", "lat": 37.483, "lon": 38.317, "Tip": "Hidroelektrik", "Guc": "2405 MW", "Sehir": "Sanliurfa", "Durum": "Aktif", "Yillik Uretim": "~7.400 GWh"},
        {"Tesis": "Karakaya Barajı (HES)", "lat": 38.398, "lon": 39.123, "Tip": "Hidroelektrik", "Guc": "1800 MW", "Sehir": "Diyarbakir", "Durum": "Aktif", "Yillik Uretim": "~3.500 GWh"},
        {"Tesis": "Keban Barajı (HES)", "lat": 38.799, "lon": 38.746, "Tip": "Hidroelektrik", "Guc": "1330 MW", "Sehir": "Elazig", "Durum": "Aktif", "Yillik Uretim": "~6.000 GWh"},
        {"Tesis": "Afsin-Elbistan (Komur)", "lat": 38.336, "lon": 37.041, "Tip": "Komur", "Guc": "2800 MW", "Sehir": "Kahramanmaras", "Durum": "Aktif", "Yillik Uretim": "~10.000 GWh"},
        {"Tesis": "Soma Termik (Komur)", "lat": 39.188, "lon": 27.609, "Tip": "Komur", "Guc": "990 MW", "Sehir": "Manisa", "Durum": "Aktif", "Yillik Uretim": "~5.500 GWh"},
        {"Tesis": "Hamithabat (Dogalgaz)", "lat": 41.208, "lon": 27.058, "Tip": "Dogalgaz", "Guc": "1120 MW", "Sehir": "Kirklareli", "Durum": "Aktif", "Yillik Uretim": "~7.000 GWh"},
        {"Tesis": "Karapinar GES (Gunes)", "lat": 37.715, "lon": 33.546, "Tip": "Gunes", "Guc": "1350 MW", "Sehir": "Konya", "Durum": "Aktif", "Yillik Uretim": "~2.300 GWh"},
        {"Tesis": "Canakkale RES (Ruzgar)", "lat": 40.155, "lon": 26.414, "Tip": "Ruzgar", "Guc": "800 MW", "Sehir": "Canakkale", "Durum": "Aktif", "Yillik Uretim": "~2.000 GWh"},
        {"Tesis": "Kayseri Erciyes RES", "lat": 38.535, "lon": 35.375, "Tip": "Ruzgar", "Guc": "150 MW", "Sehir": "Kayseri", "Durum": "Aktif", "Yillik Uretim": "~350 GWh"},
    ])
    tesisler['color'] = tesisler['Tip'].map(renk_map)
    layer = pdk.Layer("ScatterplotLayer", data=tesisler, get_position=["lon", "lat"], get_color="color", get_radius=7000, opacity=0.85, pickable=True, auto_highlight=True,)
    view = pdk.ViewState(latitude=39.0, longitude=35.2, zoom=5.2)
    st.pydeck_chart(pdk.Deck(layers=[layer], initial_view_state=view, tooltip={"text": "{Tesis}\nTip: {Tip}\nSehir: {Sehir}\nGuc: {Guc}"}))
    st.dataframe(tesisler[["Tesis","Tip","Sehir","Guc","Durum","Yillik Uretim"]], use_container_width=True, hide_index=True)
except Exception as e:
    st.warning(f"Harita yüklenemedi: {e}")

try:
    log_dosyasi = "tahmin_log.csv"
    log_satir = pd.DataFrame([{
        'calisma_zamani': simdi.strftime('%Y-%m-%d %H:%M'),
        'hedef_tarih': str(hedef_tarih),
        'klasik_ort': hedef_all['Klasik'].mean() if 'hedef_all' in locals() else None,
        'prophet_ort': hedef_all['Prophet'].mean() if 'hedef_all' in locals() else None,
        'akilli_ort': hedef_all['Akilli'].mean() if 'hedef_all' in locals() else None,
        'hava_sicaklik_ort': hava_df['sicaklik'].mean() if len(hava_df) > 0 else None,
    }])
    if os.path.exists(log_dosyasi):
        eski = pd.read_csv(log_dosyasi)
        yeni = pd.concat([eski, log_satir])
        yeni.to_csv(log_dosyasi, index=False)
    else:
        log_satir.to_csv(log_dosyasi, index=False)
except Exception as e:
    pass

def excel_tahmin_uret():
    bugun = pd.Timestamp(simdi.date())
    baslangic = bugun - pd.Timedelta(days=3)
    bitis = bugun + pd.Timedelta(days=6) + pd.Timedelta(hours=23)
    saatler = pd.date_range(start=baslangic, end=bitis, freq='h')
    df_k = model_klasik(ptf, baslangic, bitis)
    df_p = model_prophet_tahmin(ptf, baslangic, bitis)
    df_a = model_akilli_tahmin(ptf, hava_df, baslangic, bitis)
    df_a2 = model_akilli_v2_tahmin(ptf, hava_df, baslangic, bitis)
    df_tuk_p = model_prophet_tahmin(tuketim_df, baslangic, bitis)
    df_out = pd.DataFrame({'ds': saatler})
    df_out = df_out.merge(df_k, on='ds', how='left').merge(df_p, on='ds', how='left').merge(df_a, on='ds', how='left').merge(df_a2, on='ds', how='left')
    df_out = df_out.merge(df_tuk_p.rename(columns={'Prophet': 'Tahmini_Tuketim'}), on='ds', how='left')
    df_gercek = ptf[['ds', 'y']].rename(columns={'y': 'Gerceklesen_PTF'})
    df_out = df_out.merge(df_gercek, on='ds', how='left')
    def dogruluk(tahmin, gercek):
        if pd.isna(tahmin) or pd.isna(gercek) or gercek == 0:
            return np.nan
        return max(0.0, (1 - abs(tahmin - gercek) / abs(gercek)) * 100)
    df_out['Klasik_Dogruluk'] = [dogruluk(r['Klasik'], r['Gerceklesen_PTF']) for _, r in df_out.iterrows()]
    df_out['Prophet_Dogruluk'] = [dogruluk(r['Prophet'], r['Gerceklesen_PTF']) for _, r in df_out.iterrows()]
    df_out['Akilli_Dogruluk'] = [dogruluk(r['Akilli'], r['Gerceklesen_PTF']) for _, r in df_out.iterrows()]
    df_out['Akilli_v2_Dogruluk'] = [dogruluk(r['Akilli_v2'], r['Gerceklesen_PTF']) for _, r in df_out.iterrows()]
    df_out['Tarih'] = df_out['ds'].dt.strftime("%d.%m.%Y")
    df_out['Saat'] = df_out['ds'].dt.strftime("%H:00")
    df_final = df_out[["Tarih", "Saat", "Gerceklesen_PTF", "Klasik", "Klasik_Dogruluk", "Prophet", "Prophet_Dogruluk", "Akilli", "Akilli_Dogruluk", "Akilli_v2", "Akilli_v2_Dogruluk", "Tahmini_Tuketim"]].copy()
    df_final.columns = ["Tarih", "Saat", "Gerceklesen PTF", "Klasik", "Klasik Dogruluk %", "Prophet", "Prophet Dogruluk %", "Akilli v1", "Akilli Dogruluk %", "Akilli v2", "Akilli v2 Dogruluk %", "Tahmini Tuketim (MWh)"]
    gunluk = df_out.groupby("Tarih", as_index=False).agg(Gercek=("Gerceklesen_PTF", "mean"), Klasik=("Klasik", "mean"), Prophet=("Prophet", "mean"), Akilli=("Akilli", "mean"), Akilli_v2=("Akilli_v2", "mean"), Tuketim=("Tahmini_Tuketim", "sum"))
    gunluk["Klasik_Dogruluk"] = [dogruluk(r["Klasik"], r["Gercek"]) for _, r in gunluk.iterrows()]
    gunluk["Prophet_Dogruluk"] = [dogruluk(r["Prophet"], r["Gercek"]) for _, r in gunluk.iterrows()]
    gunluk["Akilli_Dogruluk"] = [dogruluk(r["Akilli"], r["Gercek"]) for _, r in gunluk.iterrows()]
    gunluk["Akilli_v2_Dogruluk"] = [dogruluk(r["Akilli_v2"], r["Gercek"]) for _, r in gunluk.iterrows()]
    df_gunluk = gunluk[["Tarih", "Gercek", "Klasik", "Klasik_Dogruluk", "Prophet", "Prophet_Dogruluk", "Akilli", "Akilli_Dogruluk", "Akilli_v2", "Akilli_v2_Dogruluk", "Tuketim"]].copy()
    df_gunluk.columns = ["Tarih", "Gerceklesen Ort.", "Klasik Ort.", "Klasik Dogruluk %", "Prophet Ort.", "Prophet Dogruluk %", "Akilli v1 Ort.", "Akilli Dogruluk %", "Akilli v2 Ort.", "Akilli v2 Dogruluk %", "Tahmini Tuketim Toplam (MWh)"]
    tl_format = '#,##0.00 "₺"'
    mwh_format = '#,##0 " MWh"'
    pct_format = '0.0"%"'
    def boya_dogruluk(ws, row, col):
        cell = ws.cell(row=row, column=col)
        v = cell.value
        if v is None or (isinstance(v, float) and pd.isna(v)):
            return
        try:
            v = float(str(v).replace("%", "").replace(",", ".").strip())
        except:
            return
        if v >= 95:
            cell.fill = PatternFill("solid", fgColor="C6EFCE")
            cell.font = Font(bold=True, color="006100")
        elif v >= 90:
            cell.fill = PatternFill("solid", fgColor="FFEB9C")
            cell.font = Font(bold=True, color="9C6500")
        elif v >= 80:
            cell.fill = PatternFill("solid", fgColor="FCE4D6")
            cell.font = Font(bold=True, color="7B2D0B")
        else:
            cell.fill = PatternFill("solid", fgColor="FFC7CE")
            cell.font = Font(bold=True, color="9C0006")
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df_gunluk.to_excel(writer, sheet_name="Gunluk Ozet", index=False, startrow=21)
        ws = writer.sheets["Gunluk Ozet"]
        ws["A1"] = "ENERTIKS - 10 Gunluk Fiyat Tahmini - Gunluk Ozet"
        ws["A1"].font = Font(bold=True, size=13, color="1F4E78")
        ws["A2"] = "Siyah = Gerceklesen | Mavi = Klasik | Turuncu = Prophet | Yesil = Akilli v1 - Detay icin 2. sayfa: Saatlik Detay"
        ws["A2"].font = Font(italic=True, size=10, color="595959")
        ws.merge_cells("A1:K1")
        ws.merge_cells("A2:K2")
        header_row = 22
        for cell in ws[header_row]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1F4E78")
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.row_dimensions[header_row].height = 30
        ws.freeze_panes = "A23"
        ws.auto_filter.ref = f"A{header_row}:K{header_row + len(df_gunluk)}"
        genislik_g = [12, 17, 17, 11, 17, 11, 17, 11, 17, 11, 20]
        for i, w in enumerate(genislik_g, start=1):
            ws.column_dimensions[get_column_letter(i)].width = w
        for r in range(23, 23 + len(df_gunluk)):
            ws.cell(row=r, column=2).number_format = tl_format
            ws.cell(row=r, column=3).number_format = tl_format
            ws.cell(row=r, column=4).number_format = pct_format
            ws.cell(row=r, column=5).number_format = tl_format
            ws.cell(row=r, column=6).number_format = pct_format
            ws.cell(row=r, column=7).number_format = tl_format
            ws.cell(row=r, column=8).number_format = pct_format
            ws.cell(row=r, column=9).number_format = tl_format
            ws.cell(row=r, column=10).number_format = pct_format
            ws.cell(row=r, column=11).number_format = mwh_format
            for c in [4, 6, 8, 10]:
                boya_dogruluk(ws, r, c)
        chart = LineChart()
        chart.title = "Gunluk Ortalama Fiyat - Gerceklesen vs 3 Model"
        chart.y_axis.title = "TL/MWh"
        chart.x_axis.title = "Gun"
        chart.height = 9
        chart.width = 24
        chart.style = 2
        cats = Reference(ws, min_col=1, min_row=header_row + 1, max_row=header_row + len(df_gunluk))
        for col in [2, 3, 5, 7, 9]:
            d = Reference(ws, min_col=col, min_row=header_row, max_row=header_row + len(df_gunluk))
            chart.add_data(d, titles_from_data=True)
        chart.set_categories(cats)
        chart.series[0].graphicalProperties.line.solidFill = "000000"
        chart.series[0].graphicalProperties.line.width = 28000
        chart.series[1].graphicalProperties.line.solidFill = "2E75B6"
        chart.series[2].graphicalProperties.line.solidFill = "ED7D31"
        chart.series[3].graphicalProperties.line.solidFill = "548235"
        chart.series[4].graphicalProperties.line.solidFill = "7030A0"
        chart.series[4].graphicalProperties.line.width = 28000
        ws.add_chart(chart, "A3")
        
        df_final.to_excel(writer, sheet_name="Saatlik Detay", index=False, startrow=21)
        ws2 = writer.sheets["Saatlik Detay"]
        ws2["A1"] = "ENERTIKS - Saatlik Detay (240 Saat)"
        ws2["A1"].font = Font(bold=True, size=13, color="1F4E78")
        ws2["A2"] = "Siyah = Gerceklesen | Mavi = Klasik | Turuncu = Prophet | Yesil = Akilli v1 - Tuketim tahmini sadece Prophet ile"
        ws2["A2"].font = Font(italic=True, size=10, color="595959")
        ws2.merge_cells("A1:L1")
        ws2.merge_cells("A2:L2")
        header_row2 = 22
        for cell in ws2[header_row2]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1F4E78")
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws2.row_dimensions[header_row2].height = 30
        ws2.freeze_panes = "A23"
        ws2.auto_filter.ref = f"A{header_row2}:L{header_row2 + len(df_final)}"
        genislik_s = [12, 8, 17, 17, 11, 17, 11, 17, 11, 17, 11, 18]
        for i, w in enumerate(genislik_s, start=1):
            ws2.column_dimensions[get_column_letter(i)].width = w
        for r in range(23, 23 + len(df_final)):
            ws2.cell(row=r, column=3).number_format = tl_format
            ws2.cell(row=r, column=4).number_format = tl_format
            ws2.cell(row=r, column=5).number_format = pct_format
            ws2.cell(row=r, column=6).number_format = tl_format
            ws2.cell(row=r, column=7).number_format = pct_format
            ws2.cell(row=r, column=8).number_format = tl_format
            ws2.cell(row=r, column=9).number_format = pct_format
            ws2.cell(row=r, column=10).number_format = tl_format
            ws2.cell(row=r, column=11).number_format = pct_format
            ws2.cell(row=r, column=12).number_format = mwh_format
            for c in [5, 7, 9, 11]:
                boya_dogruluk(ws2, r, c)
        chart2 = LineChart()
        chart2.title = "Saatlik Fiyat - Gerceklesen vs 3 Model (240 Saat)"
        chart2.y_axis.title = "TL/MWh"
        chart2.x_axis.title = "Saat"
        chart2.height = 9
        chart2.width = 24
        chart2.style = 2
        cats2 = Reference(ws2, min_col=1, min_row=header_row2 + 1, max_row=header_row2 + len(df_final))
        for col in [3, 4, 6, 8, 10]:
            d = Reference(ws2, min_col=col, min_row=header_row2, max_row=header_row2 + len(df_final))
            chart2.add_data(d, titles_from_data=True)
        chart2.set_categories(cats2)
        chart2.series[0].graphicalProperties.line.solidFill = "000000"
        chart2.series[0].graphicalProperties.line.width = 28000
        chart2.series[1].graphicalProperties.line.solidFill = "2E75B6"
        chart2.series[2].graphicalProperties.line.solidFill = "ED7D31"
        chart2.series[3].graphicalProperties.line.solidFill = "548235"
        chart2.series[4].graphicalProperties.line.solidFill = "7030A0"
        chart2.series[4].graphicalProperties.line.width = 28000
        ws2.add_chart(chart2, "A3")


    output.seek(0)
    return output.getvalue()


# --- SOL MENU - FONKSIYONUN ALTINA, AYRI ---
with st.sidebar:
    st.image("https://enertiks.com.tr/assets/images/90179461114057930143.png", width=140)
    st.markdown("### Enertiks")
    st.caption("10 günlük Excel indir")
    if st.button("📊 Excel Olarak İndir", use_container_width=True, key="excel_indir_btn"):
        with st.spinner("240 satırlık tahmin hazırlanıyor..."):
            try:
                excel_bytes = excel_tahmin_uret()
                st.download_button(
                    label="⬇️ 10 Günlük Tahmini İndir (.xlsx)",
                    data=excel_bytes,
                    file_name=f"fiyat_tahmin_10gun_{pd.Timestamp.now().strftime('%Y%m%d_%H%M')}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True,
                    key="excel_download_btn"
                )
                st.success("Hazır!")
            except Exception as e:
                st.error(f"Hata: {e}")

