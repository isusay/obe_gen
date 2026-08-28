# Generator RPS — FTI Universitas Boyolali

Menghasilkan dokumen Rencana Pembelajaran Semester (.docx) sesuai formulir
resmi `037/SPMI.UBY-SPD2.2/FRM/9/2025` dari berkas spesifikasi YAML.

## Cara kerja

Generator tidak menyusun dokumen dari nol. Ia membuka template resmi lalu
**mengkloning baris tabel** yang sudah ada, sehingga seluruh format — font,
border, lebar kolom, merge sel, logo, orientasi F4 landscape — terwarisi persis
dari dokumen aslinya. Jumlah baris CPL, CPMK, dan Sub-CPMK menyesuaikan
otomatis dengan isi tiap mata kuliah.

```
data/rps/TI60209.yaml  ──►  rps_generator.py  ──►  out/RPS_TI60209_....docx
                                   ▲
                       template/RPS_base.docx
```

## Pemasangan

```bash
pip install python-docx pyyaml
```

## Pemakaian

```bash
# validasi saja
python rps_generator.py --periksa data/rps/TI60209.yaml
python rps_generator.py --periksa --semua

# hasilkan dokumen
python rps_generator.py data/rps/TI60209.yaml
python rps_generator.py --semua

# buat kerangka YAML untuk MK yang belum punya
python bootstrap_yaml.py data/mk_ti_2024_mapped.csv
python bootstrap_yaml.py data/mk_ti_2024_mapped.csv --hanya TI60104,TI60106
```

`bootstrap_yaml.py` **melewati** berkas yang sudah ada. Gunakan `--timpa` hanya
kalau memang ingin membuang isi yang sudah ditulis.

## Isi direktori

| Berkas | Keterangan |
|---|---|
| `rps_generator.py` | Generator dan validator |
| `materi_generator.py` | Generator AI dan DOCX materi kuliah per pertemuan |
| `bootstrap_yaml.py` | Pembuat kerangka YAML dari matriks pemetaan |
| `template/RPS_base.docx` | Template resmi, sama untuk semua prodi, sudah dikoreksi tipografinya |
| `data/prodi/<prodi>.yaml` | Nama prodi & daftar pengesah, mis. `prodi/ti.yaml` |
| `data/cpl/<prodi>.md` | CPL milik satu prodi, mis. `cpl/ti.md` |
| `data/bk/<prodi>.md` | Bahan kajian milik satu prodi, mis. `bk/ti.md` |
| `data/mk_ti_2024_mapped.csv` | 51 MK TI + pemetaan CPL/BK (dipakai `bootstrap_yaml.py`) |
| `data/rps/*.yaml` | Spesifikasi per mata kuliah, lintas prodi (dibedakan lewat kunci `prodi`) |
| `data/materi/<kode>/minggu_XX.yaml` | Draf materi per pertemuan yang dapat ditinjau dan diedit |
| `out/` | Dokumen hasil |
| `skill/SKILL.md` | Skill Claude untuk penyusunan dan revisi interaktif |
| `webapp.py` | Antarmuka browser: daftar dan form penyusunan RPS, mode YAML lanjutan, serta Kelola Prodi |

## Materi kuliah per pertemuan

Dari halaman edit RPS, buka **Materi Kuliah** untuk membuat draf tiap
pertemuan memakai AI. Konteksnya diambil dari Sub-CPMK, indikator, materi,
metode pembelajaran, dan pustaka pada RPS. Metode yang memuat kata
`praktik`, `praktikum`, `praktek`, atau `laboratorium` menghasilkan modul
kerja praktikum; metode lainnya menghasilkan materi teori. Minggu 8 dan 16
menghasilkan kisi-kisi evaluasi.

Draf disimpan terpisah di `data/materi/` dan harus ditinjau dosen sebelum
dihasilkan sebagai DOCX di `out/materi/`.

Halaman daftar materi menampilkan status **DOCX siap** untuk setiap
pertemuan. Setelah seluruh pertemuan siap, tombol **Gabungkan Buku Ajar**
akan aktif. Hasilnya berupa satu DOCX berurutan yang berisi sampul, identitas
mata kuliah, daftar isi, seluruh bab pertemuan, referensi, dan nomor halaman.
Jika salah satu materi diubah atau dihasilkan ulang, buku ditandai perlu
dibuat ulang agar selalu memakai versi terbaru.

## Mendukung banyak program studi

Generator ini dipakai lintas prodi/fakultas dengan template dokumen yang
sama persis — yang berbeda hanya referensi CPL, bahan kajian, dan daftar
pengesah. Setiap prodi punya berkasnya sendiri di `data/prodi/`, `data/cpl/`,
dan `data/bk/`; setiap RPS menandai prodinya lewat kunci `prodi: <kode>`
(kalau tidak ada, dianggap `ti`). Tambah prodi baru lewat halaman **Kelola
Prodi** di web app — tidak perlu ubah kode.

## Status berkas spesifikasi

- `TI60209.yaml` — **lengkap**, hasil rekonstruksi dari RPS yang sudah
  ditandatangani. Dipakai sebagai acuan gaya penulisan.
- 50 berkas lain — **kerangka**, seluruh bagian isi masih bertanda `TODO`.

## Yang diperiksa validator

Total bobot tepat 100%; jumlah minggu tepat 16; kode CPL/BK dikenal; setiap CPL
yang dibebankan dirujuk minimal satu CPMK; CPMK tidak merujuk CPL di luar
bebannya; Sub-CPMK tidak merujuk CPMK yang tidak ada.

Validator memeriksa konsistensi struktural, **bukan mutu rumusan**. Kesesuaian
level Bloom, keterukuran Sub-CPMK, dan kelayakan materi tetap perlu ditinjau
manusia.

## Perbedaan yang disengaja dari template lama

1. **Estimasi waktu dihitung dari SKS**, mengikuti SN-Dikti — teori 50 menit
   tatap muka + 60 terstruktur + 60 mandiri per SKS, praktikum 170 menit per
   SKS. Template lama menulis "1 x 50 / 1 x 120 menit" seragam untuk semua MK,
   yang tidak konsisten dengan bobot SKS-nya.
2. **Bobot penilaian wajib berjumlah 100%.** Template lama hanya mengisi UTS
   dan UAS (total 45%).
3. **Merge vertikal label dinormalkan.** Pada template lama label kolom kiri
   hanya di-merge dua baris, sisanya sel kosong.
4. **Tipografi diperbaiki**: Deskripsi (bukan Diskripsi), Nomor (bukan Nomer),
   Kriteria (bukan Kreteria), keterampilan (bukan ketrampulan), Monitoring,
   Assessment, Hardening.

## Kalau template resmi berubah

Indeks baris acuan ada di bagian atas `rps_generator.py` sebagai konstanta
(`ROW_CPL`, `ROW_CPMK`, `ROW_SUB`, `ROW_MG_BIASA`, `ROW_MG_UJIAN`, dan
seterusnya). Sesuaikan konstanta tersebut, jangan mengubah logika kloningnya.
