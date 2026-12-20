# Maven Roasters BI

Tugas Akhir Business Intelligence, Program Studi Informatika, Universitas Sultan Ageng Tirtayasa.
Analisis penjualan dan operasional jaringan kedai kopi Maven Roasters (3 cabang di New York, Januari-Juni 2023)
dengan pipeline ETL, star schema, K-Means, forecasting SARIMA, dan dashboard Streamlit.

## Tiga pertanyaan bisnis
1. Bagaimana tren pendapatan bulanan di tiga cabang, dan kapan jam serta hari sibuk memuncak?
2. Kategori dan produk apa yang menyumbang pendapatan terbesar, dan bagaimana pengelompokan SKU untuk produk unggulan dan bundling?
3. Berapa proyeksi transaksi dan pendapatan bulan berikutnya sebagai dasar jadwal barista dan pengadaan bahan baku?

Dashboard (`streamlit_app.py`) punya satu tab untuk tiap pertanyaan, ditambah tab kualitas data.

## Struktur repo
```
maven-roasters-bi/
├── streamlit_app.py                    # dashboard
├── pipeline_bi_maven_roasters.ipynb    # pipeline ETL + analisis (sudah berisi output hasil run)
├── data/raw/Coffee_Shop_Sales.xlsx     # data mentah (149.116 baris, 11 kolom)
├── output/                             # dibuat otomatis oleh notebook
│   ├── maven_dw.db                     #   data warehouse SQLite (star schema)
│   ├── csv/                            #   hasil analisis: klaster, forecast, log, ringkasan model
│   └── grafik/                         #   grafik PNG dari notebook
├── requirements.txt                    # dependensi dashboard
├── requirements-notebook.txt           # dependensi notebook
└── .streamlit/config.toml
```

## Cara menjalankan
```bash
# 1. buat environment dan pasang dependensi
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements-notebook.txt

# 2. (opsional) jalankan ulang pipeline: buka notebook lalu Run All.
#    Notebook membaca data/raw/..., membangun output/, dan membuat ZIP hasil di root repo.
jupyter lab pipeline_bi_maven_roasters.ipynb

# 3. jalankan dashboard
pip install -r requirements.txt
streamlit run streamlit_app.py
```
Folder `output/` sudah ikut di repo, jadi langkah 2 hanya perlu dilakukan kalau data atau parameter berubah.
Jalankan notebook dan Streamlit dari root repo supaya path relatif (`data/raw/...`, `output/...`) benar.

## Alur data
`Excel -> Extract -> Staging -> Transform & Cleansing -> Feature Engineering -> Star Schema (SQLite) -> KPI / K-Means / SARIMA -> output/ -> dashboard`

Dashboard hanya membaca `output/`; tidak ada perhitungan ulang model di dalamnya.

## Sumber data
Coffee Shop Sales, Maven Analytics / Kaggle (https://www.kaggle.com/datasets/ahmedabbas757/coffee-sales),
lisensi LGPL-3.0. Data hanya berisi level struk kasir tanpa data pribadi.

## Catatan Git
- File `output/maven_dw.db` (sekitar 29 MB) di-commit supaya dashboard bisa langsung jalan di Streamlit Cloud.
  Karena berupa file biner, setiap kali pipeline dijalankan ulang dan di-commit, riwayat repo bertambah sebesar ukuran file.
  Commit ulang `output/` hanya kalau hasil memang berubah.
- GitHub menolak file di atas 100 MB dan memberi peringatan di atas 50 MB.
- `output/csv/penjualan_lengkap.csv` dan `*.zip` di-ignore (lihat `.gitignore`) karena bisa dibuat ulang.
