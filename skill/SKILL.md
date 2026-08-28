---
name: rps-generator
description: |
  Menyusun, mengisi, dan merevisi Rencana Pembelajaran Semester (RPS) untuk
  Fakultas Teknologi Informasi Universitas Boyolali, mengikuti format resmi
  formulir 037/SPMI.UBY-SPD2.2/FRM/9/2025.

  Gunakan skill ini setiap kali pengguna ingin:
  - Membuat RPS baru untuk suatu mata kuliah
  - Mengisi atau merevisi CPMK, Sub-CPMK, indikator, kriteria penilaian,
    materi mingguan, atau bobot penilaian
  - Mengubah pemetaan CPL atau Bahan Kajian pada sebuah mata kuliah
  - Menghasilkan berkas .docx RPS siap tanda tangan
  - Memeriksa konsistensi RPS (CPL menganggur, bobot tidak 100%, rujukan salah)

  Trigger juga ketika pengguna menyebut: "RPS", "Rencana Pembelajaran
  Semester", "CPMK", "Sub-CPMK", "bahan kajian", "capaian pembelajaran
  mata kuliah", "bobot penilaian", atau kode mata kuliah TI/MWK/UBY/FKTI.
---

# Generator RPS — FTI Universitas Boyolali

## Alur kerja

1. **Pastikan berkas spesifikasi ada.** Setiap MK punya satu berkas
   `data/rps/<KODE_MK>.yaml`. Kalau belum ada, buat dari matriks pemetaan:
   `python bootstrap_yaml.py data/mk_ti_2024_mapped.csv --hanya <KODE_MK>`
2. **Isi bagian bertanda `TODO`.** Ini inti pekerjaan skill ini — lihat aturan
   penyusunan di bawah.
3. **Validasi:** `python rps_generator.py --periksa data/rps/<KODE_MK>.yaml`
4. **Hasilkan dokumen:** `python rps_generator.py data/rps/<KODE_MK>.yaml`
5. **Periksa hasil:** render ke PDF dan lihat halaman 1 dan tabel mingguan.

Jangan pernah menyunting `.docx` hasil secara langsung. Sumber kebenaran ada
di berkas YAML; dokumen selalu dihasilkan ulang dari sana.

## Aturan penyusunan CPMK

- Setiap CPL yang dibebankan pada MK **wajib** dirujuk minimal satu CPMK.
  Validator menolak kalau ada CPL menganggur.
- Rumusan CPMK diawali "Mampu ..." dan menyebut objek yang spesifik terhadap
  bahan kajian MK, bukan pernyataan umum.
- Level Bloom naik seiring urutan CPMK. Pola lazim: CPMK awal C2–C3
  (menjelaskan, menerapkan), tengah C4 (menganalisis), akhir C5–C6
  (mengevaluasi, merancang).
- Untuk MK semester 5 ke atas, minimal satu CPMK harus berada di C4 atau lebih
  tinggi. MK bertanda capstone atau proyek harus punya CPMK C6.
- Jumlah CPMK wajar 3–6. Lebih dari itu biasanya tanda Sub-CPMK yang naik kelas.

## Aturan penyusunan Sub-CPMK

- Jumlah Sub-CPMK **fleksibel**, mengikuti tahapan kemampuan yang benar-benar
  dibutuhkan untuk menjabarkan CPMK; tidak harus sama dengan jumlah pertemuan.
- UTS dan UAS bukan Sub-CPMK. Keduanya hanya dicatat pada rencana mingguan
  ke-8 dan ke-16.
- Satu Sub-CPMK boleh digunakan pada dua atau lebih pertemuan jika tahapan
  kemampuan tersebut memang memerlukan pembelajaran berulang.
- Rumusan diawali "Mahasiswa mampu ..." dan harus dapat diamati atau diukur.
  Hindari kata kerja yang tidak terukur seperti "memahami" atau "mengetahui".
- Setiap Sub-CPMK merujuk ke CPMK induknya lewat kunci `cpmk: [nomor]`.
- Setiap CPMK wajib dijabarkan oleh minimal satu Sub-CPMK. Tambahkan butir
  hanya jika memang ada tahapan kemampuan berbeda, bukan untuk memenuhi jumlah minggu.

## Aturan indikator dan kriteria

- Indikator: 3–5 butir per minggu, kata kerja operasional, satu kemampuan per
  butir. Ini yang dinilai, jadi harus konkret.
- Kriteria penilaian: sebutkan aspek ketepatan yang diukur, dipisah koma.
- Bentuk penilaian harus cocok dengan bentuk pembelajaran. MK dengan praktikum
  memakai praktik laboratorium, unjuk kerja, atau laporan praktikum. MK teori
  murni memakai tes tertulis, presentasi, atau makalah.

## Aturan bobot penilaian

Total seluruh minggu **wajib tepat 100%**. Validator menolak kalau tidak.

Sebaran yang lazim, silakan disesuaikan kebutuhan prodi:

| Komponen | Bobot |
|---|---|
| UTS (minggu 8) | 20% |
| UAS (minggu 16) | 25% |
| Proyek/mini project (biasanya minggu 15) | 10–15% |
| Sisanya dibagi ke 13 minggu materi | sisa |

Bobot proporsional dengan tingkat kesulitan pencapaian Sub-CPMK, sesuai
Keterangan butir 12 pada formulir. Minggu dengan Sub-CPMK level C5–C6 wajar
mendapat bobot lebih besar daripada minggu C2.

## Estimasi waktu

Dihitung otomatis oleh generator dari `sks_teori` dan `sks_praktikum`,
mengikuti SN-Dikti. Jangan ditulis manual di YAML.

- Teori, per SKS per minggu: 50 menit tatap muka + 60 menit penugasan
  terstruktur + 60 menit mandiri
- Praktikum, per SKS per minggu: 170 menit

## Penomoran CPL lokal

Dokumen RPS menomori ulang CPL secara lokal. Urutan pada kunci `cpl` di YAML
menentukan penomorannya: elemen pertama menjadi CPL01 pada dokumen, kedua
menjadi CPL02, dan seterusnya. Di dalam YAML **selalu tulis kode CPL prodi**
(CPL02, CPL04, ...); konversi ke nomor lokal dikerjakan generator.

Jangan mengubah urutan kunci `cpl` setelah RPS ditandatangani — nomor lokal
pada dokumen akan bergeser dan tidak lagi cocok dengan arsip.

## Berkas referensi

| Berkas | Isi |
|---|---|
| `data/cpl/<prodi>.md` | CPL prodi beserta kategori S/P/KU/KK (mis. `cpl/ti.md`) |
| `data/bk/<prodi>.md` | Bahan kajian prodi (mis. `bk/ti.md`) |
| `data/prodi/<prodi>.yaml` | Nama prodi & daftar pengesah |
| `data/mk_ti_2024_mapped.csv` | 51 MK dengan pemetaan CPL dan BK |
| `template/RPS_base.docx` | Template resmi, jangan diubah tanpa alasan kuat |

## Yang diperiksa validator

`python rps_generator.py --periksa --semua`

- kunci wajib lengkap
- kode CPL dan BK dikenal
- setiap CPL yang dibebankan dirujuk minimal satu CPMK
- CPMK tidak merujuk CPL di luar yang dibebankan
- Sub-CPMK tidak merujuk CPMK yang tidak ada
- jumlah baris mingguan tepat 16
- total bobot tepat 100%
- minggu tidak merujuk CPL di luar yang dibebankan

Validator **tidak** memeriksa mutu rumusan. Kesesuaian level Bloom, keterukuran
Sub-CPMK, dan kelayakan materi tetap perlu ditinjau manusia.

## Catatan penting

- Pemetaan CPL dan BK pada `mk_ti_2024_mapped.csv` untuk 50 MK selain TI60209
  adalah **draft hasil inferensi**, bukan dokumen kurikulum resmi. Kalau
  pengguna menyebut ada matriks resmi, pakai itu dan beri tahu bahwa draft
  sedang ditimpa.
- Empat MK yang isinya sangat bergantung pengampu — Proyek Inovasi (TI60107),
  Riset Teknologi Informasi (TI60114), Proyek Teknologi Informasi (TI60213),
  dan Teaching Industry (TI60217) — jangan diisi tanpa konfirmasi pengampunya.
- Daftar 27 BK tidak memuat bahan kajian matematika. Empat MK matematika
  dipetakan sementara ke BK20 (Computational Science). Kalau pengguna
  mempersoalkan ini, jelaskan bahwa pilihannya adalah menambah BK baru atau
  menyiapkan justifikasi untuk BK20.
