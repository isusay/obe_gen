"""Generator materi kuliah per pertemuan berdasarkan data RPS."""
from __future__ import annotations

import re
from pathlib import Path

import yaml
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

import ai_provider

BASE = Path(__file__).resolve().parent
MATERI_DIR = BASE / "data" / "materi"
OUT_DIR = BASE / "out" / "materi"
KATA_PRAKTIK = ("praktikum", "praktik", "praktek", "laboratorium", "lab")


class MateriError(Exception):
    pass


def _minggu(rps: dict, nomor: int) -> dict:
    for item in rps.get("mingguan", []):
        if int(item.get("minggu", 0)) == nomor:
            return item
    raise MateriError(f"Pertemuan minggu {nomor} tidak ditemukan pada RPS.")


def jenis_pertemuan(rps: dict, nomor: int) -> str:
    """Klasifikasi berdasarkan metode per minggu; bentuk global hanya fallback."""
    item = _minggu(rps, nomor)
    if item.get("ujian") or nomor in (8, 16):
        return "evaluasi"
    metode = str(item.get("metode", "")).strip().lower()
    if not metode:
        metode = str(item.get("bentuk") or rps.get("bentuk_pembelajaran", "")).lower()
    return "praktikum" if any(kata in metode for kata in KATA_PRAKTIK) else "teori"


def path_draf(kode: str, nomor: int) -> Path:
    return MATERI_DIR / kode / f"minggu_{nomor:02d}.yaml"


def path_docx(kode: str, nomor: int, judul: str = "materi") -> Path:
    slug = re.sub(r"[^A-Za-z0-9]+", "_", judul).strip("_")[:60] or "materi"
    return OUT_DIR / kode / f"Pertemuan_{nomor:02d}_{slug}.docx"


def path_buku_ajar(kode: str, nama_mk: str = "materi") -> Path:
    slug = re.sub(r"[^A-Za-z0-9]+", "_", nama_mk).strip("_")[:60] or "materi"
    return OUT_DIR / kode / f"Buku_Ajar_{kode}_{slug}.docx"


def muat_draf(kode: str, nomor: int) -> dict | None:
    path = path_draf(kode, nomor)
    if not path.exists():
        return None
    try:
        data = yaml.safe_load(path.read_text(encoding="utf8")) or {}
    except yaml.YAMLError as x:
        raise MateriError(f"Draf materi tidak valid: {x}") from x
    if not isinstance(data, dict):
        raise MateriError("Draf materi harus berupa objek/map YAML.")
    return data


def validasi_draf(data: dict, kode: str, nomor: int) -> None:
    if not isinstance(data, dict):
        raise MateriError("Draf materi harus berupa objek/map.")
    if not kode:
        raise MateriError("Kode mata kuliah wajib tersedia.")
    if not 1 <= nomor <= 16:
        raise MateriError("Nomor pertemuan harus berada pada rentang 1-16.")
    kode_data = str(data.get("kode_mk", kode)).upper()
    if kode_data != kode:
        raise MateriError(f"Kode MK draf harus tetap {kode}.")
    if int(data.get("minggu", nomor)) != nomor:
        raise MateriError(f"Nomor minggu draf harus tetap {nomor}.")
    if data.get("jenis") not in ("teori", "praktikum", "evaluasi"):
        raise MateriError("Jenis materi harus teori, praktikum, atau evaluasi.")
    if not str(data.get("judul", "")).strip():
        raise MateriError("Judul materi wajib diisi.")
    if not isinstance(data.get("tujuan", []), list):
        raise MateriError("Tujuan materi harus berupa daftar.")
    rubrik = data.get("rubrik", [])
    if rubrik:
        try:
            bobot = [float(str(item.get("bobot", "")).replace("%", "").strip())
                     for item in rubrik if isinstance(item, dict)]
        except ValueError as x:
            raise MateriError("Bobot rubrik harus berupa angka.") from x
        if len(bobot) != len(rubrik) or round(sum(bobot), 2) != 100:
            raise MateriError("Total bobot rubrik harus tepat 100.")


def simpan_draf(data: dict, kode: str, nomor: int) -> Path:
    data = dict(data)
    data["kode_mk"] = kode
    data["minggu"] = nomor
    validasi_draf(data, kode, nomor)
    path = path_draf(kode, nomor)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=1000),
                    encoding="utf8")
    return path


def _referensi(rps: dict, item: dict) -> list[str]:
    semua = list(rps.get("pustaka", []))
    nomor = [int(x) for x in re.findall(r"\d+", str(item.get("pustaka", "")))]
    dipilih = [semua[i - 1] for i in nomor if 1 <= i <= len(semua)]
    return dipilih or semua


def _sub_cpmk(rps: dict, item: dict) -> dict:
    ref = str(item.get("sub_cpmk", ""))
    for sub in rps.get("sub_cpmk", []):
        if str(sub.get("id", "")) == ref:
            return sub
    return {"id": ref, "deskripsi": ref, "cpmk": item.get("cpmk", [])}


def sinkronkan_konteks(data: dict, rps: dict, nomor: int) -> dict:
    """Pastikan metadata draf selalu mengikuti RPS, bukan hasil suntingan/AI."""
    item = _minggu(rps, nomor)
    data = dict(data)
    data["kode_mk"] = str(rps.get("kode_mk", ""))
    data["nama_mk"] = str(rps.get("nama_mk", ""))
    data["minggu"] = nomor
    data["jenis"] = jenis_pertemuan(rps, nomor)
    data["status"] = "draf"
    data["sub_cpmk"] = item.get("sub_cpmk", "")
    data["indikator_rps"] = item.get("indikator", [])
    data["metode_rps"] = item.get("metode", "")
    data["materi_rps"] = item.get("materi", item.get("judul", ""))
    return data


SYSTEM = """\
Kamu menyusun materi kuliah perguruan tinggi dalam Bahasa Indonesia berdasarkan
data RPS yang diberikan. Materi harus selaras dengan Sub-CPMK, seluruh indikator,
materi pertemuan, metode pembelajaran, dan pustaka yang tersedia.

ATURAN WAJIB:
- Jangan mengarang kutipan, nomor halaman, edisi, hasil penelitian, atau sumber.
- Gunakan hanya pustaka dalam konteks. Jika konteks belum cukup, tulis kebutuhan
  verifikasi pada field `catatan_verifikasi`, bukan membuat referensi baru.
- Setiap indikator harus terwakili dalam pembahasan, aktivitas, latihan, atau evaluasi.
- Jika membuat rubrik, total bobot seluruh kriterianya harus tepat 100.
- Keluaran hanya YAML valid tanpa blok markdown dan tanpa penjelasan tambahan.
- Gunakan uraian substantif dan operasional, bukan sekadar daftar judul.
"""


SKEMA = {
    "teori": """\
jenis: teori
judul: ...
tujuan: [tujuan terukur, ...]
pendahuluan: ...
pokok_bahasan:
  - judul: ...
    uraian: ...
    contoh: [contoh atau studi kasus, ...]
aktivitas_pembelajaran: [aktivitas dosen/mahasiswa, ...]
latihan:
  - pertanyaan: ...
    petunjuk_jawaban: ...
rangkuman: [butir rangkuman, ...]
referensi: [referensi dari konteks, ...]
catatan_verifikasi: []
""",
    "praktikum": """\
jenis: praktikum
judul: ...
tujuan: [tujuan kerja terukur, ...]
prasyarat: [pengetahuan atau persiapan, ...]
alat_bahan: [alat, perangkat lunak, atau bahan, ...]
keselamatan: [aturan keselamatan/keamanan; kosongkan bila tidak relevan]
dasar_teori: ...
langkah_kerja:
  - langkah: 1
    instruksi: ...
    hasil_diharapkan: ...
hasil_akhir: [artefak atau bukti kerja, ...]
pertanyaan_evaluasi: [pertanyaan, ...]
tugas: ...
rubrik:
  - kriteria: ...
    bobot: 0
    deskripsi: ...
referensi: [referensi dari konteks, ...]
catatan_verifikasi: []
""",
    "evaluasi": """\
jenis: evaluasi
judul: ...
tujuan: [capaian yang dievaluasi, ...]
ruang_lingkup: [materi/capaian, ...]
kisi_kisi:
  - indikator: ...
    bentuk_soal: ...
    level_kognitif: ...
petunjuk_pelaksanaan: [petunjuk, ...]
contoh_soal: [contoh, ...]
rubrik:
  - kriteria: ...
    bobot: 0
    deskripsi: ...
referensi: [referensi dari konteks, ...]
catatan_verifikasi: []
""",
}


def _bersihkan_yaml(teks: str) -> str:
    teks = teks.strip()
    cocok = re.search(r"```(?:yaml)?\s*\n(.*?)```", teks, flags=re.S)
    return (cocok.group(1) if cocok else teks).strip() + "\n"


def buat_draf_ai(rps: dict, nomor: int) -> dict:
    item = _minggu(rps, nomor)
    jenis = jenis_pertemuan(rps, nomor)
    sub = _sub_cpmk(rps, item)
    konteks = {
        "mata_kuliah": {
            "kode": rps.get("kode_mk"), "nama": rps.get("nama_mk"),
            "semester": rps.get("semester"), "sks_teori": rps.get("sks_teori"),
            "sks_praktikum": rps.get("sks_praktikum"),
            "deskripsi": rps.get("deskripsi_singkat"),
        },
        "pertemuan": item,
        "sub_cpmk": sub,
        "materi_kajian": rps.get("materi_kajian", []),
        "pustaka_terpilih": _referensi(rps, item),
    }
    user = (
        f"Buat draf {jenis} untuk pertemuan minggu {nomor}.\n\n"
        f"KONTEKS RPS:\n{yaml.safe_dump(konteks, allow_unicode=True, sort_keys=False)}\n"
        f"SKEMA KELUARAN:\n{SKEMA[jenis]}"
    )
    jawaban = ai_provider.panggil(SYSTEM, user, max_tokens=8000, temperature=0.35)
    try:
        data = yaml.safe_load(_bersihkan_yaml(jawaban)) or {}
    except yaml.YAMLError as x:
        raise MateriError(f"Respons AI bukan YAML valid: {x}") from x
    if not isinstance(data, dict):
        raise MateriError("Respons AI tidak berupa objek materi.")

    data = sinkronkan_konteks(data, rps, nomor)
    validasi_draf(data, data["kode_mk"], nomor)
    return data


def _teks(value) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return yaml.safe_dump(value, allow_unicode=True, sort_keys=False).strip()
    return str(value).strip()


def _paragraf(doc: Document, value, *, bold: bool = False):
    teks = _teks(value)
    if not teks:
        return
    for bagian in teks.split("\n"):
        p = doc.add_paragraph()
        run = p.add_run(bagian)
        run.bold = bold
        p.paragraph_format.space_after = Pt(5)


def _daftar(doc: Document, items, style: str = "List Bullet"):
    for item in items if isinstance(items, list) else []:
        p = doc.add_paragraph(style=style)
        p.add_run(_teks(item))


def _judul_bagian(doc: Document, judul: str, level: int = 1):
    doc.add_heading(judul, level=level)


def _isi_umum(doc: Document, data: dict, level: int = 1):
    _judul_bagian(doc, "Tujuan Pembelajaran", level)
    _daftar(doc, data.get("tujuan", []))


def _isi_teori(doc: Document, data: dict, level: int = 1):
    _isi_umum(doc, data, level)
    _judul_bagian(doc, "Pendahuluan", level)
    _paragraf(doc, data.get("pendahuluan"))
    _judul_bagian(doc, "Materi Pembelajaran", level)
    for bagian in data.get("pokok_bahasan", []):
        if isinstance(bagian, dict):
            _judul_bagian(doc, _teks(bagian.get("judul", "Pokok Bahasan")),
                          min(level + 1, 9))
            _paragraf(doc, bagian.get("uraian"))
            contoh = bagian.get("contoh", [])
            if contoh:
                _paragraf(doc, "Contoh dan studi kasus:", bold=True)
                _daftar(doc, contoh)
        else:
            _paragraf(doc, bagian)
    _judul_bagian(doc, "Aktivitas Pembelajaran", level)
    _daftar(doc, data.get("aktivitas_pembelajaran", []))
    _judul_bagian(doc, "Latihan", level)
    for i, latihan in enumerate(data.get("latihan", []), 1):
        if isinstance(latihan, dict):
            _paragraf(doc, f"{i}. {_teks(latihan.get('pertanyaan'))}", bold=True)
            _paragraf(doc, f"Petunjuk jawaban: {_teks(latihan.get('petunjuk_jawaban'))}")
        else:
            _paragraf(doc, f"{i}. {_teks(latihan)}")
    _judul_bagian(doc, "Rangkuman", level)
    _daftar(doc, data.get("rangkuman", []))


def _isi_praktikum(doc: Document, data: dict, level: int = 1):
    _isi_umum(doc, data, level)
    for judul, kunci in (("Prasyarat", "prasyarat"), ("Alat dan Bahan", "alat_bahan"),
                         ("Keselamatan dan Keamanan", "keselamatan")):
        _judul_bagian(doc, judul, level)
        _daftar(doc, data.get(kunci, []))
    _judul_bagian(doc, "Dasar Teori", level)
    _paragraf(doc, data.get("dasar_teori"))
    _judul_bagian(doc, "Langkah Kerja", level)
    for i, langkah in enumerate(data.get("langkah_kerja", []), 1):
        if isinstance(langkah, dict):
            nomor = langkah.get("langkah", i)
            _paragraf(doc, f"Langkah {nomor}: {_teks(langkah.get('instruksi'))}", bold=True)
            _paragraf(doc, f"Hasil yang diharapkan: {_teks(langkah.get('hasil_diharapkan'))}")
        else:
            _paragraf(doc, f"{i}. {_teks(langkah)}")
    _judul_bagian(doc, "Hasil Akhir", level)
    _daftar(doc, data.get("hasil_akhir", []))
    _judul_bagian(doc, "Pertanyaan Evaluasi", level)
    _daftar(doc, data.get("pertanyaan_evaluasi", []), "List Number")
    _judul_bagian(doc, "Tugas", level)
    _paragraf(doc, data.get("tugas"))
    _tabel_rubrik(doc, data.get("rubrik", []), level)


def _tabel_rubrik(doc: Document, rubrik, level: int = 1):
    if not isinstance(rubrik, list) or not rubrik:
        return
    _judul_bagian(doc, "Rubrik Penilaian", level)
    tabel = doc.add_table(rows=1, cols=3)
    tabel.style = "Table Grid"
    for sel, teks in zip(tabel.rows[0].cells, ("Kriteria", "Bobot", "Deskripsi")):
        sel.text = teks
    for item in rubrik:
        item = item if isinstance(item, dict) else {"kriteria": item}
        sel = tabel.add_row().cells
        sel[0].text = _teks(item.get("kriteria"))
        sel[1].text = _teks(item.get("bobot"))
        sel[2].text = _teks(item.get("deskripsi"))


def _isi_evaluasi(doc: Document, data: dict, level: int = 1):
    _isi_umum(doc, data, level)
    _judul_bagian(doc, "Ruang Lingkup", level)
    _daftar(doc, data.get("ruang_lingkup", []))
    kisi = data.get("kisi_kisi", [])
    if kisi:
        _judul_bagian(doc, "Kisi-kisi", level)
        tabel = doc.add_table(rows=1, cols=3)
        tabel.style = "Table Grid"
        for sel, teks in zip(tabel.rows[0].cells,
                             ("Indikator", "Bentuk Soal", "Level Kognitif")):
            sel.text = teks
        for item in kisi:
            item = item if isinstance(item, dict) else {"indikator": item}
            sel = tabel.add_row().cells
            sel[0].text = _teks(item.get("indikator"))
            sel[1].text = _teks(item.get("bentuk_soal"))
            sel[2].text = _teks(item.get("level_kognitif"))
    _judul_bagian(doc, "Petunjuk Pelaksanaan", level)
    _daftar(doc, data.get("petunjuk_pelaksanaan", []))
    _judul_bagian(doc, "Contoh Soal", level)
    _daftar(doc, data.get("contoh_soal", []), "List Number")
    _tabel_rubrik(doc, data.get("rubrik", []), level)


def buat_docx(data: dict, keluaran: Path | None = None) -> Path:
    kode = str(data.get("kode_mk", "")).upper()
    nomor = int(data.get("minggu", 0))
    validasi_draf(data, kode, nomor)
    keluaran = keluaran or path_docx(kode, nomor, str(data.get("judul", "materi")))
    keluaran.parent.mkdir(parents=True, exist_ok=True)

    doc = Document()
    section = doc.sections[0]
    section.top_margin = Cm(2)
    section.bottom_margin = Cm(2)
    section.left_margin = Cm(2.2)
    section.right_margin = Cm(2.2)
    styles = doc.styles
    styles["Normal"].font.name = "Arial"
    styles["Normal"].font.size = Pt(10.5)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(str(data.get("judul", "Materi Kuliah")))
    run.bold = True
    run.font.size = Pt(16)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run(f"{data.get('nama_mk', '')} ({kode}) - Pertemuan {nomor}").italic = True

    tabel = doc.add_table(rows=4, cols=2)
    tabel.style = "Table Grid"
    meta = (
        ("Jenis", str(data.get("jenis", "")).title()),
        ("Sub-CPMK", _teks(data.get("sub_cpmk"))),
        ("Metode", _teks(data.get("metode_rps"))),
        ("Materi RPS", _teks(data.get("materi_rps"))),
    )
    for baris, (label, value) in zip(tabel.rows, meta):
        baris.cells[0].text = label
        baris.cells[1].text = value

    jenis = data["jenis"]
    if jenis == "praktikum":
        _isi_praktikum(doc, data)
    elif jenis == "evaluasi":
        _isi_evaluasi(doc, data)
    else:
        _isi_teori(doc, data)

    _judul_bagian(doc, "Referensi")
    _daftar(doc, data.get("referensi", []), "List Number")
    catatan = data.get("catatan_verifikasi", [])
    if catatan:
        _judul_bagian(doc, "Catatan untuk Ditinjau Dosen")
        _daftar(doc, catatan)

    doc.save(keluaran)
    return keluaran


def _field(paragraph, instruksi: str, teks_awal: str = "") -> None:
    """Tambahkan field Word (TOC/PAGE) yang dapat diperbarui saat dokumen dibuka."""
    mulai = OxmlElement("w:fldChar")
    mulai.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    instr.text = instruksi
    pisah = OxmlElement("w:fldChar")
    pisah.set(qn("w:fldCharType"), "separate")
    akhir = OxmlElement("w:fldChar")
    akhir.set(qn("w:fldCharType"), "end")
    run = paragraph.add_run()
    run._r.extend((mulai, instr, pisah))
    if teks_awal:
        paragraph.add_run(teks_awal)
    paragraph.add_run()._r.append(akhir)


def _minta_pembaruan_field(doc: Document) -> None:
    pengaturan = doc.settings._element
    lama = pengaturan.find(qn("w:updateFields"))
    if lama is not None:
        pengaturan.remove(lama)
    elemen = OxmlElement("w:updateFields")
    elemen.set(qn("w:val"), "true")
    pengaturan.append(elemen)


def _tambah_nomor_halaman(doc: Document) -> None:
    for section in doc.sections:
        paragraph = section.footer.paragraphs[0]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _field(paragraph, "PAGE", "1")


def _tabel_metadata(doc: Document, data: dict) -> None:
    tabel = doc.add_table(rows=4, cols=2)
    tabel.style = "Table Grid"
    meta = (
        ("Jenis", str(data.get("jenis", "")).title()),
        ("Sub-CPMK", _teks(data.get("sub_cpmk"))),
        ("Metode", _teks(data.get("metode_rps"))),
        ("Materi RPS", _teks(data.get("materi_rps"))),
    )
    for baris, (label, value) in zip(tabel.rows, meta):
        baris.cells[0].text = label
        baris.cells[1].text = value


def _isi_berdasarkan_jenis(doc: Document, data: dict, level: int = 1) -> None:
    jenis = data["jenis"]
    if jenis == "praktikum":
        _isi_praktikum(doc, data, level)
    elif jenis == "evaluasi":
        _isi_evaluasi(doc, data, level)
    else:
        _isi_teori(doc, data, level)


def buat_buku_ajar(rps: dict, daftar_draf: list[dict],
                    keluaran: Path | None = None) -> Path:
    """Gabungkan seluruh draf pertemuan menjadi satu DOCX buku ajar."""
    kode = str(rps.get("kode_mk", "")).strip().upper()
    nama = str(rps.get("nama_mk", "")).strip()
    if not kode or not nama:
        raise MateriError("Kode dan nama mata kuliah wajib tersedia untuk buku ajar.")

    minggu_rps = sorted(int(item.get("minggu", 0)) for item in rps.get("mingguan", []))
    minggu_draf = sorted(int(item.get("minggu", 0)) for item in daftar_draf)
    if not minggu_rps:
        raise MateriError("Rencana mingguan belum tersedia.")
    if minggu_draf != minggu_rps:
        kurang = sorted(set(minggu_rps) - set(minggu_draf))
        rincian = f" Pertemuan yang belum lengkap: {', '.join(map(str, kurang))}." if kurang else ""
        raise MateriError("Buku ajar hanya dapat dibuat setelah semua materi tersedia." + rincian)

    semua = sorted(daftar_draf, key=lambda item: int(item.get("minggu", 0)))
    for data in semua:
        validasi_draf(data, kode, int(data.get("minggu", 0)))

    keluaran = keluaran or path_buku_ajar(kode, nama)
    keluaran.parent.mkdir(parents=True, exist_ok=True)

    doc = Document()
    section = doc.sections[0]
    section.top_margin = Cm(2)
    section.bottom_margin = Cm(2)
    section.left_margin = Cm(2.2)
    section.right_margin = Cm(2.2)
    doc.styles["Normal"].font.name = "Arial"
    doc.styles["Normal"].font.size = Pt(10.5)

    # Sampul buku ajar.
    for _ in range(3):
        doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run("BUKU AJAR")
    run.bold = True
    run.font.size = Pt(24)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(nama.upper())
    run.bold = True
    run.font.size = Pt(20)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run(kode).italic = True
    doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run(f"Dosen Pengampu\n{_teks(rps.get('dosen_pengampu'))}").bold = True
    for _ in range(5):
        doc.add_paragraph()
    for teks in (
        _teks(rps.get("program_studi")),
        "FAKULTAS KOMUNIKASI DAN TEKNIK INFORMATIKA",
        "UNIVERSITAS BOYOLALI",
        _teks(rps.get("periode")),
    ):
        if teks:
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.add_run(teks.upper()).bold = True

    doc.add_page_break()
    _judul_bagian(doc, "Identitas Buku Ajar", 1)
    identitas = (
        ("Kode Mata Kuliah", kode),
        ("Nama Mata Kuliah", nama),
        ("Semester", _teks(rps.get("semester"))),
        ("Bobot", f"{rps.get('sks_teori', 0)} SKS teori + {rps.get('sks_praktikum', 0)} SKS praktikum"),
        ("Program Studi", _teks(rps.get("program_studi"))),
        ("Dosen Pengampu", _teks(rps.get("dosen_pengampu"))),
        ("Periode", _teks(rps.get("periode"))),
    )
    tabel = doc.add_table(rows=len(identitas), cols=2)
    tabel.style = "Table Grid"
    for baris, (label, value) in zip(tabel.rows, identitas):
        baris.cells[0].text = label
        baris.cells[1].text = value

    doc.add_page_break()
    _judul_bagian(doc, "Daftar Isi", 1)
    p = doc.add_paragraph()
    _field(p, 'TOC \\o "1-2" \\h \\z \\u',
           "Daftar isi akan diperbarui otomatis saat dokumen dibuka.")
    _minta_pembaruan_field(doc)

    for data in semua:
        nomor = int(data["minggu"])
        judul = str(data.get("judul", f"Materi Pertemuan {nomor}"))
        doc.add_page_break()
        _judul_bagian(doc, f"Pertemuan {nomor}: {judul}", 1)
        _tabel_metadata(doc, data)
        _isi_berdasarkan_jenis(doc, data, 2)
        _judul_bagian(doc, "Referensi", 2)
        _daftar(doc, data.get("referensi", []), "List Number")
        catatan = data.get("catatan_verifikasi", [])
        if catatan:
            _judul_bagian(doc, "Catatan untuk Ditinjau Dosen", 2)
            _daftar(doc, catatan)

    _tambah_nomor_halaman(doc)
    doc.core_properties.title = f"Buku Ajar {nama}"
    doc.core_properties.subject = f"Materi perkuliahan {kode} per pertemuan"
    doc.core_properties.author = _teks(rps.get("dosen_pengampu"))
    doc.save(keluaran)
    return keluaran
