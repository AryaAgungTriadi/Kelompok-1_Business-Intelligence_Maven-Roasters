# Maven Roasters BI

Tugas Akhir Business Intelligence, Program Studi Informatika, Universitas Sultan Ageng Tirtayasa.
Analisis penjualan dan operasional jaringan kedai kopi Maven Roasters (3 cabang di New York, Januari-Juni 2023)
dengan pipeline ETL, star schema, K-Means, forecasting SARIMA, dan dashboard Streamlit.

## Pertanyaan bisnis
1. Bagaimana tren pendapatan bulanan di tiga cabang, dan kapan jam serta hari sibuk memuncak?
2. Kategori dan produk apa yang menyumbang pendapatan terbesar, dan bagaimana pengelompokan SKU untuk produk unggulan dan bundling?
3. Berapa proyeksi transaksi dan pendapatan bulan berikutnya sebagai dasar jadwal barista dan pengadaan bahan baku?

Dashboard memiliki tab untuk menjawab tiap pertanyaan tersebut, ditambah tab kualitas data.

Buka dashboard: [Maven Roasters Business Intelligence Dashboard](https://kelompok-1business-intelligence-dashboard.streamlit.app/)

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

## Tutorial menjalankan pipeline dari awal

Ikuti langkah berikut dari root folder repo (`maven-roasters-bi`). Pastikan file data mentah tersedia di `data/raw/Coffee_Shop_Sales.xlsx`.

### 1. Siapkan environment dan dependensi

Di Windows PowerShell:
```bash
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-notebook.txt
```

Jika PowerShell menolak aktivasi environment, jalankan perintah berikut di terminal tersebut, lalu aktifkan kembali:
```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope Process
.\.venv\Scripts\Activate.ps1
```

### 2. Jalankan pipeline ETL dan analisis

```bash
jupyter lab pipeline_bi_maven_roasters.ipynb
```

Di JupyterLab, pilih **Kernel > Restart Kernel and Run All Cells** untuk menjalankan pipeline dari awal sampai akhir. Tunggu hingga semua cell selesai tanpa error. Notebook membaca data dari `data/raw/`, membangun data warehouse dan hasil analisis di `output/` (termasuk `output/maven_dw.db`, CSV, dan grafik), serta membuat ZIP hasil di root repo.

### 3. Jalankan dashboard lokal (opsional)

Buka terminal baru dari root repo, aktifkan environment yang sama, lalu jalankan:
```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run streamlit_app.py
```

Dashboard lokal akan terbuka di alamat yang ditampilkan Streamlit, biasanya `http://localhost:8501`. Dashboard membaca hasil pipeline dari folder `output/`.

Folder `output/` sudah tersedia di repo, jadi pipeline perlu dijalankan ulang hanya jika ingin membangun ulang hasil dari data atau parameter. Untuk membuka dashboard tanpa menjalankan pipeline atau memasang dependensi, gunakan [dashboard online](https://kelompok-1business-intelligence-dashboard.streamlit.app/). Jalankan notebook dan Streamlit dari root repo agar path relatif (`data/raw/...`, `output/...`) benar.

### macOS/Linux

Perintah aktivasi environment pada macOS/Linux adalah:
```bash
source .venv/bin/activate
```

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
