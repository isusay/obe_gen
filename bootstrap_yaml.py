"""
Membuat kerangka berkas YAML untuk setiap mata kuliah dari matriks pemetaan
CPL/BK, sehingga dosen (atau skill Claude) tinggal mengisi bagian isi:
CPMK, Sub-CPMK, materi kajian, pustaka, dan rincian mingguan.

    python bootstrap_yaml.py data/mk_ti_2024_mapped.csv
    python bootstrap_yaml.py data/mk_ti_2024_mapped.csv --hanya TI60104,TI60106
"""
import argparse
import csv
from pathlib import Path

BASE = Path(__file__).resolve().parent
TUJUAN = BASE / "data" / "rps"

PENGESAHAN = [
    "Taufik Nurhidayat, S.Kom., M.Kom",
    "Topan Setiawan, S.Sos., M.I.Kom",
    "Yusuf Eko Rohmadi, S.Kom., M.Eng",
]
PERIODE_GANJIL = "Ganjil 2025/2026"
PERIODE_GENAP = "Genap 2025/2026"


def kerangka(r: dict, program_studi: str | None = None, pengesahan: list[str] | None = None,
             dibuat_oleh: str | None = None) -> str:
    cpl = [c.strip() for c in r["cpl"].split(";") if c.strip()]
    bk = [b.strip() for b in r["bk"].split(";") if b.strip()]
    t, p = int(r["sks_teori"]), int(r["sks_praktikum"])
    bentuk = "Kuliah, Praktikum" if p else "Kuliah"
    periode = PERIODE_GANJIL if int(r["semester"]) % 2 else PERIODE_GENAP
    kode_prodi = r.get("prodi", "ti")
    program_studi = program_studi or "Teknik Informatika"
    pengesahan = pengesahan or PENGESAHAN

    L = [
        f"kode_mk: {r['kode_mk']}",
        f"nama_mk: {r['nama_mk']}",
        f"prodi: {kode_prodi}",
        f"semester: {r['semester']}",
        f"sks_teori: {t}",
        f"sks_praktikum: {p}",
        f"program_studi: {program_studi}",
        "dosen_pengampu: TODO",
    ] + ([f"dibuat_oleh: {dibuat_oleh}"] if dibuat_oleh else []) + [
        f"bentuk_pembelajaran: {bentuk}",
        f"periode: {periode}",
        "pengesahan:",
    ] + [f"  - {x}" for x in pengesahan] + [
        "",
        "# CPL prodi yang dibebankan. Urutan menentukan penomoran lokal:",
        "# yang pertama menjadi CPL01 pada dokumen RPS.",
        f"cpl: [{', '.join(cpl)}]",
        "",
        f"bahan_kajian: [{', '.join(bk)}]",
        "",
        "# ---- BAGIAN YANG PERLU DIISI ----------------------------------",
        "# Jumlah CPMK bebas. Setiap CPL di atas wajib dirujuk minimal satu CPMK.",
        "cpmk:",
    ]
    for i, k in enumerate(cpl, 1):
        L += [f"  - id: CPMK{i}",
              f"    cpl: [{k}]",
              "    domain: kognitif",
              "    level_target: C3",
              "    bloom: [C3]",
              "    deskripsi: TODO"]
    L += ["", "# Jumlah Sub-CPMK fleksibel. Satu Sub-CPMK dapat digunakan pada beberapa pertemuan.",
          "sub_cpmk:"]
    for i in range(1, len(cpl) + 1):
        L += [f"  - id: Sub-CPMK{i}", f"    cpmk: [{i}]",
              "    domain: kognitif", "    level_target: C3", "    deskripsi: TODO"]

    L += ["", "materi_kajian:"] + [f"  - TODO materi {i}" for i in range(1, 13)]
    L += ["", "deskripsi_singkat: >-", "  TODO", "",
          "pustaka:"] + [f"  - TODO pustaka {i}" for i in range(1, 4)]

    L += ["", "# Total bobot seluruh minggu WAJIB 100%.", "mingguan:"]
    biasa = [1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13, 14, 15]
    nomor_biasa = 0
    for m in range(1, 17):
        if m == 8:
            L += ["  - minggu: 8", "    ujian: true", "    judul: Ujian Tengah Semester",
                  "    deskripsi: Evaluasi capaian CPMK1 dan CPMK2",
                  f"    cpl: [{cpl[0]}]", "    bobot: 20",
                  "    kriteria: Penguasaan konsep dan implementasi materi pertemuan 1-7",
                  "    bentuk_penilaian: Ujian Tengah Semester (tes teori dan/atau praktik)",
                  "    metode: uji tulis" + (", praktikum" if p else ""),
                  "    tugas: UTS"]
        elif m == 16:
            L += ["  - minggu: 16", "    ujian: true", "    judul: Ujian Akhir Semester",
                  "    deskripsi: Evaluasi ketercapaian seluruh CPMK mata kuliah",
                  f"    cpl: [{', '.join(cpl)}]", "    bobot: 25",
                  "    kriteria: Penguasaan seluruh CPMK mata kuliah",
                  "    bentuk_penilaian: Ujian Akhir Semester (tes teori, praktik, atau kombinasi)",
                  "    metode: uji tulis" + (", praktikum" if p else ""),
                  "    tugas: UAS"]
        else:
            sisa = 100 - 20 - 25
            satuan = round(sisa / len(biasa), 1)
            indeks_sub = min(nomor_biasa * len(cpl) // len(biasa), len(cpl) - 1)
            nomor_sub = indeks_sub + 1
            nomor_biasa += 1
            # minggu terakhir menyerap sisa pembulatan agar total tepat 100%
            bobot = (round(sisa - satuan * (len(biasa) - 1), 1)
                     if m == biasa[-1] else satuan)
            L += [f"  - minggu: {m}", f"    cpmk: [{nomor_sub}]",
                  f"    cpl: [{cpl[indeks_sub]}]", f"    bobot: {bobot}",
                  f"    sub_cpmk: Sub-CPMK{nomor_sub}", "    indikator:",
                  "      - TODO", "    kriteria: TODO", "    bentuk_penilaian: TODO",
                  "    metode: Tatap Muka, ceramah, diskusi" + (", praktikum" if p else ""),
                  "    materi: TODO", "    pustaka: TODO"]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--hanya", help="daftar kode MK dipisah koma")
    ap.add_argument("--timpa", action="store_true", help="timpa berkas yang sudah ada")
    a = ap.parse_args()

    pilih = set(a.hanya.split(",")) if a.hanya else None
    TUJUAN.mkdir(parents=True, exist_ok=True)
    dibuat = dilewati = 0
    for r in csv.DictReader(open(a.csv, encoding="utf8")):
        if pilih and r["kode_mk"] not in pilih:
            continue
        p = TUJUAN / f"{r['kode_mk']}.yaml"
        if p.exists() and not a.timpa:
            dilewati += 1
            continue
        p.write_text(kerangka(r), encoding="utf8")
        dibuat += 1
    print(f"{dibuat} kerangka dibuat, {dilewati} dilewati (sudah ada)")


if __name__ == "__main__":
    main()
