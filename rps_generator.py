"""
Generator RPS Universitas Boyolali - Fakultas Teknologi Informasi
=================================================================
Menghasilkan dokumen RPS (.docx) dari berkas spesifikasi YAML, dengan
mengkloning baris pada template sehingga seluruh format (font, border,
merge, lebar kolom) terwarisi persis dari dokumen aslinya.

Pemakaian:
    python rps_generator.py data/rps/TI60209.yaml
    python rps_generator.py --semua                 # batch seluruh berkas
"""
from __future__ import annotations

import argparse
import copy
import re
import sys
from pathlib import Path

import yaml
from docx import Document
from docx.oxml.ns import qn
from docx.shared import Cm
from docx.table import _Cell

import kko_parser

BASE = Path(__file__).resolve().parent
TEMPLATE = BASE / "template" / "RPS_base.docx"
REF = BASE / "data"
OUT = BASE / "out"

# Indeks tabel & baris acuan pada template. Ubah hanya jika template berubah.
T_IDENT, T_MINGGU = 1, 2
ROW_CPL, ROW_CPMK, ROW_SUB = 4, 8, 13
ROW_BK, ROW_MATERI, ROW_DESK, ROW_PUSTAKA = 29, 30, 31, 32
ROW_MG_BIASA, ROW_MG_UJIAN = 7, 14

MENIT_TATAP_MUKA = 50   # per SKS teori, per minggu
MENIT_TERSTRUKTUR = 60  # per SKS teori, per minggu
MENIT_MANDIRI = 60      # per SKS teori, per minggu
MENIT_PRAKTIKUM = 170   # per SKS praktikum, per minggu

JABATAN_PENGESAH = (
    "Ketua Penjamu Fakultas",
    "Dekan Fakultas",
    "Ketua Penjamu Rektorat",
)


# --------------------------------------------------------------------------
# Utilitas XML
# --------------------------------------------------------------------------
def _paragraphs(tc):
    return tc.findall(qn("w:p"))


def set_cell(tc, lines, bold=None):
    """Isi sel dengan beberapa baris teks, mempertahankan format paragraf
    dan run pertama yang sudah ada di template. `bold=False` memaksa teks
    tidak tebal walau run acuan pada template tebal."""
    if isinstance(lines, str):
        lines = [lines]
    lines = [("" if l is None else str(l)) for l in lines] or [""]

    paras = _paragraphs(tc)
    # prototipe format diambil dari paragraf pertama yang punya run; kalau
    # tidak ada satu pun, pakai paragraf pertama apa adanya
    sumber = next((p for p in paras if p.findall(qn("w:r"))), paras[0])
    proto = copy.deepcopy(paras[0])
    runs_proto = proto.findall(qn("w:r"))
    for r in runs_proto:
        proto.remove(r)
    runs = sumber.findall(qn("w:r"))
    proto_run = copy.deepcopy(runs[0]) if runs else None

    for p in paras:
        tc.remove(p)

    for line in lines:
        p = copy.deepcopy(proto)
        if proto_run is not None:
            r = copy.deepcopy(proto_run)
            for t in r.findall(qn("w:t")):
                r.remove(t)
            for br in r.findall(qn("w:br")):
                r.remove(br)
            if bold is False:
                rPr = r.find(qn("w:rPr"))
                if rPr is not None:
                    for b in rPr.findall(qn("w:b")) + rPr.findall(qn("w:bCs")):
                        rPr.remove(b)
            t = r.makeelement(qn("w:t"), {})
            t.text = line
            t.set(qn("xml:space"), "preserve")
            r.append(t)
            p.append(r)
        tc.append(p)


def _cari_file_ttd(nama: str, urutan: int, ttd_path: str | Path | None = None) -> Path | None:
    folder_ttd = BASE / "data" / "ttd"
    if ttd_path:
        p = Path(ttd_path)
        if not p.is_absolute():
            p = BASE / p
        if p.exists() and p.is_file():
            return p

    if not folder_ttd.exists():
        return None

    ekstensi_gambar = (".png", ".jpg", ".jpeg")

    # 1. Cek berdasarkan posisi jabatan: data/ttd/ttd_p1.jpeg, dst.
    for nama_dasar in (f"ttd_p{urutan}", f"pengesah_{urutan}"):
        for ekstensi in ekstensi_gambar:
            p_urutan = folder_ttd / f"{nama_dasar}{ekstensi}"
            if p_urutan.exists():
                return p_urutan

    # 2. Cek berdasarkan nama persis dan beberapa format gambar umum.
    for ekstensi in ekstensi_gambar:
        p_nama = folder_ttd / f"{nama}{ekstensi}"
        if p_nama.exists():
            return p_nama

    # 3. Cek berdasarkan nama tanpa gelar.
    nama_bersih = re.sub(r"[,.].*", "", nama).strip()
    if nama_bersih:
        for ekstensi in ekstensi_gambar:
            p_bersih = folder_ttd / f"{nama_bersih}{ekstensi}"
            if p_bersih.exists():
                return p_bersih

    return None


def set_teks_paragraf_terakhir(tc, teks: str, doc_table=None, urutan: int = 1, ttd_path: str | Path | None = None):
    """Ganti teks pada paragraf berisi run yang PALING AKHIR, tanpa menyentuh
    paragraf lain. Dipakai untuk sel tanda tangan, yang paragraf kosong di
    atasnya adalah ruang untuk membubuhkan tanda tangan."""
    kandidat = [p for p in _paragraphs(tc) if p.findall(qn("w:r"))]
    if not kandidat:
        set_cell(tc, [teks])
    else:
        p = kandidat[-1]
        runs = p.findall(qn("w:r"))
        for r in runs[1:]:
            p.remove(r)
        r = runs[0]
        for t in r.findall(qn("w:t")):
            r.remove(t)
        t = r.makeelement(qn("w:t"), {})
        t.text = teks
        t.set(qn("xml:space"), "preserve")
        r.append(t)

    # Hapus gambar contoh/lama yang mungkin masih tertanam di template.
    for drawing in tc.findall(".//" + qn("w:drawing")):
        induk = drawing.getparent()
        if induk is not None:
            induk.remove(drawing)

    # Cek dan sisipkan gambar TTD jika ada.
    file_ttd = _cari_file_ttd(teks, urutan, ttd_path)
    if file_ttd and doc_table is not None:
        try:
            cell = _Cell(tc, doc_table)
            paras = cell.paragraphs
            p_target = paras[len(paras) // 2] if len(paras) > 1 else paras[0]
            p_target.text = ""
            run = p_target.add_run()
            run.add_picture(str(file_ttd), height=Cm(1.8))
        except Exception as x:
            print(f"Peringatan: Gagal menyisipkan TTD gambar '{file_ttd}': {x}", file=sys.stderr)


TERBILANG = {1: "satu", 2: "dua", 3: "tiga", 4: "empat", 5: "lima",
             6: "enam", 7: "tujuh", 8: "delapan"}


def cells(tr):
    return tr.findall(qn("w:tc"))


def set_vmerge(tc, mode):
    """mode: 'restart' | 'continue' | None"""
    pr = tc.find(qn("w:tcPr"))
    if pr is None:
        pr = tc.makeelement(qn("w:tcPr"), {})
        tc.insert(0, pr)
    for v in pr.findall(qn("w:vMerge")):
        pr.remove(v)
    if mode is None:
        return
    v = pr.makeelement(qn("w:vMerge"), {})
    if mode == "restart":
        v.set(qn("w:val"), "restart")
    pr.append(v)


def blok_baris(tbl, baris_acuan: int, jumlah: int):
    """Sesuaikan jumlah baris sebuah blok agar menjadi `jumlah`, dengan
    mengkloning baris acuan. Mengembalikan daftar elemen <w:tr> blok itu."""
    trs = tbl.tr_lst
    acuan = trs[baris_acuan]
    # blok yang ada saat ini = baris acuan + baris sesudahnya yang label
    # kolom pertamanya kosong / vMerge continue
    panjang = 1
    for tr in trs[baris_acuan + 1:]:
        c0 = cells(tr)[0]
        teks = "".join(n.text or "" for n in c0.iter(qn("w:t"))).strip()
        pr = c0.find(qn("w:tcPr"))
        v = pr.find(qn("w:vMerge")) if pr is not None else None
        # vMerge 'restart' menandai blok BARU, bukan lanjutan
        vm = v is not None and v.get(qn("w:val")) != "restart"
        if teks == "" or vm:
            panjang += 1
        else:
            break

    blok = trs[baris_acuan: baris_acuan + panjang]
    while len(blok) < jumlah:
        baru = copy.deepcopy(blok[-1])
        blok[-1].addnext(baru)
        blok.append(baru)
    while len(blok) > jumlah:
        tbl.remove(blok.pop())

    for i, tr in enumerate(blok):
        set_vmerge(cells(tr)[0], "restart" if i == 0 else "continue")
        if i > 0:
            set_cell(cells(tr)[0], [""])
    return blok


# --------------------------------------------------------------------------
# Data referensi
# --------------------------------------------------------------------------
def normalisasi_kode(kode: object) -> str:
    """Samakan penulisan kode CPL/BK: huruf besar, tanpa tanda hubung/spasi.

    Dipakai bersama oleh generator dan webapp. Dulu hanya generator yang
    membuang tanda hubung, sehingga `CPL-08` pada berkas referensi dikenal
    validator sebagai CPL08 tetapi dikenal editor sebagai CPL-08 - dua bagian
    sistem tidak lagi merujuk hal yang sama.
    """
    return str(kode or "").strip().upper().replace("-", "").replace(" ", "")


def level_butir(item: dict) -> list[str]:
    """Daftar level target satu CPMK/Sub-CPMK, mis. ["C3", "A1", "P1"].

    Sumber kebenarannya kunci `bloom`, yang memang sudah berbentuk daftar dan
    ikut tercetak di dokumen. Kunci `level_target` lama (nilai tunggal) tetap
    dibaca sebagai cadangan supaya berkas lama tidak perlu dimigrasi.
    """
    nilai = item.get("bloom")
    if isinstance(nilai, str):
        nilai = [nilai]
    daftar = [str(x).strip().upper() for x in (nilai or []) if str(x).strip()]
    if not daftar:
        tunggal = str(item.get("level_target", "") or "").strip().upper()
        daftar = [tunggal] if tunggal else []
    hasil: list[str] = []
    for x in daftar:
        if x not in hasil:
            hasil.append(x)
    return hasil


def muat_referensi(kode_prodi: str = "ti"):
    """Muat referensi CPL & bahan kajian milik satu program studi
    (data/cpl/<kode_prodi>.md, data/bk/<kode_prodi>.md)."""
    def parse(path):
        d = {}
        if not path.exists():
            return d
        for baris in path.read_text(encoding="utf8").splitlines():
            baris = baris.strip()
            if not baris:
                continue
            kode, teks = baris.split(" - ", 1)
            d[normalisasi_kode(kode)] = teks.strip()
        return d
    return (parse(REF / "cpl" / f"{kode_prodi}.md"),
            parse(REF / "bk" / f"{kode_prodi}.md"))


# --------------------------------------------------------------------------
# Perhitungan turunan
# --------------------------------------------------------------------------
def estimasi_waktu(t: int, p: int) -> list[str]:
    kpb = []
    if t:
        kpb.append(f"{t} x {MENIT_TATAP_MUKA} menit (teori)")
    if p:
        kpb.append(f"{p} x {MENIT_PRAKTIKUM} menit (praktikum)")
    baris = ["Estimasi Waktu:", "KPB: " + " + ".join(kpb)]
    if t:
        baris.append(f"KPT: {t} x {MENIT_TERSTRUKTUR} menit")
        baris.append(f"KM: {t} x {MENIT_MANDIRI} menit")
    return baris


def peta_cpl_lokal(daftar_cpl: list[str]) -> dict[str, str]:
    """CPL prodi -> nomor lokal RPS (CPL01, CPL02, ...)."""
    return {kode: f"CPL{i:02d}" for i, kode in enumerate(daftar_cpl, 1)}


def muat_pengesahan_prodi(kode_prodi: str) -> list:
    """Ambil nama pengesah terbaru dari halaman/data Kelola Prodi."""
    path = REF / "prodi" / f"{kode_prodi}.yaml"
    if not path.exists():
        return []
    data = yaml.safe_load(path.read_text(encoding="utf8")) or {}
    pengesahan = data.get("pengesahan", [])
    return pengesahan if isinstance(pengesahan, list) else []


# --------------------------------------------------------------------------
# Pengisian dokumen
# --------------------------------------------------------------------------
def isi_identitas(doc, s, cpl_ref, bk_ref, lokal):
    tabel_docx = doc.tables[T_IDENT]
    tbl = tabel_docx._tbl
    trs = tbl.tr_lst
    sks_t, sks_p = s["sks_teori"], s["sks_praktikum"]
    sks = sks_t + sks_p

    c = cells(trs[0])
    set_cell(c[0], ["Mata Kuliah", s["nama_mk"].upper()])
    smt = int(s["semester"])
    set_cell(c[1], ["Semester", f"{smt} ({TERBILANG.get(smt, smt)})"])
    set_cell(c[2], ["SKS", f"{sks} ({sks_t}+{sks_p})" if sks_p else str(sks)])
    set_cell(c[3], ["Kode Mata Kuliah", s["kode_mk"]])

    c = cells(trs[1])
    set_cell(c[0], ["Program Studi", s["program_studi"]])
    set_cell(c[1], ["Dosen Pengampu", s["dosen_pengampu"]])
    set_cell(c[2], ["Bentuk Pembelajaran", s["bentuk_pembelajaran"]])

    c = cells(trs[2])
    for i, jabatan in enumerate(JABATAN_PENGESAH, 1):
        set_cell(c[i], [jabatan])

    c = cells(trs[3])
    daftar_pengesahan = s.get("pengesahan", []) or []
    for i in range(1, len(JABATAN_PENGESAH) + 1):
        item = daftar_pengesahan[i - 1] if len(daftar_pengesahan) >= i else ""
        if isinstance(item, dict):
            nama = item.get("nama", "")
            ttd_custom = item.get("ttd")
        else:
            nama = str(item)
            ttd_custom = None
        set_teks_paragraf_terakhir(
            c[i], nama, doc_table=tabel_docx, urutan=i, ttd_path=ttd_custom
        )

    # --- CPL (dinomori ulang secara lokal) ---
    blok = blok_baris(tbl, ROW_CPL, len(s["cpl"]))
    for tr, kode in zip(blok, s["cpl"]):
        c = cells(tr)
        set_cell(c[1], [lokal[kode]])
        set_cell(c[2], [cpl_ref[kode]])
    set_cell(cells(blok[0])[0], ["Capaian Pembelajaran Lulusan (CPL)"])

    geser = len(s["cpl"]) - 4

    # --- CPMK ---
    blok = blok_baris(tbl, ROW_CPMK + geser, len(s["cpmk"]))
    for tr, item in zip(blok, s["cpmk"]):
        ref = ",".join(lokal[k].replace("CPL", "") for k in item["cpl"])
        bloom = ",".join(level_butir(item))
        c = cells(tr)
        set_cell(c[1], [item["id"]])
        set_cell(c[2], [f"{item['deskripsi'].rstrip()} ({ref})({bloom})"])
    set_cell(cells(blok[0])[0], ["Capaian Pembelajaran Mata Kuliah (CPMK)"])
    geser += len(s["cpmk"]) - 5

    # --- Sub-CPMK ---
    blok = blok_baris(tbl, ROW_SUB + geser, len(s["sub_cpmk"]))
    for tr, item in zip(blok, s["sub_cpmk"]):
        ref = ",".join(str(k).replace("CPMK", "") for k in item.get("cpmk", []))
        teks = item["deskripsi"].rstrip()
        c = cells(tr)
        set_cell(c[1], [item["id"]])
        set_cell(c[2], [f"{teks} (CPMK{ref})" if ref else teks])
    set_cell(cells(blok[0])[0],
             ["Kemampuan akhir tiap tahapan belajar (Sub-CPMK)"])
    geser += len(s["sub_cpmk"]) - 16

    # --- Bahan kajian, materi, deskripsi, pustaka ---
    trs = tbl.tr_lst
    set_cell(cells(trs[ROW_BK + geser])[1],
             [f"{i}. {k} - {bk_ref[k]}" for i, k in enumerate(s["bahan_kajian"], 1)])
    set_cell(cells(trs[ROW_MATERI + geser])[1],
             [f"{i}. {m}" for i, m in enumerate(s["materi_kajian"], 1)])
    set_cell(cells(trs[ROW_DESK + geser])[1], [s["deskripsi_singkat"]], bold=False)
    set_cell(cells(trs[ROW_PUSTAKA + geser])[1],
             [f"[{i}] {p}" for i, p in enumerate(s["pustaka"], 1)])


def isi_mingguan(doc, s, lokal):
    tbl = doc.tables[T_MINGGU]._tbl
    trs = tbl.tr_lst
    sks_t, sks_p = s["sks_teori"], s["sks_praktikum"]

    c = cells(trs[2])
    set_cell(c[1], [s["kode_mk"]])
    set_cell(c[3], [f"{s['semester']} / {sks_t + sks_p}"])
    set_cell(c[5], [s["dosen_pengampu"]])
    c = cells(trs[3])
    set_cell(c[1], [s["nama_mk"]])
    set_cell(c[3], [s["periode"]])
    set_cell(c[5], [s["program_studi"]])

    proto_biasa = copy.deepcopy(trs[ROW_MG_BIASA])
    proto_ujian = copy.deepcopy(trs[ROW_MG_UJIAN])
    lama = trs[ROW_MG_BIASA:]
    for tr in lama:
        tbl.remove(tr)

    waktu = estimasi_waktu(sks_t, sks_p)
    sisip = trs[ROW_MG_BIASA - 1]

    for mg in s["mingguan"]:
        ujian = mg.get("ujian", False)
        tr = copy.deepcopy(proto_ujian if ujian else proto_biasa)
        c = cells(tr)
        set_cell(c[0], [str(mg["minggu"])])

        if ujian:
            set_cell(c[1], [mg["judul"]])
            set_cell(c[2], [mg["deskripsi"]])
        else:
            sub = ", ".join(f"CPMK{str(k).replace('CPMK','')}"
                            for k in mg.get("cpmk", []))
            set_cell(c[1], [f"{mg['sub_cpmk'].rstrip()} ({sub})" if sub
                            else mg["sub_cpmk"]])
            set_cell(c[2], [f"{i}) {x}" for i, x in enumerate(mg["indikator"], 1)])

        set_cell(c[3], ["Kriteria Penilaian:", mg["kriteria"], "",
                        "Bentuk Penilaian:", mg["bentuk_penilaian"]], bold=False)
        set_cell(c[4], [f"Bentuk: {mg.get('bentuk', s['bentuk_pembelajaran'])}",
                        f"Metode: {mg['metode']}"] + waktu +
                       ["", f"Tugas: {mg.get('tugas', '-')}"], bold=False)
        set_cell(c[5], ["Materi:", mg.get("materi", "-"), "",
                        "Pustaka:", mg.get("pustaka", "-")], bold=False)

        cpl_mg = ", ".join(lokal[k] for k in mg.get("cpl", []))
        set_cell(c[6], [cpl_mg, f"{mg['bobot']}%"])
        sisip.addnext(tr)
        sisip = tr


def buat_rps(path_spec: Path, keluaran: Path | None = None) -> Path:
    s = yaml.safe_load(path_spec.read_text(encoding="utf8"))
    periksa(s, path_spec.name)
    kode_prodi = s.get("prodi", "ti")
    pengesahan_prodi = muat_pengesahan_prodi(kode_prodi)
    if pengesahan_prodi:
        s["pengesahan"] = pengesahan_prodi
    cpl_ref, bk_ref = muat_referensi(kode_prodi)
    lokal = peta_cpl_lokal(s["cpl"])

    doc = Document(str(TEMPLATE))
    isi_identitas(doc, s, cpl_ref, bk_ref, lokal)
    isi_mingguan(doc, s, lokal)

    OUT.mkdir(exist_ok=True)
    keluaran = keluaran or OUT / f"RPS_{s['kode_mk']}_{s['nama_mk'].replace(' ', '_')}.docx"
    doc.save(str(keluaran))
    return keluaran


# --------------------------------------------------------------------------
# Validasi
# --------------------------------------------------------------------------
class Galat(Exception):
    pass


def temukan_kata_tidak_terukur(s: dict) -> list[dict]:
    """Temukan kata/frasa tidak terukur pada rumusan hasil belajar RPS."""
    temuan: list[dict] = []
    kamus = kko_parser.muat_kamus()

    def periksa_teks(komponen: str, identitas: str, teks: object) -> None:
        teks = str(teks or "").strip()
        if not teks:
            return
        hasil = kko_parser.parse_kko(teks, kamus=kamus)
        sudah_dilaporkan: set[str] = set()
        for item in hasil["tidak_terukur"]:
            kata = item["kata_kerja"]
            if kata in sudah_dilaporkan:
                continue
            sudah_dilaporkan.add(kata)
            temuan.append({
                "komponen": komponen,
                "identitas": identitas,
                "lokasi": f"{komponen} {identitas}".strip(),
                "teks": teks,
                "kata_kerja": kata,
                "alasan": item["alasan"],
            })

    for nomor, cpmk in enumerate(s.get("cpmk", []), 1):
        periksa_teks("CPMK", str(cpmk.get("id", nomor)), cpmk.get("deskripsi"))

    for nomor, sub in enumerate(s.get("sub_cpmk", []), 1):
        periksa_teks("Sub-CPMK", str(sub.get("id", nomor)), sub.get("deskripsi"))

    for nomor_minggu, minggu in enumerate(s.get("mingguan", []), 1):
        identitas_minggu = minggu.get("minggu", nomor_minggu)
        indikator = minggu.get("indikator", [])
        if isinstance(indikator, str):
            indikator = [indikator]
        for nomor_indikator, teks in enumerate(indikator or [], 1):
            periksa_teks(
                "Indikator",
                f"minggu {identitas_minggu}.{nomor_indikator}",
                teks,
            )

    return temuan


def bandingkan_level_kko(s: dict) -> list[dict]:
    """Bandingkan KKO utama CPMK/Sub-CPMK dengan ``level_target``.

    Fungsi mengembalikan seluruh status agar nanti dapat ditampilkan di UI.
    Hanya status ``tidak_sesuai`` yang menjadi galat pada validator utama.
    """
    hasil_perbandingan: list[dict] = []
    kamus = kko_parser.muat_kamus()
    level_valid = {str(x).upper() for x in kamus.get("level", {})}

    def periksa_item(komponen: str, nomor: int, item: dict) -> None:
        identitas = str(item.get("id", nomor))
        lokasi = f"{komponen} {identitas}"
        teks = str(item.get("deskripsi", "") or "").strip()
        target = level_butir(item)
        dasar = {
            "komponen": komponen,
            "identitas": identitas,
            "lokasi": lokasi,
            "teks": teks,
            "domain": ", ".join(sorted({kko_parser.domain_dari_level(x, kamus) for x in target} - {""})),
            "level_target": ", ".join(target),
            "kata_kerja": None,
            "level_terdeteksi": None,
            "kemungkinan_level": [],
        }

        utama = kko_parser.parse_kko(teks, kamus=kamus)["kko_utama"]
        rincian = {
            **dasar,
            "kata_kerja": utama["kata_kerja"] if utama else None,
            "level_terdeteksi": utama["level"] if utama else None,
            "kemungkinan_level": utama["kemungkinan_level"] if utama else [],
        }
        if utama and utama["kategori"] == "tidak_terukur":
            status = "kata_tidak_terukur"
        elif not target:
            status = "target_belum_ditentukan"
        elif not set(target) <= level_valid:
            status = "tidak_dapat_dibandingkan"
        elif utama is None:
            status = "kko_tidak_ditemukan"
        elif utama["kategori"] == "ambigu":
            status = (
                "perlu_konfirmasi"
                if set(utama["kemungkinan_level"]) & set(target)
                else "tidak_sesuai"
            )
        else:
            # Satu butir boleh memuat beberapa level lintas ranah, mis.
            # [C3, A1, P1]. KKO utama cukup cocok dengan salah satunya.
            status = "sesuai" if utama["level"] in target else "tidak_sesuai"
        hasil_perbandingan.append({**rincian, "status": status})

    for nomor, cpmk in enumerate(s.get("cpmk", []), 1):
        periksa_item("CPMK", nomor, cpmk)
    for nomor, sub in enumerate(s.get("sub_cpmk", []), 1):
        refs = sub.get("cpmk", []) or []
        deskripsi = kko_parser.normalisasi_teks(sub.get("deskripsi", ""))
        if not refs and re.match(
                r"^(uts|uas|ujian tengah semester|ujian akhir semester)\b", deskripsi):
            continue
        periksa_item("Sub-CPMK", nomor, sub)

    return hasil_perbandingan


def periksa_hubungan_capaian(s: dict) -> list[dict]:
    """Periksa rantai referensi CPMK -> Sub-CPMK -> indikator mingguan."""
    temuan: list[dict] = []

    def nomor_cpmk(nilai: object) -> str:
        return re.sub(r"^CPMK", "", str(nilai or "").strip(), flags=re.IGNORECASE)

    def tambah(kode: str, lokasi: str, pesan: str, **rincian: object) -> None:
        temuan.append({
            "kode": kode,
            "lokasi": lokasi,
            "pesan": pesan,
            **rincian,
        })

    cpmk_list = s.get("cpmk", []) or []
    sub_list = s.get("sub_cpmk", []) or []
    cpmk_map = {
        nomor_cpmk(item.get("id", nomor)): item
        for nomor, item in enumerate(cpmk_list, 1)
    }
    cakupan_cpmk: dict[str, set[str]] = {nomor: set() for nomor in cpmk_map}
    sub_reguler: list[dict] = []

    for nomor, sub in enumerate(sub_list, 1):
        identitas = str(sub.get("id", f"Sub-CPMK{nomor}"))
        deskripsi_normal = kko_parser.normalisasi_teks(sub.get("deskripsi", ""))
        refs = {nomor_cpmk(x) for x in (sub.get("cpmk", []) or []) if nomor_cpmk(x)}
        ujian_legacy = not refs and bool(re.match(
            r"^(uts|uas|ujian tengah semester|ujian akhir semester)\b",
            deskripsi_normal,
        ))
        if ujian_legacy:
            continue

        item = {
            "id": identitas,
            "deskripsi": str(sub.get("deskripsi", "") or "").strip(),
            "deskripsi_normal": deskripsi_normal,
            "cpmk": refs,
        }
        sub_reguler.append(item)
        if not refs:
            tambah(
                "sub_tanpa_cpmk",
                f"Sub-CPMK {identitas}",
                "tidak merujuk CPMK mana pun",
                sub_cpmk=identitas,
            )
        for ref in refs:
            if ref in cakupan_cpmk:
                cakupan_cpmk[ref].add(identitas)

    for nomor, sub_ids in cakupan_cpmk.items():
        if sub_ids:
            continue
        identitas = str(cpmk_map[nomor].get("id", f"CPMK{nomor}"))
        tambah(
            "cpmk_tanpa_sub",
            f"CPMK {identitas}",
            "belum dijabarkan oleh Sub-CPMK mana pun",
            cpmk=identitas,
        )

    sub_dari_id = {item["id"].casefold(): item for item in sub_reguler}
    sub_dari_deskripsi: dict[str, list[dict]] = {}
    for item in sub_reguler:
        if item["deskripsi_normal"]:
            sub_dari_deskripsi.setdefault(item["deskripsi_normal"], []).append(item)

    sub_dipakai: set[str] = set()
    for nomor, minggu in enumerate(s.get("mingguan", []) or [], 1):
        if minggu.get("ujian"):
            continue
        minggu_ke = minggu.get("minggu", nomor)
        lokasi = f"Minggu {minggu_ke}"
        referensi = str(minggu.get("sub_cpmk", "") or "").strip()
        kandidat: list[dict] = []
        if referensi.casefold() in sub_dari_id:
            kandidat = [sub_dari_id[referensi.casefold()]]
        else:
            kandidat = sub_dari_deskripsi.get(
                kko_parser.normalisasi_teks(referensi), []
            )

        sub_terpilih = None
        if not referensi:
            tambah(
                "minggu_tanpa_sub",
                lokasi,
                "belum merujuk Sub-CPMK",
                minggu=minggu_ke,
            )
        elif not kandidat:
            tambah(
                "referensi_sub_tidak_dikenal",
                lokasi,
                f"referensi Sub-CPMK '{referensi}' tidak ditemukan",
                minggu=minggu_ke,
                referensi=referensi,
            )
        elif len(kandidat) > 1:
            daftar_id = ", ".join(item["id"] for item in kandidat)
            tambah(
                "referensi_sub_ambigu",
                lokasi,
                f"referensi Sub-CPMK cocok dengan beberapa butir: {daftar_id}",
                minggu=minggu_ke,
                referensi=referensi,
            )
        else:
            sub_terpilih = kandidat[0]
            sub_dipakai.add(sub_terpilih["id"])

        if sub_terpilih is not None:
            cpmk_minggu = {
                nomor_cpmk(x) for x in (minggu.get("cpmk", []) or []) if nomor_cpmk(x)
            }
            if cpmk_minggu != sub_terpilih["cpmk"]:
                daftar_minggu = ", ".join(f"CPMK{x}" for x in sorted(cpmk_minggu)) or "-"
                daftar_sub = ", ".join(
                    f"CPMK{x}" for x in sorted(sub_terpilih["cpmk"])
                ) or "-"
                tambah(
                    "cpmk_minggu_tidak_konsisten",
                    lokasi,
                    f"CPMK mingguan [{daftar_minggu}] tidak konsisten dengan "
                    f"{sub_terpilih['id']} [{daftar_sub}]",
                    minggu=minggu_ke,
                    sub_cpmk=sub_terpilih["id"],
                )

        indikator = minggu.get("indikator", [])
        if isinstance(indikator, str):
            indikator = [indikator]
        indikator_terisi = [str(x).strip() for x in (indikator or []) if str(x).strip()]
        if not indikator_terisi:
            tambah(
                "minggu_tanpa_indikator",
                lokasi,
                "minimal satu indikator wajib diisi",
                minggu=minggu_ke,
            )

    for item in sub_reguler:
        if item["id"] in sub_dipakai:
            continue
        tambah(
            "sub_tidak_dipakai",
            f"Sub-CPMK {item['id']}",
            "belum digunakan dalam rencana mingguan",
            sub_cpmk=item["id"],
        )

    return temuan


def buat_laporan_mutu_kko(s: dict) -> dict:
    """Buat laporan terstruktur untuk panel Validasi Mutu KKO."""
    temuan_panel: list[dict] = []

    def tambah(severity: str, lokasi: str, pesan: str, kode: str) -> None:
        temuan_panel.append({
            "severity": severity,
            "lokasi": lokasi,
            "pesan": pesan,
            "kode": kode,
        })

    try:
        tidak_terukur = temukan_kata_tidak_terukur(s)
        alasan_tidak_terukur = {
            item["lokasi"]: item for item in tidak_terukur
        }
        perbandingan = bandingkan_level_kko(s)
    except kko_parser.KamusKKOError as x:
        return {
            "status": "gagal",
            "ringkasan": {"sesuai": 0, "peringatan": 0, "error": 1, "total": 0},
            "hasil_level": [],
            "temuan": [{
                "severity": "error",
                "lokasi": "Validator KKO",
                "pesan": str(x),
                "kode": "kamus_tidak_tersedia",
            }],
        }

    for item in perbandingan:
        status = item["status"]
        kata = item["kata_kerja"] or "-"
        kandidat = "/".join(item["kemungkinan_level"]) or "-"
        target = item["level_target"] or "-"
        if status == "tidak_sesuai":
            tambah(
                "error", item["lokasi"],
                f"KKO utama '{kata}' terdeteksi {kandidat}, tidak sesuai target {target}.",
                status,
            )
        elif status == "kata_tidak_terukur":
            rincian = alasan_tidak_terukur.get(item["lokasi"], {})
            alasan = rincian.get("alasan", "Tidak dapat diamati secara langsung.")
            tambah("error", item["lokasi"], f"KKO '{kata}' tidak terukur: {alasan}", status)
        elif status == "tidak_dapat_dibandingkan":
            tambah(
                "error", item["lokasi"],
                f"Level target '{target}' tidak dikenal dalam kamus KKO.",
                status,
            )
        elif status == "target_belum_ditentukan":
            tambahan = " KKO juga belum ditemukan." if not item["kata_kerja"] else ""
            tambah(
                "warning", item["lokasi"],
                f"Level target belum ditentukan.{tambahan}",
                status,
            )
        elif status == "kko_tidak_ditemukan":
            tambah(
                "warning", item["lokasi"],
                "KKO utama belum ditemukan dalam rumusan.",
                status,
            )
        elif status == "perlu_konfirmasi":
            tambah(
                "warning", item["lokasi"],
                f"KKO '{kata}' ambigu ({kandidat}); target {target} perlu dikonfirmasi dari konteks.",
                status,
            )

    lokasi_perbandingan = {item["lokasi"] for item in perbandingan}
    for item in tidak_terukur:
        if item["lokasi"] in lokasi_perbandingan:
            continue
        tambah(
            "error", item["lokasi"],
            f"KKO '{item['kata_kerja']}' tidak terukur: {item['alasan']}",
            "kata_tidak_terukur",
        )

    kamus = kko_parser.muat_kamus()
    for nomor_minggu, minggu in enumerate(s.get("mingguan", []) or [], 1):
        if minggu.get("ujian"):
            continue
        minggu_ke = minggu.get("minggu", nomor_minggu)
        indikator = minggu.get("indikator", [])
        if isinstance(indikator, str):
            indikator = [indikator]
        for nomor_indikator, teks in enumerate(indikator or [], 1):
            lokasi = f"Indikator minggu {minggu_ke}.{nomor_indikator}"
            if lokasi in {x["lokasi"] for x in tidak_terukur}:
                continue
            if not kko_parser.parse_kko(teks, kamus=kamus)["kko_utama"]:
                tambah(
                    "warning", lokasi,
                    f"KKO belum dikenali pada rumusan: {str(teks).strip()}",
                    "kko_indikator_tidak_ditemukan",
                )

    for item in periksa_hubungan_capaian(s):
        tambah("error", item["lokasi"], item["pesan"], item["kode"])

    jumlah_error = sum(x["severity"] == "error" for x in temuan_panel)
    jumlah_warning = sum(x["severity"] == "warning" for x in temuan_panel)
    jumlah_sesuai = sum(x["status"] == "sesuai" for x in perbandingan)
    status_panel = "gagal" if jumlah_error else ("peringatan" if jumlah_warning else "lulus")
    return {
        "status": status_panel,
        "ringkasan": {
            "sesuai": jumlah_sesuai,
            "peringatan": jumlah_warning,
            "error": jumlah_error,
            "total": len(perbandingan),
        },
        "hasil_level": perbandingan,
        "temuan": temuan_panel,
    }


def periksa(s: dict, nama: str):
    cpl_ref, bk_ref = muat_referensi(s.get("prodi", "ti"))
    e = []

    for k in ("kode_mk", "nama_mk", "semester", "sks_teori", "sks_praktikum",
              "program_studi", "dosen_pengampu", "cpl", "cpmk", "sub_cpmk",
              "bahan_kajian", "materi_kajian", "deskripsi_singkat", "pustaka",
              "mingguan"):
        if k not in s:
            e.append(f"kunci wajib '{k}' tidak ada")
    if e:
        raise Galat(f"{nama}:\n  - " + "\n  - ".join(e))

    for k in s["cpl"]:
        if normalisasi_kode(k) not in cpl_ref:
            e.append(f"CPL tidak dikenal: {k}")
    for k in s["bahan_kajian"]:
        if k not in bk_ref:
            e.append(f"BK tidak dikenal: {k}")

    if not s["cpmk"]:
        e.append("minimal harus ada satu CPMK")
    if not s["sub_cpmk"]:
        e.append("minimal harus ada satu Sub-CPMK")

    try:
        for item in temukan_kata_tidak_terukur(s):
            pesan = (
                f"{item['lokasi']}: kata/frasa tidak terukur "
                f"'{item['kata_kerja']}'"
            )
            if item["alasan"]:
                pesan += f": {item['alasan']}"
            e.append(pesan)
    except kko_parser.KamusKKOError as x:
        e.append(f"validator KKO tidak dapat dijalankan: {x}")

    try:
        for item in bandingkan_level_kko(s):
            if item["status"] != "tidak_sesuai":
                continue
            if item["level_terdeteksi"]:
                deteksi = item["level_terdeteksi"]
            else:
                deteksi = "/".join(item["kemungkinan_level"]) or "tidak diketahui"
            e.append(
                f"{item['lokasi']}: KKO utama '{item['kata_kerja']}' "
                f"terdeteksi {deteksi}, tidak sesuai level_target "
                f"{item['level_target']}"
            )
    except kko_parser.KamusKKOError as x:
        pesan = f"validator KKO tidak dapat dijalankan: {x}"
        if pesan not in e:
            e.append(pesan)

    for item in periksa_hubungan_capaian(s):
        e.append(f"{item['lokasi']}: {item['pesan']}")

    id_cpmk = {c["id"] for c in s["cpmk"]}
    if len(id_cpmk) != len(s["cpmk"]):
        e.append("ID CPMK tidak boleh duplikat")
    level_dikenal = {str(x).upper() for x in kko_parser.muat_kamus().get("level", {})}
    for c in s["cpmk"]:
        for lv in level_butir(c):
            if lv not in level_dikenal:
                e.append(f"{c['id']} memiliki level tidak valid: {lv}")
        for k in c["cpl"]:
            if k not in s["cpl"]:
                e.append(f"{c['id']} merujuk {k} yang tidak dibebankan pada MK ini")
    dipakai = {k for c in s["cpmk"] for k in c["cpl"]}
    for k in s["cpl"]:
        if k not in dipakai:
            e.append(f"{k} dibebankan pada MK tapi tidak dijabarkan ke CPMK manapun")

    id_sub_cpmk = {sc["id"] for sc in s["sub_cpmk"]}
    if len(id_sub_cpmk) != len(s["sub_cpmk"]):
        e.append("ID Sub-CPMK tidak boleh duplikat")
    for sc in s["sub_cpmk"]:
        for lv in level_butir(sc):
            if lv not in level_dikenal:
                e.append(f"{sc['id']} memiliki level tidak valid: {lv}")
        for k in sc.get("cpmk", []):
            if f"CPMK{str(k).replace('CPMK','')}" not in id_cpmk:
                e.append(f"{sc['id']} merujuk CPMK{k} yang tidak ada")

    n_mg = len(s["mingguan"])
    if n_mg != 16:
        e.append(f"jumlah baris mingguan {n_mg}, seharusnya 16")
    total = sum(m["bobot"] for m in s["mingguan"])
    if round(total, 2) != 100:
        e.append(f"total bobot penilaian {total}%, seharusnya 100%")
    for m in s["mingguan"]:
        for k in m.get("cpl", []):
            if k not in s["cpl"]:
                e.append(f"minggu {m['minggu']} merujuk {k} yang tidak dibebankan")
    if e:
        raise Galat(f"{nama}:\n  - " + "\n  - ".join(e))


# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="Generator RPS FTI Universitas Boyolali")
    ap.add_argument("spec", nargs="*", help="berkas YAML spesifikasi MK")
    ap.add_argument("--semua", action="store_true", help="proses seluruh data/rps/*.yaml")
    ap.add_argument("--periksa", action="store_true", help="validasi saja, tanpa membuat dokumen")
    a = ap.parse_args()

    berkas = [Path(p) for p in a.spec]
    if a.semua:
        berkas = sorted((REF / "rps").glob("*.yaml"))
    if not berkas:
        ap.error("sebutkan berkas YAML atau gunakan --semua")

    gagal = 0
    for b in berkas:
        try:
            if a.periksa:
                periksa(yaml.safe_load(b.read_text(encoding="utf8")), b.name)
                print(f"  OK    {b.name}")
            else:
                print(f"  OK    {buat_rps(b).name}")
        except Galat as x:
            gagal += 1
            print(f"  GAGAL {x}", file=sys.stderr)
        except Exception as x:
            gagal += 1
            print(f"  GAGAL {b.name}: {type(x).__name__}: {x}", file=sys.stderr)
    print(f"\n{len(berkas) - gagal}/{len(berkas)} berhasil")
    return 1 if gagal else 0


if __name__ == "__main__":
    sys.exit(main())
