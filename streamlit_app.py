"""
Dashboard Business Intelligence: Maven Roasters
Menjawab tiga pertanyaan bisnis di proposal (tren & jam sibuk, produk & segmentasi, proyeksi).

Sumber data (semua dihasilkan oleh pipeline_bi_maven_roasters.ipynb):
  output/maven_dw.db   -> star schema (fact_sales + 4 dimensi)
  output/csv/*.csv     -> hasil K-Means, forecast SARIMA, log, dan ringkasan model

Jalankan lokal:  streamlit run streamlit_app.py
"""
import math
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).parent
DB_PATH = ROOT / "output" / "maven_dw.db"
CSV_DIR = ROOT / "output" / "csv"

st.set_page_config(page_title="Maven Roasters BI", page_icon="☕", layout="wide")

WARNA_CABANG = {"Astoria": "#2b6cb0", "Hell's Kitchen": "#c05621", "Lower Manhattan": "#2f855a"}
NAMA_HARI = {1: "Senin", 2: "Selasa", 3: "Rabu", 4: "Kamis", 5: "Jumat", 6: "Sabtu", 7: "Minggu"}
ID_BULAN = {1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr", 5: "Mei", 6: "Jun",
            7: "Jul", 8: "Agu", 9: "Sep", 10: "Okt", 11: "Nov", 12: "Des"}

FILE_WAJIB = ["segmentasi_produk.csv", "kmeans_pemilihan_k.csv", "forecast_semua_cabang.csv",
              "metrik_model_semua_cabang.csv", "proyeksi_semua_cabang.csv", "ringkasan_model.csv",
              "log_jumlah_baris.csv", "log_cleansing.csv"]


def usd(x, desimal=0):
    return f"${x:,.{desimal}f}"


def label_bulan(periode):
    return f"{ID_BULAN[int(periode[5:])]} {periode[:4]}"


# ------------------------------------------------------------------ pemuatan data
def cek_file():
    hilang = [] if DB_PATH.exists() else ["output/maven_dw.db"]
    hilang += [f"output/csv/{f}" for f in FILE_WAJIB if not (CSV_DIR / f).exists()]
    if hilang:
        st.error("File hasil pipeline belum lengkap: " + ", ".join(hilang))
        st.info("Jalankan `pipeline_bi_maven_roasters.ipynb` dari atas sampai bawah (menu Run All) "
                "untuk membuat folder `output/`, lalu muat ulang halaman ini.")
        st.stop()


@st.cache_data(show_spinner="Memuat data warehouse...")
def muat_fakta():
    """Gabungkan fact_sales dengan semua dimensi (satu baris = satu lini item)."""
    with sqlite3.connect(DB_PATH) as con:
        d = pd.read_sql("""
            SELECT f.transaction_id, f.order_id, f.transaction_qty AS qty, f.unit_price,
                   f.total_revenue AS revenue,
                   p.product_id, p.product_category AS kategori, p.product_type AS tipe,
                   p.product_detail AS produk,
                   s.store_location AS cabang,
                   dd.calendar_date AS tanggal, dd.day_of_week_num AS hari_ke, dd.is_weekend,
                   t.hour_of_day AS jam
            FROM fact_sales f
            JOIN dim_product p ON f.product_id = p.product_id
            JOIN dim_store   s ON f.store_id   = s.store_id
            JOIN dim_date   dd ON f.date_key   = dd.date_key
            JOIN dim_time    t ON f.time_key   = t.time_key""", con)
    d["tanggal"] = pd.to_datetime(d["tanggal"])
    d["is_weekend"] = d["is_weekend"].astype(bool)
    d["periode"] = d["tanggal"].dt.strftime("%Y-%m")
    for k in ("kategori", "tipe", "produk", "cabang"):
        d[k] = d[k].astype("category")
    return d


@st.cache_data
def muat_csv(nama, **kw):
    return pd.read_csv(CSV_DIR / nama, **kw)


@st.cache_data
def muat_ringkasan():
    return dict(muat_csv("ringkasan_model.csv").values)


@st.cache_data
def muat_forecast():
    f = pd.read_csv(CSV_DIR / "forecast_semua_cabang.csv", index_col=0, parse_dates=True)
    f.index.name = "tanggal"
    long = f.reset_index().melt(id_vars="tanggal", var_name="kol", value_name="nilai").dropna(subset=["nilai"])
    long[["cabang", "target", "jenis"]] = long["kol"].str.split("|", expand=True)
    return long.drop(columns="kol")


@st.cache_data
def ukuran_tabel():
    with sqlite3.connect(DB_PATH) as con:
        return pd.DataFrame(
            [(t, con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
             for t in ["fact_sales", "dim_product", "dim_store", "dim_date", "dim_time", "stg_sales"]],
            columns=["tabel", "jumlah_baris"])


cek_file()
data = muat_fakta()
ring = muat_ringkasan()
CABANG_SEMUA = sorted(data["cabang"].cat.categories)

# ------------------------------------------------------------------ sidebar (filter)
st.sidebar.title("☕ Maven Roasters")
st.sidebar.caption("Filter berlaku untuk tab 1 dan 2, dan untuk ringkasan KPI di atas.")
cabang_pilih = st.sidebar.multiselect("Cabang", CABANG_SEMUA, default=CABANG_SEMUA)
tgl_min, tgl_maks = data["tanggal"].min().date(), data["tanggal"].max().date()
rentang = st.sidebar.date_input("Rentang tanggal", value=(tgl_min, tgl_maks), min_value=tgl_min, max_value=tgl_maks)
peak_awal0, peak_akhir0 = int(ring.get("PEAK_MULAI", 7)), int(ring.get("PEAK_SELESAI", 10))
peak_awal, peak_akhir = st.sidebar.select_slider(
    "Jam sibuk pagi", options=list(range(int(ring.get("JAM_BUKA", 6)), int(ring.get("JAM_TUTUP", 21)) + 1)),
    value=(peak_awal0, peak_akhir0), help="Jam selesai tidak termasuk. Bawaan proposal: 07.00-09.59.")
if peak_akhir <= peak_awal:
    peak_akhir = peak_awal + 1
st.sidebar.caption(f"Jam sibuk yang dipakai: {peak_awal:02d}.00-{peak_akhir - 1:02d}.59")
st.sidebar.divider()
st.sidebar.caption("Data: Coffee Shop Sales (Maven Analytics), Januari-Juni 2023. "
                   "Semua angka dibaca dari hasil pipeline di folder `output/`.")

if not cabang_pilih:
    st.warning("Pilih minimal satu cabang di sidebar.")
    st.stop()
if not isinstance(rentang, (tuple, list)) or len(rentang) != 2:
    st.info("Pilih tanggal akhir rentang di sidebar.")
    st.stop()

d = data[data["cabang"].isin(cabang_pilih)
         & (data["tanggal"] >= pd.Timestamp(rentang[0])) & (data["tanggal"] <= pd.Timestamp(rentang[1]))].copy()
d["cabang"] = d["cabang"].cat.remove_unused_categories()
if d.empty:
    st.warning("Tidak ada data untuk filter ini.")
    st.stop()

# ------------------------------------------------------------------ header + KPI
st.title("Analisis Penjualan dan Operasional Maven Roasters")
st.caption(f"{d['tanggal'].min():%d %b %Y} sampai {d['tanggal'].max():%d %b %Y} | "
           f"{', '.join(cabang_pilih)} | transaksi = struk unik (`order_id`)")

rev, unit, n_struk = d["revenue"].sum(), d["qty"].sum(), d["order_id"].nunique()
k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Total Revenue", usd(rev))
k2.metric("Total Unit Terjual", f"{unit:,.0f}")
k3.metric("Total Transaksi (struk)", f"{n_struk:,.0f}")
k4.metric("Avg Transaction Value", usd(rev / n_struk, 2))
k5.metric("Avg Basket Size", f"{unit / n_struk:.2f} unit")

t1, t2, t3, t4 = st.tabs(["1 · Tren dan jam sibuk", "2 · Produk dan segmentasi",
                          "3 · Proyeksi dan kebutuhan", "Pipeline dan kualitas data"])

# ================================================================== TAB 1
with t1:
    st.subheader("Pertanyaan 1: tren pendapatan, jam sibuk, dan hari sibuk")
    st.caption("Bagaimana tren pendapatan bulanan di tiga cabang, dan kapan jam serta hari sibuk memuncak "
               "di tiap cabang untuk menentukan prioritas promosi dan jadwal barista?")

    # ---- tren bulanan
    c1, c2 = st.columns(2)
    metrik = c1.radio("Metrik", ["Revenue (USD)", "Transaksi (struk)", "Unit"], horizontal=True, key="m1")
    mode = c2.radio("Tampilan", ["Rata-rata per hari", "Total bulanan"], horizontal=True, key="mode1",
                    help="Rata-rata per hari lebih adil karena jumlah hari tiap bulan berbeda.")
    agg = {"Revenue (USD)": ("revenue", "sum"), "Transaksi (struk)": ("order_id", "nunique"), "Unit": ("qty", "sum")}[metrik]
    g = d.groupby(["periode", "cabang"], observed=True).agg(nilai=agg, hari=("tanggal", "nunique")).reset_index()
    g["per_hari"] = g["nilai"] / g["hari"]
    g["bulan"] = g["periode"].map(label_bulan)
    urutan_bulan = [label_bulan(p) for p in sorted(g["periode"].unique())]
    y = "per_hari" if mode == "Rata-rata per hari" else "nilai"
    fig = px.line(g, x="bulan", y=y, color="cabang", markers=True, color_discrete_map=WARNA_CABANG,
                  category_orders={"bulan": urutan_bulan},
                  labels={y: f"{metrik} ({mode.lower()})", "bulan": "", "cabang": "Cabang"})
    fig.update_layout(height=380, margin=dict(t=30, b=10), legend_title_text="")
    st.plotly_chart(fig, width="stretch")

    pivot_total = g.pivot(index="periode", columns="cabang", values="nilai")
    mom = (pivot_total.pct_change() * 100).round(1)
    mom.index = [label_bulan(p) for p in mom.index]
    with st.expander("Pertumbuhan bulanan / MoM (%), KPI 6"):
        st.dataframe(mom.iloc[1:], width="stretch")
        st.caption("Pertumbuhan dihitung dari total bulanan. Bulan yang lebih pendek (misalnya Februari, 28 hari) "
                   "tampak turun walau per harinya naik, jadi baca bersama grafik rata-rata per hari. "
                   "Bulan yang terpotong filter tanggal juga akan terlihat lebih kecil.")

    # ---- ringkasan per cabang
    per_cabang = d.groupby("cabang", observed=True).agg(
        revenue=("revenue", "sum"), transaksi=("order_id", "nunique"), hari=("tanggal", "nunique"),
        unit=("qty", "sum"))
    per_cabang["transaksi_per_hari"] = per_cabang["transaksi"] / per_cabang["hari"]
    per_cabang["atv"] = per_cabang["revenue"] / per_cabang["transaksi"]
    per_cabang["persen_revenue"] = 100 * per_cabang["revenue"] / per_cabang["revenue"].sum()

    mask_peak = d["jam"].between(peak_awal, peak_akhir - 1)
    peak = pd.DataFrame({
        "pct_trx_peak": 100 * d[mask_peak].groupby("cabang", observed=True)["order_id"].nunique()
                            / d.groupby("cabang", observed=True)["order_id"].nunique(),
        "pct_rev_peak": 100 * d[mask_peak].groupby("cabang", observed=True)["revenue"].sum()
                          / d.groupby("cabang", observed=True)["revenue"].sum()}).fillna(0)

    ringkas = per_cabang.join(peak)[["revenue", "persen_revenue", "transaksi", "transaksi_per_hari", "atv",
                                     "pct_trx_peak", "pct_rev_peak"]]
    ringkas.columns = ["Revenue (USD)", "% revenue jaringan", "Transaksi", "Transaksi/hari", "ATV (USD)",
                       "% transaksi jam sibuk", "% revenue jam sibuk (KPI 8)"]
    st.markdown("**Ringkasan per cabang**")
    st.dataframe(ringkas.round(1), width="stretch")

    # ---- jam & hari
    st.markdown("### Kapan jam dan hari sibuk memuncak?")
    n_hari_ke = d.groupby("hari_ke")["tanggal"].nunique()
    peta = (d.groupby(["hari_ke", "jam"])["order_id"].nunique().unstack(fill_value=0)
              .div(n_hari_ke, axis=0).sort_index())
    figh = px.imshow(peta.values, x=[f"{j:02d}" for j in peta.columns], y=[NAMA_HARI[i] for i in peta.index],
                     aspect="auto", color_continuous_scale="YlOrRd",
                     labels=dict(x="Jam", y="Hari", color="Transaksi/hari"))
    figh.update_layout(height=330, margin=dict(t=30, b=10),
                       title="Rata-rata transaksi per jam menurut hari (cabang terpilih digabung)")
    st.plotly_chart(figh, width="stretch")

    nd = d.groupby(["cabang", "is_weekend"], observed=True)["tanggal"].nunique().rename("n_hari").reset_index()
    jam = (d.groupby(["cabang", "is_weekend", "jam"], observed=True)["order_id"].nunique().rename("trx")
             .reset_index().merge(nd, on=["cabang", "is_weekend"]))
    jam["per_hari"] = jam["trx"] / jam["n_hari"]
    jam["tipe_hari"] = np.where(jam["is_weekend"], "Akhir pekan", "Hari kerja")
    figj = px.line(jam, x="jam", y="per_hari", color="cabang", facet_col="tipe_hari", markers=True,
                   color_discrete_map=WARNA_CABANG,
                   labels={"per_hari": "Transaksi per jam per hari", "jam": "Jam", "cabang": "Cabang", "tipe_hari": ""})
    figj.update_layout(height=340, margin=dict(t=40, b=10), legend_title_text="")
    figj.add_vrect(x0=peak_awal - 0.5, x1=peak_akhir - 0.5, fillcolor="orange", opacity=0.12, line_width=0,
                   row="all", col="all")
    figj.for_each_annotation(lambda a: a.update(text=a.text.split("=")[-1]))
    st.plotly_chart(figj, width="stretch")

    ch1, ch2 = st.columns(2)
    hari_cab = (d.groupby(["cabang", "hari_ke"], observed=True)["order_id"].nunique().rename("trx").reset_index()
                  .merge(n_hari_ke.rename("n_hari").reset_index(), on="hari_ke"))
    hari_cab["per_hari"] = hari_cab["trx"] / hari_cab["n_hari"]
    hari_cab["hari"] = hari_cab["hari_ke"].map(NAMA_HARI)
    figd = px.bar(hari_cab.sort_values("hari_ke"), x="hari", y="per_hari", color="cabang", barmode="group",
                  color_discrete_map=WARNA_CABANG, labels={"per_hari": "Transaksi per hari", "hari": "", "cabang": ""})
    figd.update_layout(height=320, margin=dict(t=30, b=10), title="Rata-rata transaksi per hari menurut nama hari")
    ch1.plotly_chart(figd, width="stretch")
    figp = px.bar(peak.rename(columns={"pct_trx_peak": "% transaksi", "pct_rev_peak": "% revenue"}).reset_index().melt(id_vars="cabang", var_name="ukuran", value_name="persen"),
                  x="cabang", y="persen", color="ukuran", barmode="group", text_auto=".1f",
                  labels={"persen": "%", "cabang": "", "ukuran": ""})
    figp.update_layout(height=320, margin=dict(t=30, b=10),
                       title=f"Kontribusi jam sibuk {peak_awal:02d}.00-{peak_akhir - 1:02d}.59")
    ch2.plotly_chart(figp, width="stretch")

    top3 = (jam.sort_values("per_hari", ascending=False).groupby(["cabang", "tipe_hari"], observed=True).head(3)
              .sort_values(["cabang", "tipe_hari", "per_hari"], ascending=[True, True, False]))
    with st.expander("3 jam tersibuk per cabang"):
        st.dataframe(top3[["cabang", "tipe_hari", "jam", "per_hari"]].rename(
            columns={"per_hari": "transaksi per jam per hari"}).round(1).reset_index(drop=True), width="stretch")

    # ---- insight otomatis
    st.markdown("### Temuan dan rekomendasi")
    rd = d.groupby(["periode", "cabang"], observed=True).agg(r=("revenue", "sum"), h=("tanggal", "nunique"))
    rev_hari = (rd["r"] / rd["h"]).unstack()
    teks = []
    if len(rev_hari) >= 2:
        naik = ((rev_hari.iloc[-1] / rev_hari.iloc[0] - 1) * 100).round(0)
        awal, akhir = label_bulan(rev_hari.index[0]), label_bulan(rev_hari.index[-1])
        teks.append(f"Revenue rata-rata per hari dari {awal} ke {akhir}: " +
                    ", ".join(f"{c} {v:+.0f}%" for c, v in naik.items()) +
                    f". Pertumbuhan tertinggi di **{naik.idxmax()}**, terendah di **{naik.idxmin()}**.")
    if len(per_cabang) > 1:
        terendah = per_cabang["transaksi_per_hari"].idxmin()
        teks.append(f"**{terendah}** punya transaksi per hari paling sedikit "
                    f"({per_cabang.loc[terendah, 'transaksi_per_hari']:.0f}, rata-rata cabang lain "
                    f"{per_cabang['transaksi_per_hari'].drop(terendah).mean():.0f}), kandidat prioritas promosi "
                    f"penambah jumlah pelanggan.")
    jam_total = d.groupby("jam")["order_id"].nunique() / d["tanggal"].nunique()
    jam_puncak = jam_total.sort_values(ascending=False).head(3).index.sort_values()
    teks.append("Jam paling ramai (semua cabang terpilih): " + ", ".join(f"{j:02d}.00" for j in jam_puncak) + ".")
    wk_ = d.groupby("is_weekend").agg(t=("order_id", "nunique"), h=("tanggal", "nunique"))
    wk = wk_["t"] / wk_["h"]
    if len(wk) == 2:
        teks.append(f"Transaksi per hari: hari kerja {wk[False]:.0f} vs akhir pekan {wk[True]:.0f} "
                    f"(selisih {abs(wk[True] / wk[False] - 1) * 100:.1f}%).")
    if len(peak):
        tertinggi = peak["pct_rev_peak"].idxmax()
        teks.append(f"Jam {peak_awal:02d}.00-{peak_akhir - 1:02d}.59 menyumbang {peak['pct_rev_peak'].min():.1f}% sampai "
                    f"{peak['pct_rev_peak'].max():.1f}% revenue; paling bergantung pada pagi: **{tertinggi}**.")
    st.success("\n\n".join(f"- {t}" for t in teks))
    st.info("**Rekomendasi:** tambah barista di jam puncak pagi dan kurangi staf saat transaksi per jam rendah "
            "(lihat grafik jam di atas). Arahkan promosi di luar jam sibuk ke cabang dengan transaksi per hari terendah.")

# ================================================================== TAB 2
with t2:
    st.subheader("Pertanyaan 2: produk unggulan, pengelompokan SKU, dan bundling")
    st.caption("Kategori dan produk apa yang menyumbang pendapatan terbesar, dan bagaimana pengelompokan SKU "
               "untuk menentukan produk unggulan maupun paket bundling?")

    # ---- kontribusi
    kat = d.groupby("kategori", observed=True)["revenue"].sum().sort_values(ascending=False).reset_index()
    kat["persen"] = 100 * kat["revenue"] / kat["revenue"].sum()
    top_n = st.slider("Jumlah produk teratas", 5, 20, 10, key="topn")
    prod = d.groupby("produk", observed=True)["revenue"].sum().sort_values(ascending=False).reset_index()
    prod["persen"] = 100 * prod["revenue"] / prod["revenue"].sum()

    a, b = st.columns(2)
    figk = px.bar(kat.sort_values("revenue"), x="revenue", y="kategori", orientation="h",
                  text=kat.sort_values("revenue")["persen"].map(lambda v: f"{v:.1f}%"),
                  labels={"revenue": "Revenue (USD)", "kategori": ""}, title="Revenue per kategori (KPI 7)")
    figk.update_layout(height=380, margin=dict(t=40, b=10))
    a.plotly_chart(figk, width="stretch")
    pt = prod.head(top_n).sort_values("revenue")
    figt = px.bar(pt, x="revenue", y="produk", orientation="h", text=pt["persen"].map(lambda v: f"{v:.2f}%"),
                  labels={"revenue": "Revenue (USD)", "produk": ""}, title=f"{top_n} produk teratas")
    figt.update_layout(height=380, margin=dict(t=40, b=10))
    b.plotly_chart(figt, width="stretch")

    c, e = st.columns(2)
    prod["kumulatif"] = prod["revenue"].cumsum() / prod["revenue"].sum() * 100
    prod["peringkat"] = np.arange(1, len(prod) + 1)
    n80 = int((prod["kumulatif"] < 80).sum() + 1)
    figpa = px.line(prod, x="peringkat", y="kumulatif", labels={"peringkat": "Peringkat SKU", "kumulatif": "% revenue kumulatif"},
                    title=f"Pareto: {n80} dari {len(prod)} SKU menghasilkan 80% revenue")
    figpa.add_hline(y=80, line_dash="dash", line_color="red")
    figpa.update_layout(height=340, margin=dict(t=40, b=10))
    c.plotly_chart(figpa, width="stretch")
    figtm = px.treemap(d.groupby(["kategori", "tipe"], observed=True)["revenue"].sum().reset_index(),
                       path=["kategori", "tipe"], values="revenue", title="Peta kontribusi: kategori dan tipe produk")
    figtm.update_layout(height=340, margin=dict(t=40, b=10))
    e.plotly_chart(figtm, width="stretch")

    # ---- K-Means
    st.markdown("### Pengelompokan SKU (K-Means)")
    seg = muat_csv("segmentasi_produk.csv")
    seg_k = muat_csv("kmeans_pemilihan_k.csv")
    prof = seg.groupby("klaster").agg(jumlah_sku=("product_id", "count"), unit_per_sku=("total_unit", "mean"),
                                      harga_rata2=("harga_rata2", "mean"), revenue=("total_revenue", "sum"))
    prof["persen_revenue"] = 100 * prof["revenue"] / prof["revenue"].sum()

    # nama klaster otomatis dari profil (heuristik); nomor klaster bisa berubah kalau K atau data berubah
    id_inti = prof["persen_revenue"].idxmax()
    nama = {id_inti: "Produk inti (unggulan)"}
    for k, r in prof.drop(index=id_inti).iterrows():
        if r["jumlah_sku"] <= 2:
            nama[k] = "Outlier premium"
        elif r["unit_per_sku"] >= 0.25 * prof.loc[id_inti, "unit_per_sku"]:     # volume jauh di atas produk lambat
            nama[k] = "Pelengkap volume tinggi"
        elif r["harga_rata2"] >= 5 * seg["harga_rata2"].median():
            nama[k] = "Niche premium"
        else:
            nama[k] = "Produk lambat"
    seg["segmen"] = seg["klaster"].map(lambda k: f"Klaster {k}: {nama[k]}")
    prof["segmen"] = [f"Klaster {k}: {nama[k]}" for k in prof.index]

    m1, m2, m3 = st.columns(3)
    m1.metric("Jumlah klaster (K)", int(float(ring["K_FINAL"])))
    m2.metric("Silhouette Score (KPI 9)", f"{float(ring['silhouette_score']):.3f}")
    m3.metric("Fitur", "unit, revenue, harga")
    st.caption("Klaster dihitung di notebook dari seluruh periode dan seluruh cabang, jadi tidak mengikuti filter sidebar. "
               "Nama klaster dibuat otomatis dari profilnya (heuristik) dan bisa berbeda kalau K atau data berubah.")

    ka, kb = st.columns(2)
    log_axis = ka.checkbox("Skala logaritmik", value=False)
    figs = px.scatter(seg, x="total_unit", y="total_revenue", color="segmen",
                      hover_data=["product_detail", "product_category", "harga_rata2"],
                      log_x=log_axis, log_y=log_axis,
                      labels={"total_unit": "Total unit terjual", "total_revenue": "Total revenue (USD)", "segmen": ""})
    figs.update_layout(height=400, margin=dict(t=30, b=10), legend=dict(orientation="h", y=-0.25))
    ka.plotly_chart(figs, width="stretch")
    figk2 = px.line(seg_k, x="K", y="silhouette", markers=True, title="Silhouette Score per K",
                    labels={"silhouette": "Silhouette"})
    figk2.add_vline(x=int(float(ring["K_FINAL"])), line_dash="dash", line_color="red")
    figk2.update_layout(height=190, margin=dict(t=40, b=10))
    kb.plotly_chart(figk2, width="stretch")
    figel = px.line(seg_k, x="K", y="inertia", markers=True, title="Elbow (inertia)")
    figel.update_layout(height=190, margin=dict(t=40, b=10))
    kb.plotly_chart(figel, width="stretch")

    tampil = prof[["segmen", "jumlah_sku", "unit_per_sku", "harga_rata2", "persen_revenue"]].round(1)
    st.dataframe(tampil.set_index("segmen"), width="stretch")
    pilih_seg = st.selectbox("Lihat isi klaster", list(prof["segmen"]))
    st.dataframe(seg[seg["segmen"] == pilih_seg].sort_values("total_revenue", ascending=False)
                 [["product_detail", "product_category", "total_unit", "total_revenue", "harga_rata2"]],
                 width="stretch", hide_index=True)

    # ---- bundling
    st.markdown("### Kandidat bundling: produk yang dibeli dalam struk yang sama")
    unit_bundling = st.radio("Tingkat", ["Kategori", "Tipe produk"], horizontal=True)
    kol = "kategori" if unit_bundling == "Kategori" else "tipe"
    x = d[["order_id", kol]].drop_duplicates()
    x[kol] = x[kol].astype(str)
    n_struk_b = x["order_id"].nunique()
    sup = x.groupby(kol)["order_id"].nunique()
    mm = x.merge(x, on="order_id", suffixes=("_1", "_2"))
    mm = mm[mm[f"{kol}_1"] < mm[f"{kol}_2"]]
    pas = mm.groupby([f"{kol}_1", f"{kol}_2"]).size().rename("jumlah_struk").reset_index()
    pas["persen_struk"] = 100 * pas["jumlah_struk"] / n_struk_b
    pas["lift"] = (pas["jumlah_struk"] / n_struk_b) / (
        (pas[f"{kol}_1"].map(sup) / n_struk_b) * (pas[f"{kol}_2"].map(sup) / n_struk_b))
    pas = pas.sort_values("jumlah_struk", ascending=False).head(10)
    pas["pasangan"] = pas[f"{kol}_1"] + " + " + pas[f"{kol}_2"]
    multi = 100 * (d.groupby("order_id").size() > 1).mean()
    st.caption(f"{multi:.1f}% struk berisi lebih dari satu item. Lift > 1 berarti pasangan dibeli bersama lebih sering "
               f"daripada kebetulan.")
    ba, bb = st.columns([3, 2])
    figb = px.bar(pas.sort_values("jumlah_struk"), x="jumlah_struk", y="pasangan", orientation="h",
                  color="lift", color_continuous_scale="Blues", labels={"jumlah_struk": "Jumlah struk", "pasangan": ""})
    figb.update_layout(height=380, margin=dict(t=20, b=10))
    ba.plotly_chart(figb, width="stretch")
    bb.dataframe(pas[["pasangan", "jumlah_struk", "persen_struk", "lift"]].round(2), width="stretch", hide_index=True)

    # ---- insight
    st.markdown("### Temuan dan rekomendasi")
    teks2 = [f"Empat kategori teratas menyumbang {kat['persen'].head(4).sum():.0f}% revenue "
             f"({', '.join(kat['kategori'].head(4))}).",
             f"Produk teratas: {prod.iloc[0]['produk']} ({prod.iloc[0]['persen']:.2f}%). "
             f"{n80} dari {len(prod)} SKU sudah menghasilkan 80% revenue."]
    inti = prof["persen_revenue"].idxmax()
    teks2.append(f"Klaster inti ({int(prof.loc[inti, 'jumlah_sku'])} SKU) menyumbang "
                 f"{prof.loc[inti, 'persen_revenue']:.1f}% revenue; K = {int(float(ring['K_FINAL']))}, "
                 f"Silhouette {float(ring['silhouette_score']):.3f}.")
    if len(pas):
        teks2.append(f"Pasangan paling sering dibeli bersama: **{pas.iloc[0]['pasangan']}** "
                     f"({int(pas.iloc[0]['jumlah_struk']):,} struk).")
    st.success("\n\n".join(f"- {t}" for t in teks2))
    lambat = [k for k, v in nama.items() if v == "Produk lambat"]
    saran = "**Bundling:** gabungkan minuman inti dengan pasangan teratas di atas (misalnya minuman + pastry)."
    if lambat:
        daftar = ", ".join(seg[seg["klaster"].isin(lambat)].sort_values("total_revenue").head(5)["product_detail"])
        saran += f" **Perampingan menu:** tinjau dulu klaster produk lambat, mulai dari {daftar}."
    st.info(saran)

# ================================================================== TAB 3
with t3:
    st.subheader("Pertanyaan 3: proyeksi transaksi dan pendapatan bulan berikutnya")
    st.caption("Berapa proyeksi volume transaksi dan pendapatan harian/mingguan bulan berikutnya di tiap cabang "
               "sebagai dasar jadwal shift barista dan pengadaan bahan baku?")
    st.caption("Bagian ini memakai hasil SARIMA dari notebook (seluruh periode), jadi tidak mengikuti filter tanggal sidebar.")

    fc = muat_forecast()
    metrik_model = muat_csv("metrik_model_semua_cabang.csv")
    proy = muat_csv("proyeksi_semua_cabang.csv")

    f1, f2 = st.columns(2)
    sel_cab = f1.selectbox("Cabang", ["Semua cabang"] + CABANG_SEMUA, key="cab3")
    sel_tgt = f2.radio("Target", ["transaksi", "revenue"], horizontal=True, key="tgt3")

    sub = fc[fc["target"] == sel_tgt]
    if sel_cab != "Semua cabang":
        sub = sub[sub["cabang"] == sel_cab]
    seri = sub.groupby(["jenis", "tanggal"])["nilai"].sum().reset_index()
    mulai_proyeksi = seri.loc[seri["jenis"] == "proyeksi", "tanggal"].min()
    figf = go.Figure()
    for jenis, warna in [("aktual", "#2d3748"), ("proyeksi", "#e53e3e")]:
        s = seri[seri["jenis"] == jenis]
        figf.add_trace(go.Scatter(x=s["tanggal"], y=s["nilai"], name=jenis, mode="lines", line=dict(color=warna)))
    figf.add_shape(type="line", x0=mulai_proyeksi, x1=mulai_proyeksi, y0=0, y1=1, yref="paper",
                   line=dict(dash="dash", color="gray"))
    figf.update_layout(height=380, margin=dict(t=30, b=10), yaxis_title=f"{sel_tgt} harian",
                       title=f"{sel_tgt.capitalize()} harian: aktual dan proyeksi ({sel_cab})", legend_title_text="")
    st.plotly_chart(figf, width="stretch")

    # ---- ketepatan model
    st.markdown("### Seberapa bisa dipercaya? (KPI 11 dan 12)")
    mt = metrik_model.copy()
    mt["pemenang_MAPE"] = np.where(mt["MAPE_SARIMA_%"] < mt["MAPE_naif_%"], "SARIMA", "Naif")
    menang = int((mt["pemenang_MAPE"] == "SARIMA").sum())
    st.caption(f"Model: SARIMA{ring['SARIMA_ORDER']}x{ring['SARIMA_SEASONAL']}, dilatih sampai {ring['TRAIN_END']} "
               f"dan diuji sesudahnya. SARIMA lebih baik dari baseline naif (mengulang pola 7 hari terakhir) pada "
               f"MAPE di {menang} dari {len(mt)} kombinasi.")
    if sel_cab != "Semua cabang":
        r = mt[(mt["cabang"] == sel_cab) & (mt["target"] == sel_tgt)].iloc[0]
        q1, q2, q3, q4 = st.columns(4)
        q1.metric("MAPE SARIMA", f"{r['MAPE_SARIMA_%']:.1f}%", f"{r['MAPE_SARIMA_%'] - r['MAPE_naif_%']:+.1f} vs naif",
                  delta_color="inverse")
        q2.metric("MAPE naif", f"{r['MAPE_naif_%']:.1f}%")
        q3.metric("RMSE SARIMA", f"{r['RMSE_SARIMA']:,.1f}", f"{r['RMSE_SARIMA'] - r['RMSE_naif']:+,.1f} vs naif",
                  delta_color="inverse")
        q4.metric("RMSE naif", f"{r['RMSE_naif']:,.1f}")
    with st.expander("Tabel metrik semua cabang"):
        st.dataframe(mt.round(1), width="stretch", hide_index=True)

    # ---- proyeksi vs 30 hari terakhir + mingguan
    pr = proy[proy["target"] == sel_tgt]
    if sel_cab != "Semua cabang":
        pr = pr[pr["cabang"] == sel_cab]
    terakhir, depan = pr["rata2_per_hari_30_hari_terakhir"].sum(), pr["rata2_per_hari_proyeksi"].sum()
    z1, z2, z3 = st.columns(3)
    sat = usd if sel_tgt == "revenue" else (lambda v: f"{v:,.0f}")
    z1.metric("Rata-rata per hari, 30 hari terakhir", sat(terakhir))
    z2.metric("Rata-rata per hari, proyeksi", sat(depan), f"{(depan / terakhir - 1) * 100:+.1f}%")
    z3.metric("Total proyeksi periode", sat(pr["total_proyeksi_periode"].sum()))

    rows = []
    for cab, gcab in fc[(fc["jenis"] == "proyeksi") & (fc["target"] == sel_tgt)].groupby("cabang"):
        if sel_cab != "Semua cabang" and cab != sel_cab:
            continue
        s = gcab.set_index("tanggal")["nilai"].sort_index().resample("W-SUN").agg(["sum", "count"])
        s = s[s["count"] == 7]
        rows += [{"minggu_berakhir": t.strftime("%d %b"), "cabang": cab, "proyeksi": v} for t, v in s["sum"].items()]
    if rows:
        figw = px.bar(pd.DataFrame(rows), x="minggu_berakhir", y="proyeksi", color="cabang",
                      color_discrete_map=WARNA_CABANG, barmode="stack",
                      labels={"proyeksi": f"Proyeksi {sel_tgt} mingguan", "minggu_berakhir": "Minggu berakhir (Minggu)"},
                      title="Proyeksi mingguan (hanya minggu penuh Senin-Minggu)")
        figw.update_layout(height=320, margin=dict(t=40, b=10), legend_title_text="")
        st.plotly_chart(figw, width="stretch")

    # ---- kebutuhan barista
    st.markdown("### Dasar jadwal shift barista")
    kapasitas = st.slider("Asumsi kapasitas satu barista (transaksi per jam)", 10, 60, 25, 1,
                          help="Angka ini asumsi yang bisa Anda ganti, bukan hasil dari data.")
    trx_proy = proy[proy["target"] == "transaksi"].set_index("cabang")["rata2_per_hari_proyeksi"]
    m_peak = data["jam"].between(peak_awal, peak_akhir - 1)
    share_trx = (data[m_peak].groupby("cabang", observed=True)["order_id"].nunique()
                 / data.groupby("cabang", observed=True)["order_id"].nunique())
    share_trx.index = share_trx.index.astype(str)
    barista = pd.DataFrame({"proyeksi_transaksi_per_hari": trx_proy, "porsi_transaksi_jam_sibuk_%": 100 * share_trx})
    barista["transaksi_per_jam_sibuk"] = barista["proyeksi_transaksi_per_hari"] * share_trx / (peak_akhir - peak_awal)
    barista["barista_dibutuhkan"] = np.ceil(barista["transaksi_per_jam_sibuk"] / kapasitas).astype(int)
    st.dataframe(barista.round(1), width="stretch")
    st.caption(f"Beban jam sibuk = proyeksi transaksi per hari x porsi transaksi pada {peak_awal:02d}.00-{peak_akhir - 1:02d}.59 "
               f"(dari data historis) / jumlah jam. Barista = beban dibagi kapasitas, dibulatkan ke atas.")

    # ---- pengadaan
    st.markdown("### Dasar pengadaan bahan baku")
    rev_proy = proy[proy["target"] == "revenue"]
    if sel_cab != "Semua cabang":
        rev_proy = rev_proy[rev_proy["cabang"] == sel_cab]
        data_kat = data[data["cabang"] == sel_cab]
    else:
        data_kat = data
    total_rev_proy = rev_proy["total_proyeksi_periode"].sum()
    komp = data_kat.groupby("kategori", observed=True)["revenue"].sum().sort_values(ascending=False)
    pengadaan = pd.DataFrame({"porsi_revenue_%": 100 * komp / komp.sum(),
                              "proyeksi_revenue_periode_USD": total_rev_proy * komp / komp.sum()})
    pengadaan["per_minggu_USD"] = pengadaan["proyeksi_revenue_periode_USD"] / (int(float(ring["HARI_KE_DEPAN"])) / 7)
    st.dataframe(pengadaan.round(1), width="stretch")
    st.caption("Proksi permintaan: proyeksi revenue dibagi menurut porsi kategori historis. Data tidak memuat stok atau "
               "resep bahan, jadi hasil ini perlu diterjemahkan ke kebutuhan bahan oleh tim operasional.")
    st.warning("Keterbatasan: data hanya enam bulan sehingga pola musiman tahunan belum terbaca, dan model dengan d = 1 "
               "melanjutkan tren naik padahal pertumbuhan melambat. Proyeksi revenue per cabang kurang konsisten dengan "
               "proyeksi transaksinya, jadi baca sebagai rentang. Latih ulang tiap bulan dengan data terbaru.")

# ================================================================== TAB 4
with t4:
    st.subheader("Pipeline dan kualitas data")
    st.caption(f"Terakhir dijalankan: {ring.get('DIJALANKAN_PADA', '-')} | sumber data: {ring.get('SUMBER_DATA', '-')}")
    p1, p2 = st.columns(2)
    p1.markdown("**Jumlah baris per tahap**")
    p1.dataframe(muat_csv("log_jumlah_baris.csv"), width="stretch", hide_index=True)
    p2.markdown("**Isi data warehouse (star schema)**")
    p2.dataframe(ukuran_tabel(), width="stretch", hide_index=True)
    st.markdown("**Pemeriksaan kualitas data (cleansing)**")
    st.dataframe(muat_csv("log_cleansing.csv"), width="stretch", hide_index=True)
    st.markdown("**Parameter dan ringkasan model**")
    st.dataframe(muat_csv("ringkasan_model.csv"), width="stretch", hide_index=True)
