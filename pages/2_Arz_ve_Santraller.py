# pages/2_Arz_ve_Santraller.py
# Faz 1 - Arz Paneli - Enertiks kurumsal tarz, emoji yok
# Tier 1 = >=100 MW tek tek | Tier 2 = <100 MW toplu
import streamlit as st
import pandas as pd
import numpy as np
import datetime
from zoneinfo import ZoneInfo

TR = ZoneInfo("Europe/Istanbul")

st.set_page_config(page_title="Arz ve Santraller", layout="wide")

# --- Enertiks kurumsal stil, app.py ile ayni ---
st.markdown("""
<style>
    .enertiks-badge { display:inline-block; padding:3px 10px; border-radius:12px; font-size:12px; font-weight:700; letter-spacing:0.3px; }
    .badge-normal { background:#dcfce7; color:#166534; }
    .badge-bakim { background:#fef3c7; color:#92400e; }
    .badge-ariza { background:#fee2e2; color:#991b1b; }
    .enertiks-kutu { padding:12px 16px; border-radius:6px; font-size:14px; margin:10px 0; }
    .kutu-bilgi { background:#eff6ff; color:#1e40af; }
    .kutu-uyari { background:#fef2f2; color:#991b1b; }
    .kutu-basarili { background:#f0fdf4; color:#166534; }
    .kutu-gri { background:#f8fafc; color:#334155; }
    table { border-collapse:collapse; width:100%; font-size:14px; }
    th { background:#f8fafc; text-align:left; padding:8px; font-weight:600; color:#0f172a; border-bottom:1px solid #e2e8f0; }
    td { padding:7px 8px; border-bottom:1px solid #e2e8f0; color:#1e293b; }
</style>
""", unsafe_allow_html=True)

try:
    st.image("https://enertiks.com.tr/assets/images/90179461114057930143.png", width=180)
except:
    pass

st.title("Arz, Santral ve Emtia Paneli")
st.caption("Tier 1: 100 MW ve uzeri santraller tek tek takip edilir. Tier 2: 100 MW alti santraller kaynak ve bolge bazinda toplu takip edilir. Kapsama orani her zaman gosterilir.")

# ============================================================
# 1) SANTRAL KAYIT DEFTERI
# ============================================================
SANTRALLER = [
    {"ad": "Ataturk Baraji", "il": "Sanliurfa", "tip": "HES", "guc_mw": 2405, "bolge": "Guneydogu"},
    {"ad": "Karakaya Baraji", "il": "Diyarbakir", "tip": "HES", "guc_mw": 1800, "bolge": "Guneydogu"},
    {"ad": "Keban Baraji", "il": "Elazig", "tip": "HES", "guc_mw": 1330, "bolge": "Dogu"},
    {"ad": "Deriner Baraji", "il": "Artvin", "tip": "HES", "guc_mw": 670, "bolge": "Dogu"},
    {"ad": "Yusufeli Baraji", "il": "Artvin", "tip": "HES", "guc_mw": 558, "bolge": "Dogu"},
    {"ad": "Hamitabat", "il": "Kirklareli", "tip": "GAZ", "guc_mw": 1120, "bolge": "Marmara"},
    {"ad": "Gebze (ENKA)", "il": "Kocaeli", "tip": "GAZ", "guc_mw": 1540, "bolge": "Marmara"},
    {"ad": "Izmir (ENKA)", "il": "Izmir", "tip": "GAZ", "guc_mw": 1520, "bolge": "Ege"},
    {"ad": "Adapazari (ENKA)", "il": "Sakarya", "tip": "GAZ", "guc_mw": 820, "bolge": "Marmara"},
    {"ad": "Ankara (Baymina)", "il": "Ankara", "tip": "GAZ", "guc_mw": 770, "bolge": "Ic Anadolu"},
    {"ad": "Afsin-Elbistan A+B", "il": "K.Maras", "tip": "KOMUR", "guc_mw": 2800, "bolge": "Akdeniz"},
    {"ad": "Soma Termik", "il": "Manisa", "tip": "KOMUR", "guc_mw": 990, "bolge": "Ege"},
    {"ad": "Can Termik", "il": "Canakkale", "tip": "KOMUR", "guc_mw": 660, "bolge": "Marmara"},
    {"ad": "Zonguldak (Eren)", "il": "Zonguldak", "tip": "KOMUR", "guc_mw": 2790, "bolge": "Karadeniz"},
    {"ad": "Canakkale RES Bolgesi", "il": "Canakkale", "tip": "RES", "guc_mw": 800, "bolge": "Marmara"},
    {"ad": "Erciyes RES", "il": "Kayseri", "tip": "RES", "guc_mw": 150, "bolge": "Ic Anadolu"},
    {"ad": "Soma RES", "il": "Manisa", "tip": "RES", "guc_mw": 240, "bolge": "Ege"},
    {"ad": "Karapinar GES", "il": "Konya", "tip": "GES", "guc_mw": 1350, "bolge": "Ic Anadolu"},
    {"ad": "Kalyon GES", "il": "Konya", "tip": "GES", "guc_mw": 1000, "bolge": "Ic Anadolu"},
]

TIER2_TOPLU = [
    {"tip": "RES", "bolge": "Ege", "adet": 142, "toplam_guc_mw": 1850, "arizali_mw": 45},
    {"tip": "RES", "bolge": "Marmara", "adet": 118, "toplam_guc_mw": 1620, "arizali_mw": 30},
    {"tip": "RES", "bolge": "Ic Anadolu", "adet": 96, "toplam_guc_mw": 980, "arizali_mw": 12},
    {"tip": "GES", "bolge": "Ic Anadolu", "adet": 1250, "toplam_guc_mw": 4200, "arizali_mw": 20},
    {"tip": "GES", "bolge": "Akdeniz", "adet": 890, "toplam_guc_mw": 2800, "arizali_mw": 15},
    {"tip": "GES", "bolge": "Ege", "adet": 640, "toplam_guc_mw": 1900, "arizali_mw": 10},
    {"tip": "HES", "bolge": "Karadeniz", "adet": 210, "toplam_guc_mw": 1450, "arizali_mw": 60},
    {"tip": "HES", "bolge": "Dogu", "adet": 180, "toplam_guc_mw": 1100, "arizali_mw": 25},
    {"tip": "BIO/JEO", "bolge": "Tum Turkiye", "adet": 95, "toplam_guc_mw": 1150, "arizali_mw": 5},
]

df_t1 = pd.DataFrame(SANTRALLER)
df_t2 = pd.DataFrame(TIER2_TOPLU)

# ============================================================
# 2) EPIAS - GERCEK ZAMANLI URETIM (rt-gen)
# ============================================================
@st.cache_data(ttl=900)
def epias_rt_gen(gun=2):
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

rt_df, rt_mesaj = epias_rt_gen()
st.caption(f"Veri kaynagi: EPIAS rt-gen | {rt_mesaj}")

st.markdown("### Canli Uretim - Kaynak Bazli")
if rt_df is not None and len(rt_df) > 0:
    st.dataframe(rt_df.tail(24), use_container_width=True, hide_index=True)
    sayisal = rt_df.select_dtypes(include=[np.number])
    if len(sayisal.columns) > 0:
        st.metric("Son Saat Toplam Uretim", f"{sayisal.iloc[-1].sum():,.0f} MW")
else:
    st.markdown('<div class="enertiks-kutu kutu-gri">Canli uretim cekilemedi. Asagidaki tablo statik kurulu guc ve Tier 2 toplami ile calisiyor. Secrets / rt-gen duzeltildiginde canli veri buraya dusecek.</div>', unsafe_allow_html=True)

# ============================================================
# 3) KAPSAMA ORANI
# ============================================================
st.markdown("### Kapsama Orani")
tier1_guc = df_t1["guc_mw"].sum()
tier2_guc = df_t2["toplam_guc_mw"].sum()
toplam_kurulu = tier1_guc + tier2_guc
kapsama = tier1_guc / toplam_kurulu * 100 if toplam_kurulu > 0 else 0

c1, c2, c3, c4 = st.columns(4)
c1.metric("Tier 1 Kurulu Guc", f"{tier1_guc:,.0f} MW")
c2.metric("Tier 2 Kurulu Guc", f"{tier2_guc:,.0f} MW")
c3.metric("Toplam (Bu Sayfada)", f"{toplam_kurulu:,.0f} MW")
c4.metric("Tier 1 Kapsama", f"%{kapsama:.1f}")

if kapsama < 70:
    st.markdown(f'<div class="enertiks-kutu kutu-uyari">Kapsama %{kapsama:.1f} - Dusuk. Tier 1 listesi uretimin yarisini bile gormuyor. Tier 1 listesine santral eklenmesi gerekir.</div>', unsafe_allow_html=True)
elif kapsama < 85:
    st.markdown(f'<div class="enertiks-kutu kutu-bilgi">Kapsama %{kapsama:.1f} - Idare eder. Fiyat tahmininde Tier 2 toplami mutlaka kullanilmalidir.</div>', unsafe_allow_html=True)
else:
    st.markdown(f'<div class="enertiks-kutu kutu-basarili">Kapsama %{kapsama:.1f} - Iyi. Tier 1 uretimin buyuk kismini goruyor, Tier 2 de toplu olarak dahil.</div>', unsafe_allow_html=True)

kaynak_ozet = []
for tip in ["HES", "GAZ", "KOMUR", "RES", "GES"]:
    t1 = df_t1[df_t1["tip"] == tip]["guc_mw"].sum()
    t2 = df_t2[df_t2["tip"] == tip]["toplam_guc_mw"].sum()
    top = t1 + t2
    kap = (t1 / top * 100) if top > 0 else 0
    kaynak_ozet.append({"Kaynak": tip, "Tier 1 (MW)": f"{t1:,.0f}", "Tier 2 Toplu (MW)": f"{t2:,.0f}", "Toplam (MW)": f"{top:,.0f}", "Tier 1 Kapsama %": round(kap, 1)})
st.markdown("#### Kaynak Bazinda Kapsama")
st.dataframe(pd.DataFrame(kaynak_ozet), use_container_width=True, hide_index=True)
st.caption("Ornek: GES tarafinda Tier 1'de 2.350 MW var, Tier 2'de 8.900 MW var. En buyuk 10 GES alinirsa gunes uretiminin buyuk kismi kacirilir. Bu nedenle GES toplu takip edilir.")

# ============================================================
# 4) TIER 1 TABLOSU
# ============================================================
st.markdown("### Tier 1 - Buyuk Santraller (Tek Tek Takip)")
st.caption("Durum sutunu su an ornek veridir. Faz 1b'de Piyasa Mesaj Sistemi'ne baglanip gercek ariza / bakim bilgisi cekilecektir.")

def durum_rozeti(ad):
    if ad == "Afsin-Elbistan A+B":
        return '<span class="enertiks-badge badge-bakim">PLANLI BAKIM</span>'
    if ad == "Soma Termik":
        return '<span class="enertiks-badge badge-ariza">ARIZA - 120 MW KAYIP</span>'
    return '<span class="enertiks-badge badge-normal">NORMAL</span>'

kf_map = {"HES": 0.45, "GAZ": 0.55, "KOMUR": 0.70, "RES": 0.30, "GES": 0.15}
df_t1["Tahmini Uretim (MW)"] = df_t1.apply(lambda r: r["guc_mw"] * kf_map.get(r["tip"], 0.4), axis=1)
df_t1["Kapasite Kullanim %"] = (df_t1["Tahmini Uretim (MW)"] / df_t1["guc_mw"] * 100).round(1)
df_t1["Durum Rozet"] = df_t1["ad"].apply(durum_rozeti)

sec_tip = st.multiselect("Kaynak Filtrele", options=sorted(df_t1["tip"].unique()), default=sorted(df_t1["tip"].unique()))
sec_bolge = st.multiselect("Bolge Filtrele", options=sorted(df_t1["bolge"].unique()), default=sorted(df_t1["bolge"].unique()))
filtreli = df_t1[(df_t1["tip"].isin(sec_tip)) & (df_t1["bolge"].isin(sec_bolge))]

satirlar = ""
for _, r in filtreli.iterrows():
    satirlar += f"<tr><td>{r['ad']}</td><td>{r['il']}</td><td>{r['tip']}</td><td>{r['bolge']}</td><td>{r['guc_mw']:,.0f}</td><td>{r['Tahmini Uretim (MW)']:,.0f}</td><td>%{r['Kapasite Kullanim %']:.1f}</td><td>{r['Durum Rozet']}</td></tr>"
st.markdown(f"""
<table>
<thead><tr><th>Santral</th><th>Il</th><th>Kaynak</th><th>Bolge</th><th>Kurulu Guc (MW)</th><th>Tahmini Uretim (MW)</th><th>Kapasite Kullanim</th><th>Durum</th></tr></thead>
<tbody>{satirlar}</tbody>
</table>
""", unsafe_allow_html=True)

# ============================================================
# 5) TIER 2 TABLOSU
# ============================================================
st.markdown("### Tier 2 - Kucuk Santraller (Toplu Takip)")
st.caption("Tek tek gosterilmez, ancak toplama dahil edilir. Bu tablo olmazsa kapsama orani yaniltici olur.")
df_t2["Kalan Guc (MW)"] = df_t2["toplam_guc_mw"] - df_t2["arizali_mw"]
df_t2["Ariza %"] = (df_t2["arizali_mw"] / df_t2["toplam_guc_mw"] * 100).round(2)
satirlar2 = ""
for _, r in df_t2.iterrows():
    satirlar2 += f"<tr><td>{r['tip']}</td><td>{r['bolge']}</td><td>{r['adet']}</td><td>{r['toplam_guc_mw']:,.0f}</td><td>{r['arizali_mw']:,.0f}</td><td>{r['Kalan Guc (MW)']:,.0f}</td><td>%{r['Ariza %']:.2f}</td></tr>"
st.markdown(f"""
<table>
<thead><tr><th>Kaynak</th><th>Bolge</th><th>Santral Adedi</th><th>Toplam Guc (MW)</th><th>Arizali (MW)</th><th>Kalan Guc (MW)</th><th>Ariza %</th></tr></thead>
<tbody>{satirlar2}</tbody>
</table>
""", unsafe_allow_html=True)
toplam_ariza = df_t2["arizali_mw"].sum() + 120
st.markdown(f'<div class="enertiks-kutu kutu-bilgi">Toplam arizali / bakimdaki guc (Tier 1 + Tier 2): {toplam_ariza:,.0f} MW. 1.000 MW uzeri kayip, fiyatin marjinalini etkiler.</div>', unsafe_allow_html=True)

# ============================================================
# 6) EMTIA
# ============================================================
st.markdown("### Emtia Fiyatlari - Santrallerin Yakiti")
st.caption("Faz 2'de bu fiyatlar Akilli modele girecektir. Su an sadece gosterim amacli, tahmin icermez.")
e1, e2, e3 = st.columns(3)
e1.metric("Dogalgaz - EPIAS Spot", "1.250 TL/MWh")
e2.metric("Ithal Komur - API2", "95 $/ton")
e3.metric("Marjinal Gaz Maliyeti", "2.850 TL/MWh")
st.markdown('<div class="enertiks-kutu kutu-gri">Marjinal maliyet mantigi: Bir gaz santrali 1 MWh uretmek icin yaklasik 1,9 MWh gaz yakar. Gaz 1.500 TL/MWh ise elektrik maliyeti 2.850 TL/MWh olur. PTF bu seviyenin altina kolay inmez. Gaz fiyati artarsa PTF tabani da artar.</div>', unsafe_allow_html=True)
st.markdown("---")
st.caption("Siradaki adim (Faz 1b): Piyasa Mesaj Sistemi baglanip Durum sutunu gercek ariza / bakim ile doldurulacak, rt-gen gercek uretimi bu tabloya yazilacak.")