# Pipeline Business Intelligence: Analisis Penjualan dan Operasional Maven Roasters

Tugas Akhir Mata Kuliah **Business Intelligence**
Program Studi Informatika, Fakultas Teknik, Universitas Sultan Ageng Tirtayasa (2026)
Dosen Pengampu: Royan Habibie Sukarna, S.Kom., M.Kom.

## Anggota Kelompok 1
- Arya Agung Triadi (3337230006)
- Ananta Pramudya Alfarits (3337230035)

## Dataset
- **Nama:** Coffee Shop Sales (Maven Roasters)
- **Ukuran:** 149.116 baris, 11 kolom (periode 1 Januari - 30 Juni 2023)
- **Sumber:** https://www.kaggle.com/datasets/ahmedabbas757/coffee-sales (data asal Maven Analytics)
- **Tanggal Ambil:** 9 Desember 2026
- **Lisensi:** GNU Lesser General Public License v3.0 (LGPL-3.0)

## Struktur Repositori
- `Coffee Shop Sales.xlsx` : Dataset mentah (sheet `Transactions`)
- `run_pipeline.py` : Skrip ETL end-to-end (Extract, Staging, Transform, Load ke SQLite)
- `requirements.txt` : Daftar pustaka Python yang diperlukan
- `output/` : Hasil ekspor CSV tiap tabel skema bintang dan `audit_log.csv`
- `maven_roasters_dw.db` : File basis data SQLite hasil proses Load
- `analytics/` : Skrip analisis deskriptif, K-Means clustering, dan forecasting
- `docs/` : Dokumen proposal dan laporan final

## Cara Menjalankan Pipeline dari Awal
Pastikan Python sudah terpasang, lalu jalankan perintah berikut di terminal dari dalam folder proyek:

1. Buat dan aktifkan virtual environment (opsional, disarankan):
   ```powershell
   python -m venv .venv
   .venv\Scripts\activate