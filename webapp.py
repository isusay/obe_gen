"""
Web app untuk Generator RPS FTI Universitas Boyolali.
=====================================================
Antarmuka browser di atas rps_generator.py: daftar MK, form penyusunan RPS,
mode YAML lanjutan, validasi, hasilkan .docx, dan unduh.

Pemakaian:
    pip install flask
    python webapp.py
    buka http://127.0.0.1:5000
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import secrets
from datetime import timedelta
from functools import wraps
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import yaml
from dotenv import load_dotenv
from flask import (Flask, abort, flash, redirect, render_template,
                    request, send_file, session, url_for)

import ai_fill
import ai_provider
import ai_assistant
import kko_ai
import auth
import database
import bootstrap_yaml
import materi_generator as materi
import rps_generator as gen

BASE = Path(__file__).resolve().parent
RPS_DIR = BASE / "data" / "rps"
PRODI_DIR = BASE / "data" / "prodi"
CPL_DIR = BASE / "data" / "cpl"
BK_DIR = BASE / "data" / "bk"
MATRIKS_DIR = BASE / "data" / "matriks"
MK_TI_MAPPED_CSV = BASE / "data" / "mk_ti_2024_mapped.csv"
SECRET_KEY_FILE = BASE / "data" / ".secret_key"
KODE_MK_POLA = re.compile(r"^[A-Z0-9]{3,15}$")
KODE_PRODI_POLA = re.compile(r"^[a-z0-9]{2,10}$")
KODE_BARIS_POLA = re.compile(r"^[A-Za-z0-9]{2,12}$")
NAMA_BERKAS_KODE_POLA = re.compile(r"^RPS_([A-Z0-9]{3,15})_")


def muat_matriks_prodi(kode: str) -> list[dict]:
    MATRIKS_DIR.mkdir(parents=True, exist_ok=True)
    f = MATRIKS_DIR / f"{kode}.csv"
    if not f.exists():
        if kode == "ti" and MK_TI_MAPPED_CSV.exists():
            f.write_bytes(MK_TI_MAPPED_CSV.read_bytes())
        else:
            return []
    
    daftar = []
    try:
        with open(f, mode="r", encoding="utf8") as fp:
            reader = csv.DictReader(fp)
            for i, r in enumerate(reader, 1):
                t = int(r.get("sks_teori", 0) or 0)
                p = int(r.get("sks_praktikum", 0) or 0)
                tot_val = r.get("sks_total", 0)
                tot = int(tot_val if tot_val != "" and tot_val is not None else (t + p))
                daftar.append({
                    "no": r.get("no", str(i)),
                    "kode_mk": (r.get("kode_mk", "") or "").strip().upper(),
                    "nama_mk": (r.get("nama_mk", "") or "").strip(),
                    "semester": int(r.get("semester", 1) or 1),
                    "sks_teori": t,
                    "sks_praktikum": p,
                    "sks_total": tot,
                    "prasyarat": (r.get("prasyarat", "") or "").strip(),
                    "cpl": (r.get("cpl", "") or "").strip(),
                    "bk": (r.get("bk", "") or "").strip(),
                    "alasan": (r.get("alasan", "") or "").strip(),
                })
    except Exception:
        pass
    return daftar


def simpan_matriks_prodi(kode: str, daftar: list[dict]) -> None:
    MATRIKS_DIR.mkdir(parents=True, exist_ok=True)
    f = MATRIKS_DIR / f"{kode}.csv"
    headers = ["no", "kode_mk", "nama_mk", "semester", "sks_teori", "sks_praktikum", "sks_total", "prasyarat", "cpl", "bk", "alasan"]
    with open(f, mode="w", encoding="utf8", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=headers)
        writer.writeheader()
        for i, item in enumerate(daftar, 1):
            t = int(item.get("sks_teori", 0) or 0)
            p = int(item.get("sks_praktikum", 0) or 0)
            writer.writerow({
                "no": i,
                "kode_mk": item.get("kode_mk", "").strip().upper(),
                "nama_mk": item.get("nama_mk", "").strip(),
                "semester": item.get("semester", 1),
                "sks_teori": t,
                "sks_praktikum": p,
                "sks_total": t + p,
                "prasyarat": item.get("prasyarat", "").strip(),
                "cpl": item.get("cpl", "").strip(),
                "bk": item.get("bk", "").strip(),
                "alasan": item.get("alasan", "").strip(),
            })


def bootstrap_rps_dari_matriks(kode_prodi: str, r: dict, timpa: bool = False, dibuat_oleh: str | None = None) -> bool:
    kode_mk = r["kode_mk"]
    f = RPS_DIR / f"{kode_mk}.yaml"
    if f.exists() and not timpa:
        return False
    prodi_data = muat_prodi(kode_prodi) or {}
    nama_prodi = prodi_data.get("nama", "Teknik Informatika")
    pengesahan = prodi_data.get("pengesahan", [])
    mk_dict = dict(r)
    mk_dict["prodi"] = kode_prodi
    konten = bootstrap_yaml.kerangka(mk_dict, program_studi=nama_prodi, pengesahan=pengesahan, dibuat_oleh=dibuat_oleh)
    RPS_DIR.mkdir(parents=True, exist_ok=True)
    f.write_text(konten, encoding="utf8")
    return True


load_dotenv(BASE / ".env")


def _muat_secret_key() -> str:
    if SECRET_KEY_FILE.exists():
        return SECRET_KEY_FILE.read_text(encoding="utf8").strip()
    SECRET_KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
    kunci = secrets.token_hex(32)
    SECRET_KEY_FILE.write_text(kunci, encoding="utf8")
    return kunci


app = Flask(__name__)
app.secret_key = _muat_secret_key()
app.permanent_session_lifetime = timedelta(days=14)

# Debug hanya kalau FLASK_ENV=development (lihat .env.example). Default aman:
# produksi. Pengembangan lokal memakai `flask run --debug`, tidak lewat sini.
MODE_PENGEMBANGAN = os.environ.get("FLASK_ENV", "production").strip().lower() == "development"

# Cookie sesi: HttpOnly dan SameSite=Lax selalu aktif. Secure hanya kalau
# aplikasi benar-benar dilayani lewat HTTPS -- set SESSION_COOKIE_SECURE=1
# di .env server setelah Nginx + sertifikat terpasang.
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE", "0").strip() == "1",
)

# Inisialisasi & sinkronisasi database dosen
database.init_db()
_password_admin_awal = auth.pastikan_admin_awal()
database.sync_dosen_from_yaml(auth.muat_pengguna())

if _password_admin_awal:
    print("=" * 60)
    print("Akun admin awal dibuat karena data/users.yaml belum ada:")
    print("  username: admin")
    print(f"  password: {_password_admin_awal}")
    print("Segera login lalu ganti password lewat menu Akun.")
    print("=" * 60)


def ai_terkonfigurasi() -> bool:
    try:
        ai_provider.muat_konfigurasi()
        return True
    except ai_provider.KonfigurasiAIError:
        return False


def current_user() -> dict | None:
    username = session.get("username")
    return auth.cari_pengguna(username) if username else None


def tujuan_aman(target: str | None) -> str:
    """Batasi redirect ke path internal saja, cegah open redirect lewat ?next=."""
    if not target:
        return url_for("index")
    pecah = urlsplit(target)
    if pecah.scheme or pecah.netloc or not pecah.path.startswith("/"):
        return url_for("index")
    return urlunsplit(("", "", pecah.path, pecah.query, pecah.fragment))


def login_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if not current_user():
            return redirect(url_for("login", next=request.path))
        return fn(*a, **kw)
    return wrapper


def admin_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        u = current_user()
        if not u:
            return redirect(url_for("login", next=request.path))
        if u["role"] != "admin":
            abort(403)
        return fn(*a, **kw)
    return wrapper


# --- Proteksi CSRF --------------------------------------------------------
# Token satu per sesi. Disuntikkan ke tiap form lewat variabel `csrf_token`,
# lalu diperiksa pada semua request yang mengubah keadaan.
METODE_AMAN = ("GET", "HEAD", "OPTIONS", "TRACE")


def token_csrf() -> str:
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(32)
    return session["_csrf"]


@app.before_request
def periksa_csrf():
    if request.method in METODE_AMAN:
        return
    dikirim = request.form.get("_csrf") or request.headers.get("X-CSRF-Token", "")
    tersimpan = session.get("_csrf", "")
    if not tersimpan or not dikirim or not secrets.compare_digest(dikirim, tersimpan):
        abort(400, description=(
            "Token CSRF tidak valid atau kedaluwarsa. "
            "Muat ulang halaman lalu ulangi."))


@app.context_processor
def suntik_user():
    return {
        "user_login": current_user(),
        "jabatan_pengesah": gen.JABATAN_PENGESAH,
        "csrf_token": token_csrf(),
    }


def pemilik_kode(kode: str) -> str | None:
    f = RPS_DIR / f"{kode}.yaml"
    if not f.exists():
        return None
    try:
        s = yaml.safe_load(f.read_text(encoding="utf8")) or {}
    except yaml.YAMLError:
        return None
    return s.get("dibuat_oleh") or None


def mk_ditugaskan(username: str) -> set[str]:
    """Kode MK yang ditugaskan ke seorang dosen lewat menu Penugasan Dosen Pengampu.

    Kepemilikan sebuah RPS datang dari dua arah: `dibuat_oleh` di berkas YAML
    (dosen yang membuat sendiri) dan tabel `penugasan` (ditugaskan prodi).
    Keduanya harus dihitung, kalau tidak MK yang ditugaskan tidak akan pernah
    muncul di daftar dosen bersangkutan.
    """
    if not username:
        return set()
    try:
        return {
            str(r.get("kode_mk", "")).strip().upper()
            for r in database.list_penugasan_by_dosen(username)
        }
    except Exception:
        return set()


def bisa_akses_mk(kode: str) -> bool:
    u = current_user()
    if not u:
        return False
    if u["role"] == "admin":
        return True
    if pemilik_kode(kode) == u["username"]:
        return True
    return kode.strip().upper() in mk_ditugaskan(u["username"])


def kode_dari_nama_berkas(nama_berkas: str) -> str | None:
    m = NAMA_BERKAS_KODE_POLA.match(nama_berkas)
    return m.group(1) if m else None


def _docx_rps_usang(kode: str, path_docx: Path) -> bool:
    """True jika DOCX lebih lama daripada RPS, Prodi, template, kode, atau TTD."""
    sumber_rps = RPS_DIR / f"{kode}.yaml"
    if not path_docx.exists() or not sumber_rps.exists():
        return True

    sumber = [sumber_rps, gen.TEMPLATE, Path(gen.__file__)]
    try:
        rps = yaml.safe_load(sumber_rps.read_text(encoding="utf8")) or {}
        prodi = PRODI_DIR / f"{rps.get('prodi', 'ti')}.yaml"
        if prodi.exists():
            sumber.append(prodi)
    except yaml.YAMLError:
        pass

    folder_ttd = BASE / "data" / "ttd"
    if folder_ttd.exists():
        sumber.append(folder_ttd)
        sumber.extend(p for p in folder_ttd.iterdir() if p.is_file())

    waktu_sumber = max(p.stat().st_mtime for p in sumber if p.exists())
    return path_docx.stat().st_mtime < waktu_sumber


def _perbarui_docx_rps(kode: str, path_docx: Path) -> None:
    """Bangun ulang artefak DOCX yang kedaluwarsa sebelum dikirim."""
    if _docx_rps_usang(kode, path_docx):
        gen.buat_rps(RPS_DIR / f"{kode}.yaml", path_docx)


def daftar_mk(pemilik: str | None = None):
    """Ringkasan tiap berkas YAML: kode, nama, status validasi, docx keluaran.
    Kalau pemilik diisi, hanya kembalikan MK dengan dibuat_oleh yang sama (untuk dosen)."""
    hasil = []
    ditugaskan = mk_ditugaskan(pemilik) if pemilik is not None else set()
    for f in sorted(RPS_DIR.glob("*.yaml")):
        kode = f.stem
        item = {"kode": kode, "berkas": f.name, "nama": "", "status": "OK",
                 "pesan": "", "docx": None, "semester": "", "sks": "",
                 "dosen": "", "prodi": "", "kode_prodi": "", "dibuat_oleh": ""}
        try:
            s = yaml.safe_load(f.read_text(encoding="utf8")) or {}
        except yaml.YAMLError as x:
            if pemilik is not None:
                continue  # tidak diketahui pemiliknya, jangan tampil ke dosen lain
            item["status"] = "GAGAL"
            item["pesan"] = f"YAMLError: {x}"
            hasil.append(item)
            continue

        item["dibuat_oleh"] = s.get("dibuat_oleh", "")
        if (pemilik is not None
                and item["dibuat_oleh"] != pemilik
                and kode.strip().upper() not in ditugaskan):
            continue
        try:
            item["nama"] = s.get("nama_mk", "")
            item["semester"] = s.get("semester", "")
            sks_t, sks_p = s.get("sks_teori"), s.get("sks_praktikum")
            if sks_t is not None and sks_p is not None:
                item["sks"] = sks_t + sks_p
            item["dosen"] = s.get("dosen_pengampu", "")
            item["prodi"] = s.get("program_studi", "")
            item["kode_prodi"] = item["prodi"].strip().lower()
            gen.periksa(s, f.name)
        except gen.Galat as x:
            item["status"] = "GAGAL"
            item["pesan"] = str(x)
        except Exception as x:
            item["status"] = "GAGAL"
            item["pesan"] = f"{type(x).__name__}: {x}"

        keluaran = gen.OUT / f"RPS_{kode}_{item['nama'].replace(' ', '_')}.docx" if item["nama"] else None
        if keluaran and keluaran.exists():
            item["docx"] = keluaran.name
        hasil.append(item)
    return hasil


def baca_daftar_kode(path: Path):
    """Baca berkas format `KODE - teks` per baris, dipakai untuk CPL & BK."""
    hasil = []
    if not path.exists():
        return hasil
    for baris in path.read_text(encoding="utf8").splitlines():
        baris = baris.strip()
        if not baris:
            continue
        kode, _, teks = baris.partition(" - ")
        if teks:
            hasil.append({"kode": gen.normalisasi_kode(kode), "teks": teks.strip()})
    return hasil


def tulis_daftar_kode(path: Path, baris_list):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(f"{b['kode']} - {b['teks']}" for b in baris_list) + "\n"
                     if baris_list else "", encoding="utf8")


def muat_prodi(kode):
    f = PRODI_DIR / f"{kode}.yaml"
    if not f.exists():
        return None
    s = yaml.safe_load(f.read_text(encoding="utf8")) or {}
    return {"kode": kode, "nama": s.get("nama", ""), "pengesahan": s.get("pengesahan", [])}


def cpl_bk_prodi(kode):
    """Referensi CPL & BK satu prodi sebagai dict {kode: teks}, dipakai form RPS Baru."""
    cpl = {b["kode"]: b["teks"] for b in baca_daftar_kode(CPL_DIR / f"{kode}.md")}
    bk = {b["kode"]: b["teks"] for b in baca_daftar_kode(BK_DIR / f"{kode}.md")}
    return cpl, bk


class DrafRPSError(ValueError):
    """Payload editor tidak bisa diubah menjadi dokumen RPS."""


def _render_editor(kode: str, isi: str, status: int = 200, saran_kko: dict | None = None):
    """Render editor form + YAML dari satu teks sumber."""
    rps = {}
    galat_yaml = ""
    try:
        termuat = yaml.safe_load(isi) or {}
        if not isinstance(termuat, dict):
            raise DrafRPSError("Isi YAML harus berupa objek/map pada tingkat teratas.")
        rps = termuat
    except (yaml.YAMLError, DrafRPSError) as x:
        galat_yaml = str(x)

    kode_prodi = str(rps.get("prodi", "ti"))
    prodi = muat_prodi(kode_prodi)
    cpl_ref, bk_ref = cpl_bk_prodi(kode_prodi) if prodi else ({}, {})
    latest_review = database.get_latest_ai_review(kode_prodi, kode)
    laporan_kko = gen.buat_laporan_mutu_kko(rps) if rps and not galat_yaml else None
    return render_template(
        "edit.html", kode=kode, isi=isi, rps=rps, galat_yaml=galat_yaml,
        prodi=prodi, cpl_ref=cpl_ref, bk_ref=bk_ref,
        latest_review=latest_review, laporan_kko=laporan_kko,
        saran_kko=saran_kko,
        ai_aktif=ai_terkonfigurasi()), status


def _draf_dari_request(kode: str, isi_awal: str) -> tuple[dict, str]:
    """Ambil draf dari editor form atau tab YAML dan normalkan ke teks YAML."""
    mode = request.form.get("mode", "yaml")
    normalisasi = mode == "form" or request.form.get("normalize_yaml") == "1"
    if mode == "form":
        try:
            s = json.loads(request.form.get("data_json", ""))
        except (TypeError, json.JSONDecodeError) as x:
            raise DrafRPSError(f"Data form tidak dapat dibaca: {x}") from x
        if not isinstance(s, dict):
            raise DrafRPSError("Data form harus berupa objek RPS.")
    else:
        isi = request.form.get("isi", isi_awal)
        try:
            s = yaml.safe_load(isi) or {}
        except yaml.YAMLError as x:
            raise DrafRPSError(f"YAML tidak valid: {x}") from x
        if not isinstance(s, dict):
            raise DrafRPSError("Isi YAML harus berupa objek/map pada tingkat teratas.")

    punya_kode = "kode_mk" in s
    kode_draf = str(s.get("kode_mk", kode)).strip().upper()
    if kode_draf != kode:
        raise DrafRPSError(
            f"Kode MK pada isi ({kode_draf or '-'}) harus tetap {kode} karena terkait nama berkas.")
    s["kode_mk"] = kode
    if normalisasi or not punya_kode:
        isi = yaml.safe_dump(s, allow_unicode=True, sort_keys=False, width=1000)
    return s, isi


def _muat_rps_materi(kode: str) -> dict:
    path = RPS_DIR / f"{kode}.yaml"
    if not path.exists():
        abort(404)
    if not bisa_akses_mk(kode):
        abort(403)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf8")) or {}
    except yaml.YAMLError as x:
        raise materi.MateriError(f"YAML RPS tidak valid: {x}") from x
    if not isinstance(data, dict):
        raise materi.MateriError("Isi RPS harus berupa objek/map YAML.")
    return data


def _daftar_materi(kode: str, rps: dict) -> list[dict]:
    hasil = []
    for item in rps.get("mingguan", []):
        nomor = int(item.get("minggu", 0))
        draf = materi.muat_draf(kode, nomor)
        docx = materi.path_docx(kode, nomor, draf.get("judul", "materi")) if draf else None
        hasil.append({
            "minggu": nomor,
            "judul_rps": item.get("judul") or item.get("materi") or f"Pertemuan {nomor}",
            "sub_cpmk": item.get("sub_cpmk", "-"),
            "metode": item.get("metode", "-"),
            "jenis": materi.jenis_pertemuan(rps, nomor),
            "draf": draf,
            "docx": docx if draf and _docx_materi_terkini(kode, nomor, draf) else None,
        })
    return hasil


def _docx_materi_terkini(kode: str, nomor: int, data: dict) -> bool:
    docx = materi.path_docx(kode, nomor, data.get("judul", "materi"))
    draf = materi.path_draf(kode, nomor)
    return (docx.exists() and draf.exists()
            and docx.stat().st_mtime >= draf.stat().st_mtime)


def _buku_ajar_terkini(kode: str, rps: dict, daftar: list[dict]) -> bool:
    path = materi.path_buku_ajar(kode, str(rps.get("nama_mk", "materi")))
    if not path.exists() or not daftar or not all(item.get("docx") for item in daftar):
        return False
    sumber = [RPS_DIR / f"{kode}.yaml"] + [item["docx"] for item in daftar]
    return path.stat().st_mtime >= max(item.stat().st_mtime for item in sumber)


def _render_materi_editor(kode: str, nomor: int, data: dict, isi: str | None = None,
                           status: int = 200):
    isi = isi if isi is not None else yaml.safe_dump(
        data, allow_unicode=True, sort_keys=False, width=1000)
    return render_template(
        "materi_edit.html", kode=kode, nomor=nomor, materi=data, isi=isi,
        docx_ada=_docx_materi_terkini(kode, nomor, data),
        ai_aktif=ai_terkonfigurasi()), status


def daftar_prodi():
    """Ringkasan tiap prodi: kode, nama, jumlah CPL, jumlah BK, jumlah MK."""
    hasil = []
    for f in sorted(PRODI_DIR.glob("*.yaml")):
        kode = f.stem
        try:
            s = yaml.safe_load(f.read_text(encoding="utf8")) or {}
        except yaml.YAMLError:
            s = {}
        hasil.append({
            "kode": kode,
            "nama": s.get("nama", ""),
            "pengesahan": s.get("pengesahan", []),
            "jumlah_cpl": len(baca_daftar_kode(CPL_DIR / f"{kode}.md")),
            "jumlah_bk": len(baca_daftar_kode(BK_DIR / f"{kode}.md")),
            "jumlah_mk": len(muat_matriks_prodi(kode)),
        })
    return hasil


@app.route("/")
@login_required
def index():
    u = current_user()
    pemilik = None if u["role"] == "admin" else u["username"]
    mk_list = daftar_mk(pemilik)
    return render_template("index.html", daftar=mk_list, daftar_prodi=daftar_prodi(),
                           ai_aktif=ai_terkonfigurasi())


@app.route("/prodi")
@login_required
def prodi_daftar():
    return render_template("prodi_daftar.html", daftar=daftar_prodi(), ai_aktif=ai_terkonfigurasi())


@app.route("/prodi/baru", methods=["GET"])
@admin_required
def prodi_baru_form():
    return render_template("prodi_baru.html", f=request.args, ai_aktif=ai_terkonfigurasi())


@app.route("/prodi/baru", methods=["POST"])
@admin_required
def prodi_baru_buat():
    f = request.form

    def ulang(pesan):
        flash(pesan, "error")
        return render_template("prodi_baru.html", f=f, ai_aktif=ai_terkonfigurasi()), 400

    kode = f.get("kode", "").strip().lower()
    nama = f.get("nama", "").strip()
    pengesahan = [p.strip() for p in f.getlist("pengesahan") if p.strip()]

    if not KODE_PRODI_POLA.match(kode):
        return ulang("Kode prodi wajib diisi: huruf kecil/angka, 2-10 karakter.")
    if not nama:
        return ulang("Nama prodi wajib diisi.")
    if (PRODI_DIR / f"{kode}.yaml").exists():
        return ulang(f"Prodi '{kode}' sudah ada.")

    PRODI_DIR.mkdir(parents=True, exist_ok=True)
    (PRODI_DIR / f"{kode}.yaml").write_text(
        yaml.safe_dump({"kode": kode, "nama": nama, "pengesahan": pengesahan},
                        allow_unicode=True, sort_keys=False),
        encoding="utf8")
    flash(f"Prodi '{nama}' dibuat. Lengkapi daftar CPL, bahan kajian, dan matriks kurikulumnya.", "ok")
    return redirect(url_for("prodi_detail", kode=kode))


@app.route("/prodi/<kode>")
@login_required
def prodi_detail(kode):
    f = PRODI_DIR / f"{kode}.yaml"
    if not f.exists():
        abort(404)
    s = yaml.safe_load(f.read_text(encoding="utf8")) or {}
    matriks = muat_matriks_prodi(kode)
    tot_t = sum(m["sks_teori"] for m in matriks)
    tot_p = sum(m["sks_praktikum"] for m in matriks)
    tot_sks = sum(m["sks_total"] for m in matriks)

    rps_ada = {f.stem.upper() for f in RPS_DIR.glob("*.yaml")} if RPS_DIR.exists() else set()
    for m in matriks:
        m["rps_ada"] = m["kode_mk"] in rps_ada
        pengampu = database.list_penugasan_by_mk(kode, m["kode_mk"])
        m["dosen_pengampu"] = [p["dosen_nama"] for p in pengampu]

    return render_template("prodi_detail.html", kode=kode, nama=s.get("nama", ""),
                            pengesahan=s.get("pengesahan", []),
                            cpl=baca_daftar_kode(CPL_DIR / f"{kode}.md"),
                            bk=baca_daftar_kode(BK_DIR / f"{kode}.md"),
                            matriks=matriks, tot_t=tot_t, tot_p=tot_p, tot_sks=tot_sks,
                            ai_aktif=ai_terkonfigurasi())


@app.route("/prodi/<kode>/simpan", methods=["POST"])
@admin_required
def prodi_simpan(kode):
    f = PRODI_DIR / f"{kode}.yaml"
    if not f.exists():
        abort(404)
    nama = request.form.get("nama", "").strip()
    pengesahan = [p.strip() for p in request.form.getlist("pengesahan") if p.strip()]
    if not nama:
        flash("Nama prodi wajib diisi.", "error")
        return redirect(url_for("prodi_detail", kode=kode))
    f.write_text(yaml.safe_dump({"kode": kode, "nama": nama, "pengesahan": pengesahan},
                                 allow_unicode=True, sort_keys=False), encoding="utf8")
    flash("Data prodi disimpan.", "ok")
    return redirect(url_for("prodi_detail", kode=kode))


@app.route("/prodi/<kode>/hapus", methods=["POST"])
@admin_required
def prodi_hapus(kode):
    f = PRODI_DIR / f"{kode}.yaml"
    if not f.exists():
        abort(404)
    f.unlink()
    for d in (CPL_DIR, BK_DIR, MATRIKS_DIR):
        ext = ".csv" if d == MATRIKS_DIR else ".md"
        p = d / f"{kode}{ext}"
        if p.exists():
            p.unlink()
    flash(f"Prodi '{kode}' dihapus.", "ok")
    return redirect(url_for("prodi_daftar"))


@app.route("/prodi/<kode>/<jenis>/tambah", methods=["POST"])
@admin_required
def prodi_baris_tambah(kode, jenis):
    if jenis not in ("cpl", "bk"):
        abort(404)
    if not (PRODI_DIR / f"{kode}.yaml").exists():
        abort(404)
    path = (CPL_DIR if jenis == "cpl" else BK_DIR) / f"{kode}.md"
    kode_baris = request.form.get("kode", "").strip().upper()
    teks = request.form.get("teks", "").strip()

    if not KODE_BARIS_POLA.match(kode_baris):
        flash("Kode wajib diisi: huruf/angka, 2-12 karakter.", "error")
        return redirect(url_for("prodi_detail", kode=kode))
    if not teks:
        flash("Rumusan tidak boleh kosong.", "error")
        return redirect(url_for("prodi_detail", kode=kode))

    daftar = baca_daftar_kode(path)
    if any(b["kode"] == kode_baris for b in daftar):
        flash(f"Kode '{kode_baris}' sudah dipakai.", "error")
        return redirect(url_for("prodi_detail", kode=kode))

    daftar.append({"kode": kode_baris, "teks": teks})
    tulis_daftar_kode(path, daftar)
    flash(f"{kode_baris} ditambahkan.", "ok")
    return redirect(url_for("prodi_detail", kode=kode))


@app.route("/prodi/<kode>/<jenis>/hapus/<kode_baris>", methods=["POST"])
@admin_required
def prodi_baris_hapus(kode, jenis, kode_baris):
    if jenis not in ("cpl", "bk"):
        abort(404)
    path = (CPL_DIR if jenis == "cpl" else BK_DIR) / f"{kode}.md"
    daftar = [b for b in baca_daftar_kode(path) if b["kode"] != kode_baris]
    tulis_daftar_kode(path, daftar)
    flash(f"{kode_baris} dihapus.", "ok")
    return redirect(url_for("prodi_detail", kode=kode))


@app.route("/prodi/<kode>/<jenis>/edit/<kode_baris>", methods=["POST"])
@admin_required
def prodi_baris_edit(kode, jenis, kode_baris):
    if jenis not in ("cpl", "bk"):
        abort(404)
    if not (PRODI_DIR / f"{kode}.yaml").exists():
        abort(404)
    path = (CPL_DIR if jenis == "cpl" else BK_DIR) / f"{kode}.md"
    kode_baru = request.form.get("kode_baru", "").strip().upper()
    teks = request.form.get("teks", "").strip()

    if not KODE_BARIS_POLA.match(kode_baru):
        flash("Kode wajib diisi: huruf/angka, 2-12 karakter.", "error")
        return redirect(url_for("prodi_detail", kode=kode))
    if not teks:
        flash("Rumusan tidak boleh kosong.", "error")
        return redirect(url_for("prodi_detail", kode=kode))

    daftar = baca_daftar_kode(path)
    idx = next((i for i, b in enumerate(daftar) if b["kode"] == kode_baris), None)
    if idx is None:
        abort(404)

    if kode_baru != kode_baris and any(b["kode"] == kode_baru for b in daftar):
        flash(f"Kode '{kode_baru}' sudah digunakan.", "error")
        return redirect(url_for("prodi_detail", kode=kode))

    daftar[idx] = {"kode": kode_baru, "teks": teks}
    tulis_daftar_kode(path, daftar)
    flash(f"Data '{kode_baru}' diperbarui.", "ok")
    return redirect(url_for("prodi_detail", kode=kode))



@app.route("/prodi/<kode>/matriks/tambah", methods=["POST"])
@admin_required
def prodi_matriks_tambah(kode):
    if not (PRODI_DIR / f"{kode}.yaml").exists():
        abort(404)
    kode_mk = request.form.get("kode_mk", "").strip().upper()
    nama_mk = request.form.get("nama_mk", "").strip()
    semester = int(request.form.get("semester", 1) or 1)
    sks_teori = int(request.form.get("sks_teori", 0) or 0)
    sks_praktikum = int(request.form.get("sks_praktikum", 0) or 0)
    prasyarat = request.form.get("prasyarat", "").strip()
    cpl_list = [c.strip().upper() for c in request.form.getlist("cpl") if c.strip()]
    bk_list = [b.strip().upper() for b in request.form.getlist("bk") if b.strip()]
    alasan = request.form.get("alasan", "").strip()
    buat_rps = request.form.get("buat_rps") == "1"

    if not KODE_MK_POLA.match(kode_mk):
        flash("Kode MK wajib diisi: 3-15 karakter huruf kapital/angka.", "error")
        return redirect(url_for("prodi_detail", kode=kode))
    if not nama_mk:
        flash("Nama MK wajib diisi.", "error")
        return redirect(url_for("prodi_detail", kode=kode))

    matriks = muat_matriks_prodi(kode)
    if any(m["kode_mk"] == kode_mk for m in matriks):
        flash(f"Kode MK '{kode_mk}' sudah ada dalam matriks kurikulum.", "error")
        return redirect(url_for("prodi_detail", kode=kode))

    item = {
        "no": len(matriks) + 1,
        "kode_mk": kode_mk,
        "nama_mk": nama_mk,
        "semester": semester,
        "sks_teori": sks_teori,
        "sks_praktikum": sks_praktikum,
        "sks_total": sks_teori + sks_praktikum,
        "prasyarat": prasyarat,
        "cpl": "; ".join(cpl_list),
        "bk": "; ".join(bk_list),
        "alasan": alasan,
    }
    matriks.append(item)
    simpan_matriks_prodi(kode, matriks)

    msg = f"Mata kuliah '{kode_mk} - {nama_mk}' ditambahkan ke matriks."
    if buat_rps:
        u = current_user()
        dibuat = u["username"] if u else None
        if bootstrap_rps_dari_matriks(kode, item, dibuat_oleh=dibuat):
            msg += " Kerangka RPS (.yaml) berhasil dibuat."
        else:
            msg += " Berkas RPS (.yaml) sudah ada sebelumnya."
    flash(msg, "ok")
    return redirect(url_for("prodi_detail", kode=kode))


@app.route("/prodi/<kode>/matriks/edit/<kode_mk>", methods=["GET"])
@admin_required
def prodi_matriks_edit_form(kode, kode_mk):
    prodi_data = muat_prodi(kode)
    if not prodi_data:
        abort(404)
    matriks = muat_matriks_prodi(kode)
    item = next((m for m in matriks if m["kode_mk"] == kode_mk), None)
    if not item:
        abort(404)
    cpl_semua = baca_daftar_kode(CPL_DIR / f"{kode}.md")
    bk_semua = baca_daftar_kode(BK_DIR / f"{kode}.md")
    cpl_terpilih = set(c.strip() for c in item.get("cpl", "").split(";") if c.strip())
    bk_terpilih = set(b.strip() for b in item.get("bk", "").split(";") if b.strip())
    return render_template("matriks_edit.html", kode=kode, nama_prodi=prodi_data["nama"],
                            mk=item, cpl_semua=cpl_semua, bk_semua=bk_semua,
                            cpl_terpilih=cpl_terpilih, bk_terpilih=bk_terpilih,
                            ai_aktif=ai_terkonfigurasi())


@app.route("/prodi/<kode>/matriks/edit/<kode_mk>", methods=["POST"])
@admin_required
def prodi_matriks_edit_simpan(kode, kode_mk):
    matriks = muat_matriks_prodi(kode)
    idx = next((i for i, m in enumerate(matriks) if m["kode_mk"] == kode_mk), None)
    if idx is None:
        abort(404)
    
    kode_mk_baru = request.form.get("kode_mk_baru", "").strip().upper()
    nama_mk = request.form.get("nama_mk", "").strip()
    semester = int(request.form.get("semester", 1) or 1)
    sks_teori = int(request.form.get("sks_teori", 0) or 0)
    sks_praktikum = int(request.form.get("sks_praktikum", 0) or 0)
    prasyarat = request.form.get("prasyarat", "").strip()
    cpl_list = [c.strip().upper() for c in request.form.getlist("cpl") if c.strip()]
    bk_list = [b.strip().upper() for b in request.form.getlist("bk") if b.strip()]
    alasan = request.form.get("alasan", "").strip()

    if not KODE_MK_POLA.match(kode_mk_baru):
        flash("Kode MK wajib diisi: 3-15 karakter huruf kapital/angka.", "error")
        return redirect(url_for("prodi_matriks_edit_form", kode=kode, kode_mk=kode_mk))
    if not nama_mk:
        flash("Nama MK wajib diisi.", "error")
        return redirect(url_for("prodi_matriks_edit_form", kode=kode, kode_mk=kode_mk))

    if kode_mk_baru != kode_mk and any(m["kode_mk"] == kode_mk_baru for m in matriks):
        flash(f"Kode MK '{kode_mk_baru}' sudah digunakan.", "error")
        return redirect(url_for("prodi_matriks_edit_form", kode=kode, kode_mk=kode_mk))

    matriks[idx] = {
        "no": matriks[idx].get("no", idx + 1),
        "kode_mk": kode_mk_baru,
        "nama_mk": nama_mk,
        "semester": semester,
        "sks_teori": sks_teori,
        "sks_praktikum": sks_praktikum,
        "sks_total": sks_teori + sks_praktikum,
        "prasyarat": prasyarat,
        "cpl": "; ".join(cpl_list),
        "bk": "; ".join(bk_list),
        "alasan": alasan,
    }
    simpan_matriks_prodi(kode, matriks)
    flash(f"Data MK '{kode_mk_baru}' diperbarui.", "ok")
    return redirect(url_for("prodi_detail", kode=kode))


@app.route("/prodi/<kode>/matriks/hapus/<kode_mk>", methods=["POST"])
@admin_required
def prodi_matriks_hapus(kode, kode_mk):
    matriks = [m for m in muat_matriks_prodi(kode) if m["kode_mk"] != kode_mk]
    simpan_matriks_prodi(kode, matriks)
    flash(f"MK '{kode_mk}' dihapus dari matriks kurikulum.", "ok")
    return redirect(url_for("prodi_detail", kode=kode))


@app.route("/prodi/<kode>/matriks/bootstrap_satu/<kode_mk>", methods=["POST"])
@admin_required
def prodi_matriks_bootstrap_satu(kode, kode_mk):
    matriks = muat_matriks_prodi(kode)
    item = next((m for m in matriks if m["kode_mk"] == kode_mk), None)
    if not item:
        abort(404)
    u = current_user()
    dibuat = u["username"] if u else None
    if bootstrap_rps_dari_matriks(kode, item, timpa=True, dibuat_oleh=dibuat):
        flash(f"Kerangka RPS '{kode_mk}' berhasil dibuat/diperbarui.", "ok")
    else:
        flash(f"Gagal membuat kerangka RPS '{kode_mk}'.", "error")
    return redirect(url_for("prodi_detail", kode=kode))


@app.route("/prodi/<kode>/matriks/bootstrap_semua", methods=["POST"])
@admin_required
def prodi_matriks_bootstrap_semua(kode):
    matriks = muat_matriks_prodi(kode)
    u = current_user()
    dibuat = u["username"] if u else None
    count = 0
    for item in matriks:
        if bootstrap_rps_dari_matriks(kode, item, timpa=False, dibuat_oleh=dibuat):
            count += 1
    flash(f"{count} kerangka RPS baru berhasil dibuat dari matriks kurikulum.", "ok")
    return redirect(url_for("prodi_detail", kode=kode))


@app.route("/prodi/<kode>/matriks/export")
@login_required
def prodi_matriks_export(kode):
    matriks = muat_matriks_prodi(kode)
    simpan_matriks_prodi(kode, matriks)
    f = MATRIKS_DIR / f"{kode}.csv"
    return send_file(f, as_attachment=True, download_name=f"matriks_kurikulum_{kode}.csv", mimetype="text/csv")


@app.route("/prodi/<kode>/matriks/import", methods=["POST"])
@admin_required
def prodi_matriks_import(kode):
    berkas = request.files.get("file_csv")
    if not berkas or not berkas.filename.endswith(".csv"):
        flash("Silakan pilih berkas .csv yang valid.", "error")
        return redirect(url_for("prodi_detail", kode=kode))
    try:
        content = berkas.read().decode("utf8")
        reader = csv.DictReader(io.StringIO(content))
        daftar = []
        for i, r in enumerate(reader, 1):
            k = (r.get("kode_mk", "") or "").strip().upper()
            n = (r.get("nama_mk", "") or "").strip()
            if not k or not n:
                continue
            t = int(r.get("sks_teori", 0) or 0)
            p = int(r.get("sks_praktikum", 0) or 0)
            tot_val = r.get("sks_total", 0)
            tot = int(tot_val if tot_val != "" and tot_val is not None else (t + p))
            daftar.append({
                "no": i,
                "kode_mk": k,
                "nama_mk": n,
                "semester": int(r.get("semester", 1) or 1),
                "sks_teori": t,
                "sks_praktikum": p,
                "sks_total": tot,
                "prasyarat": (r.get("prasyarat", "") or "").strip(),
                "cpl": (r.get("cpl", "") or "").strip(),
                "bk": (r.get("bk", "") or "").strip(),
                "alasan": (r.get("alasan", "") or "").strip(),
            })
        simpan_matriks_prodi(kode, daftar)
        flash(f"Matriks kurikulum berhasil diimpor ({len(daftar)} mata kuliah).", "ok")
    except Exception as x:
        flash(f"Gagal mengimpor CSV: {x}", "error")
    return redirect(url_for("prodi_detail", kode=kode))



@app.route("/baru", methods=["GET"])
@login_required
def baru_form():
    daftar = daftar_prodi()
    kode_prodi = request.args.get("prodi", "")
    prodi = muat_prodi(kode_prodi) if kode_prodi else None
    cpl_ref, bk_ref = cpl_bk_prodi(kode_prodi) if prodi else ({}, {})
    f = request.args.to_dict()
    f["cpl"] = request.args.getlist("cpl")
    f["bahan_kajian"] = request.args.getlist("bahan_kajian")
    if not f.get("dosen_pengampu"):
        f["dosen_pengampu"] = current_user()["nama"]
    return render_template("baru.html", daftar_prodi=daftar, prodi=prodi,
                            cpl_ref=cpl_ref, bk_ref=bk_ref, f=f,
                            ai_aktif=ai_terkonfigurasi())


@app.route("/baru", methods=["POST"])
@login_required
def baru_buat():
    daftar = daftar_prodi()
    f = dict(request.form)
    f["cpl"] = request.form.getlist("cpl")
    f["bahan_kajian"] = request.form.getlist("bahan_kajian")

    kode_prodi = f.get("prodi", "").strip()
    prodi = muat_prodi(kode_prodi)
    cpl_ref, bk_ref = cpl_bk_prodi(kode_prodi) if prodi else ({}, {})

    def ulang(pesan):
        flash(pesan, "error")
        return render_template("baru.html", daftar_prodi=daftar, prodi=prodi,
                                cpl_ref=cpl_ref, bk_ref=bk_ref, f=f,
                                ai_aktif=ai_terkonfigurasi()), 400

    if not prodi:
        return ulang("Pilih program studi yang valid.")

    kode = f.get("kode_mk", "").strip().upper()
    nama = f.get("nama_mk", "").strip()
    semester = f.get("semester", "").strip()
    sks_t = f.get("sks_teori", "").strip() or "0"
    sks_p = f.get("sks_praktikum", "").strip() or "0"
    dosen = f.get("dosen_pengampu", "").strip()

    if not KODE_MK_POLA.match(kode):
        return ulang("Kode MK wajib diisi: huruf besar/angka, 3-15 karakter.")
    if not nama:
        return ulang("Nama mata kuliah wajib diisi.")
    if not semester.isdigit() or not (1 <= int(semester) <= 8):
        return ulang("Semester wajib angka 1-8.")
    if not (sks_t.isdigit() and sks_p.isdigit() and int(sks_t) + int(sks_p) > 0):
        return ulang("SKS teori/praktikum wajib angka dan totalnya lebih dari 0.")
    if not f["cpl"] or not set(f["cpl"]) <= cpl_ref.keys():
        return ulang("Pilih minimal satu CPL yang dibebankan (dari daftar prodi terpilih).")
    if not f["bahan_kajian"] or not set(f["bahan_kajian"]) <= bk_ref.keys():
        return ulang("Pilih minimal satu bahan kajian (dari daftar prodi terpilih).")

    tujuan = RPS_DIR / f"{kode}.yaml"
    if tujuan.exists():
        return ulang(f"{kode}.yaml sudah ada.")

    teks = bootstrap_yaml.kerangka({
        "kode_mk": kode, "nama_mk": nama, "semester": semester,
        "sks_teori": sks_t, "sks_praktikum": sks_p, "prodi": kode_prodi,
        "cpl": ";".join(f["cpl"]), "bk": ";".join(f["bahan_kajian"]),
    }, program_studi=prodi["nama"], pengesahan=prodi["pengesahan"],
       dibuat_oleh=current_user()["username"])
    if dosen:
        teks = teks.replace("dosen_pengampu: TODO", f"dosen_pengampu: {dosen}")

    RPS_DIR.mkdir(parents=True, exist_ok=True)
    tujuan.write_text(teks, encoding="utf8")
    flash(f"{kode}.yaml dibuat. Lengkapi bagian bertanda TODO lalu simpan.", "ok")
    return redirect(url_for("edit", kode=kode))


@app.route("/hapus/<kode>", methods=["POST"])
@login_required
def hapus(kode):
    f = RPS_DIR / f"{kode}.yaml"
    if not f.exists():
        abort(404)
    if not bisa_akses_mk(kode):
        abort(403)
    nama = ""
    try:
        s = yaml.safe_load(f.read_text(encoding="utf8")) or {}
        nama = s.get("nama_mk", "")
    except yaml.YAMLError:
        pass
    f.unlink()
    if nama:
        docx = gen.OUT / f"RPS_{kode}_{nama.replace(' ', '_')}.docx"
        if docx.exists():
            docx.unlink()
    flash(f"{kode}.yaml dihapus.", "ok")
    return redirect(url_for("index"))


@app.route("/pratinjau/<nama_berkas>")
@login_required
def pratinjau(nama_berkas):
    path = gen.OUT / nama_berkas
    if not path.exists() or path.suffix != ".docx":
        abort(404)
    kode = kode_dari_nama_berkas(nama_berkas)
    if not kode or not bisa_akses_mk(kode):
        abort(403)
    try:
        _perbarui_docx_rps(kode, path)
    except Exception as x:
        flash(f"Pratinjau gagal diperbarui: {type(x).__name__}: {x}", "error")
        return redirect(url_for("edit", kode=kode))
    respons = send_file(
        path, as_attachment=False, download_name=nama_berkas, max_age=0
    )
    respons.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return respons


@app.route("/edit/<kode>")
@login_required
def edit(kode):
    f = RPS_DIR / f"{kode}.yaml"
    if not f.exists():
        abort(404)
    if not bisa_akses_mk(kode):
        abort(403)
    return _render_editor(kode, f.read_text(encoding="utf8"))


@app.route("/edit/<kode>", methods=["POST"])
@login_required
def simpan(kode):
    f = RPS_DIR / f"{kode}.yaml"
    if not f.exists():
        abort(404)
    if not bisa_akses_mk(kode):
        abort(403)
    try:
        _, isi = _draf_dari_request(kode, f.read_text(encoding="utf8"))
    except DrafRPSError as x:
        isi_gagal = request.form.get("isi") or f.read_text(encoding="utf8")
        flash(f"Draf tidak valid, tidak disimpan: {x}", "error")
        return _render_editor(kode, isi_gagal, 400)
    f.write_text(isi, encoding="utf8")
    flash(f"{kode}.yaml disimpan.", "ok")
    return redirect(url_for("edit", kode=kode))


@app.route("/ai-isi/<kode>", methods=["POST"])
@login_required
def ai_isi(kode):
    f = RPS_DIR / f"{kode}.yaml"
    if not f.exists():
        abort(404)
    if not bisa_akses_mk(kode):
        abort(403)
    if not ai_terkonfigurasi():
        flash("AI belum dikonfigurasi. Isi RPS_AI_PROVIDER / RPS_AI_API_KEY / "
              "RPS_AI_MODEL di berkas .env lalu jalankan ulang webapp.py.", "error")
        return redirect(url_for("edit", kode=kode))

    try:
        s, isi_sekarang = _draf_dari_request(kode, f.read_text(encoding="utf8"))
        nama_mk = s.get("nama_mk", "")
        kode_prodi = s.get("prodi", "ti")
    except DrafRPSError as x:
        flash(f"Draf tidak dapat dikirim ke AI: {x}", "error")
        return _render_editor(kode, request.form.get("isi") or f.read_text(encoding="utf8"), 400)
    prodi = muat_prodi(kode_prodi) or {"nama": "Teknik Informatika"}

    try:
        draf = ai_fill.buat_draf(kode, nama_mk, isi_sekarang, kode_prodi, prodi["nama"])
    except (ai_provider.KonfigurasiAIError, ai_provider.PanggilanAIError) as x:
        flash(f"Isi otomatis gagal: {x}", "error")
        return _render_editor(kode, isi_sekarang)

    try:
        s_draf = yaml.safe_load(draf)
        gen.periksa(s_draf, f"{kode}.yaml (draf AI)")
        flash("Draf AI valid. Tinjau isinya, lalu klik Simpan kalau sudah sesuai.", "ok")
    except yaml.YAMLError as x:
        flash(f"Draf AI bukan YAML valid, tinjau manual sebelum disimpan: {x}", "error")
    except gen.Galat as x:
        flash(f"Draf AI belum lolos validasi, tinjau manual sebelum disimpan:\n{x}", "error")

    return _render_editor(kode, draf)


@app.route("/saran-kko/<kode>", methods=["POST"])
@login_required
def saran_kko(kode):
    """Berikan saran AI atas temuan KKO tanpa mengubah berkas RPS."""
    f = RPS_DIR / f"{kode}.yaml"
    if not f.exists():
        abort(404)
    if not bisa_akses_mk(kode):
        abort(403)

    isi_awal = f.read_text(encoding="utf8")
    try:
        rps, isi_draf = _draf_dari_request(kode, isi_awal)
    except DrafRPSError as x:
        isi_gagal = request.form.get("isi") or isi_awal
        flash(f"Draf tidak dapat dianalisis AI: {x}", "error")
        return _render_editor(kode, isi_gagal, 400)

    if not ai_terkonfigurasi():
        flash("Saran AI belum tersedia. Atur RPS_AI_PROVIDER, RPS_AI_API_KEY, dan "
              "RPS_AI_MODEL di berkas .env.", "error")
        return _render_editor(kode, isi_draf)

    laporan = gen.buat_laporan_mutu_kko(rps)
    if not laporan.get("temuan"):
        hasil = {
            "ringkasan": "Validator lokal tidak menemukan masalah yang memerlukan saran AI.",
            "saran": [],
        }
        return _render_editor(kode, isi_draf, saran_kko=hasil)

    try:
        hasil = kko_ai.buat_saran(rps, laporan)
    except (ai_provider.KonfigurasiAIError, ai_provider.PanggilanAIError) as x:
        flash(f"Saran AI gagal dibuat: {x}", "error")
        return _render_editor(kode, isi_draf)

    flash("Saran AI berhasil dibuat dan belum diterapkan ke RPS.", "ok")
    return _render_editor(kode, isi_draf, saran_kko=hasil)


@app.route("/periksa/<kode>", methods=["POST"])
@login_required
def periksa_satu(kode):
    f = RPS_DIR / f"{kode}.yaml"
    if not f.exists():
        abort(404)
    if not bisa_akses_mk(kode):
        abort(403)
    dari_editor = "mode" in request.form
    isi_draf = f.read_text(encoding="utf8")
    try:
        if dari_editor:
            s, isi_draf = _draf_dari_request(kode, isi_draf)
        else:
            s = yaml.safe_load(isi_draf)
        gen.periksa(s, f.name)
        flash(f"{kode}: valid.", "ok")
    except DrafRPSError as x:
        if request.form.get("mode") == "yaml":
            isi_draf = request.form.get("isi", isi_draf)
        flash(f"Draf tidak valid: {x}", "error")
    except gen.Galat as x:
        flash(str(x), "error")
    except Exception as x:
        flash(f"{kode}: {type(x).__name__}: {x}", "error")
    if dari_editor:
        return _render_editor(kode, isi_draf)
    return redirect(url_for("index"))


@app.route("/hasilkan/<kode>", methods=["POST"])
@login_required
def hasilkan_satu(kode):
    f = RPS_DIR / f"{kode}.yaml"
    if not f.exists():
        abort(404)
    if not bisa_akses_mk(kode):
        abort(403)
    dari_editor = "mode" in request.form
    isi_draf = f.read_text(encoding="utf8")
    try:
        if dari_editor:
            s, isi_draf = _draf_dari_request(kode, isi_draf)
            gen.periksa(s, f.name)
            f.write_text(isi_draf, encoding="utf8")
        keluaran = gen.buat_rps(f)
        flash(f"Dokumen dihasilkan: {keluaran.name}", "ok")
    except DrafRPSError as x:
        if request.form.get("mode") == "yaml":
            isi_draf = request.form.get("isi", isi_draf)
        flash(f"Draf tidak valid: {x}", "error")
    except gen.Galat as x:
        flash(str(x), "error")
    except Exception as x:
        flash(f"{kode}: {type(x).__name__}: {x}", "error")
    if dari_editor:
        return _render_editor(kode, isi_draf)
    return redirect(url_for("index"))


@app.route("/materi/<kode>")
@login_required
def materi_daftar(kode):
    try:
        rps = _muat_rps_materi(kode)
        daftar = _daftar_materi(kode, rps)
    except materi.MateriError as x:
        flash(str(x), "error")
        return redirect(url_for("index"))
    jumlah_docx = sum(1 for item in daftar if item.get("docx"))
    semua_docx = bool(daftar) and jumlah_docx == len(daftar)
    buku_path = materi.path_buku_ajar(kode, str(rps.get("nama_mk", "materi")))
    buku_ada = _buku_ajar_terkini(kode, rps, daftar)
    return render_template(
        "materi_daftar.html", kode=kode, rps=rps, daftar=daftar,
        ai_aktif=ai_terkonfigurasi(), jumlah_docx=jumlah_docx,
        total_pertemuan=len(daftar), semua_docx=semua_docx,
        buku_ada=buku_ada,
        buku_perlu_diperbarui=buku_path.exists() and not buku_ada)


@app.route("/materi/<kode>/<int:nomor>/buat", methods=["POST"])
@login_required
def materi_buat(kode, nomor):
    try:
        rps = _muat_rps_materi(kode)
        if not ai_terkonfigurasi():
            raise ai_provider.KonfigurasiAIError("AI belum dikonfigurasi.")
        draf = materi.buat_draf_ai(rps, nomor)
        materi.simpan_draf(draf, kode, nomor)
        flash(f"Draf materi pertemuan {nomor} berhasil dibuat. Tinjau sebelum menghasilkan DOCX.",
              "ok")
        return redirect(url_for("materi_edit", kode=kode, nomor=nomor))
    except (materi.MateriError, ai_provider.KonfigurasiAIError,
            ai_provider.PanggilanAIError) as x:
        flash(f"Materi pertemuan {nomor} gagal dibuat: {x}", "error")
        return redirect(url_for("materi_daftar", kode=kode))


@app.route("/materi/<kode>/buat-semua", methods=["POST"])
@login_required
def materi_buat_semua(kode):
    try:
        rps = _muat_rps_materi(kode)
        if not ai_terkonfigurasi():
            raise ai_provider.KonfigurasiAIError("AI belum dikonfigurasi.")
    except (materi.MateriError, ai_provider.KonfigurasiAIError) as x:
        flash(str(x), "error")
        return redirect(url_for("materi_daftar", kode=kode))

    dibuat, dilewati, gagal = 0, 0, []
    for item in rps.get("mingguan", []):
        nomor = int(item.get("minggu", 0))
        if materi.path_draf(kode, nomor).exists():
            dilewati += 1
            continue
        try:
            draf = materi.buat_draf_ai(rps, nomor)
            materi.simpan_draf(draf, kode, nomor)
            dibuat += 1
        except (materi.MateriError, ai_provider.PanggilanAIError,
                ai_provider.KonfigurasiAIError) as x:
            gagal.append(f"minggu {nomor}: {x}")
    pesan = f"Pembuatan materi selesai: {dibuat} dibuat, {dilewati} sudah ada"
    if gagal:
        pesan += f", {len(gagal)} gagal. " + "; ".join(gagal[:3])
    flash(pesan, "error" if gagal else "ok")
    return redirect(url_for("materi_daftar", kode=kode))


@app.route("/materi/<kode>/buku-ajar", methods=["POST"])
@login_required
def materi_buat_buku_ajar(kode):
    try:
        rps = _muat_rps_materi(kode)
        daftar = _daftar_materi(kode, rps)
        belum = [str(item["minggu"]) for item in daftar if not item.get("docx")]
        if not daftar or belum:
            rincian = ", ".join(belum) if belum else "semua"
            raise materi.MateriError(
                "Buku ajar belum dapat dibuat. Hasilkan DOCX materi untuk pertemuan "
                f"{rincian} terlebih dahulu.")
        keluaran = materi.buat_buku_ajar(rps, [item["draf"] for item in daftar])
        flash(f"Buku ajar berhasil dibuat: {keluaran.name}", "ok")
    except (materi.MateriError, TypeError, ValueError) as x:
        flash(str(x), "error")
    return redirect(url_for("materi_daftar", kode=kode))


def _kirim_buku_ajar(kode: str, *, unduh: bool):
    rps = _muat_rps_materi(kode)
    daftar = _daftar_materi(kode, rps)
    path = materi.path_buku_ajar(kode, str(rps.get("nama_mk", "materi")))
    if not _buku_ajar_terkini(kode, rps, daftar):
        flash("Buku ajar belum tersedia atau perlu dibuat ulang.", "error")
        return redirect(url_for("materi_daftar", kode=kode))
    return send_file(path, as_attachment=unduh, download_name=path.name)


@app.route("/materi/<kode>/buku-ajar/pratinjau")
@login_required
def materi_pratinjau_buku_ajar(kode):
    return _kirim_buku_ajar(kode, unduh=False)


@app.route("/materi/<kode>/buku-ajar/unduh")
@login_required
def materi_unduh_buku_ajar(kode):
    return _kirim_buku_ajar(kode, unduh=True)


@app.route("/materi/<kode>/<int:nomor>")
@login_required
def materi_edit(kode, nomor):
    _muat_rps_materi(kode)
    try:
        draf = materi.muat_draf(kode, nomor)
    except materi.MateriError as x:
        flash(str(x), "error")
        return redirect(url_for("materi_daftar", kode=kode))
    if not draf:
        flash(f"Materi pertemuan {nomor} belum dibuat.", "error")
        return redirect(url_for("materi_daftar", kode=kode))
    return _render_materi_editor(kode, nomor, draf)


@app.route("/materi/<kode>/<int:nomor>", methods=["POST"])
@login_required
def materi_simpan(kode, nomor):
    rps = _muat_rps_materi(kode)
    isi = request.form.get("isi", "")
    try:
        data = yaml.safe_load(isi) or {}
        data = materi.sinkronkan_konteks(data, rps, nomor)
        materi.validasi_draf(data, kode, nomor)
        materi.simpan_draf(data, kode, nomor)
    except (yaml.YAMLError, materi.MateriError, TypeError, ValueError) as x:
        flash(f"Draf materi tidak disimpan: {x}", "error")
        data = data if "data" in locals() and isinstance(data, dict) else {
            "kode_mk": kode, "minggu": nomor, "jenis": "teori", "judul": "Draf bermasalah"}
        return _render_materi_editor(kode, nomor, data, isi, 400)
    flash(f"Draf materi pertemuan {nomor} disimpan.", "ok")
    return redirect(url_for("materi_edit", kode=kode, nomor=nomor))


@app.route("/materi/<kode>/<int:nomor>/docx", methods=["POST"])
@login_required
def materi_hasilkan_docx(kode, nomor):
    rps = _muat_rps_materi(kode)
    try:
        isi = request.form.get("isi", "")
        if isi:
            draf = yaml.safe_load(isi) or {}
            draf = materi.sinkronkan_konteks(draf, rps, nomor)
            materi.validasi_draf(draf, kode, nomor)
            materi.simpan_draf(draf, kode, nomor)
        else:
            draf = materi.muat_draf(kode, nomor)
        if not draf:
            raise materi.MateriError("Draf materi belum tersedia.")
        keluaran = materi.buat_docx(draf)
        flash(f"Dokumen materi dihasilkan: {keluaran.name}", "ok")
    except (yaml.YAMLError, materi.MateriError, TypeError, ValueError) as x:
        flash(str(x), "error")
    return redirect(url_for("materi_edit", kode=kode, nomor=nomor))


@app.route("/materi/<kode>/<int:nomor>/pratinjau")
@login_required
def materi_pratinjau(kode, nomor):
    _muat_rps_materi(kode)
    draf = materi.muat_draf(kode, nomor)
    if not draf:
        abort(404)
    path = materi.path_docx(kode, nomor, draf.get("judul", "materi"))
    if not _docx_materi_terkini(kode, nomor, draf):
        abort(404)
    return send_file(path, as_attachment=False, download_name=path.name)


@app.route("/materi/<kode>/<int:nomor>/unduh")
@login_required
def materi_unduh(kode, nomor):
    _muat_rps_materi(kode)
    draf = materi.muat_draf(kode, nomor)
    if not draf:
        abort(404)
    path = materi.path_docx(kode, nomor, draf.get("judul", "materi"))
    if not _docx_materi_terkini(kode, nomor, draf):
        abort(404)
    return send_file(path, as_attachment=True, download_name=path.name)


@app.route("/hasilkan-semua", methods=["POST"])
@login_required
def hasilkan_semua():
    u = current_user()
    ok, gagal = 0, 0
    for f in sorted(RPS_DIR.glob("*.yaml")):
        if u["role"] != "admin":
            try:
                s = yaml.safe_load(f.read_text(encoding="utf8")) or {}
            except yaml.YAMLError:
                continue
            if s.get("dibuat_oleh") != u["username"]:
                continue
        try:
            gen.buat_rps(f)
            ok += 1
        except Exception:
            gagal += 1
    flash(f"Selesai: {ok} berhasil, {gagal} gagal.", "ok" if not gagal else "error")
    return redirect(url_for("index"))


@app.route("/unduh/<nama_berkas>")
@login_required
def unduh(nama_berkas):
    path = gen.OUT / nama_berkas
    if not path.exists() or path.suffix != ".docx":
        abort(404)
    kode = kode_dari_nama_berkas(nama_berkas)
    if not kode or not bisa_akses_mk(kode):
        abort(403)
    try:
        _perbarui_docx_rps(kode, path)
    except Exception as x:
        flash(f"Dokumen gagal diperbarui: {type(x).__name__}: {x}", "error")
        return redirect(url_for("edit", kode=kode))
    return send_file(path, as_attachment=True, download_name=nama_berkas)


@app.route("/login", methods=["GET"])
def login():
    if current_user():
        return redirect(url_for("index"))
    return render_template("login.html", ai_aktif=False)


@app.route("/login", methods=["POST"])
def login_kirim():
    username = request.form.get("username", "")
    password = request.form.get("password", "")
    u = auth.verifikasi_login(username, password)
    if not u:
        flash("Username atau password salah.", "error")
        return render_template("login.html", ai_aktif=False), 401
    session.clear()
    session["username"] = u["username"]
    session.permanent = True
    return redirect(tujuan_aman(request.args.get("next")))


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("Berhasil keluar.", "ok")
    return redirect(url_for("login"))


@app.route("/akun/ganti-password", methods=["GET"])
@login_required
def ganti_password_form():
    return render_template("ganti_password.html", ai_aktif=ai_terkonfigurasi())


@app.route("/akun/ganti-password", methods=["POST"])
@login_required
def ganti_password():
    u = current_user()
    lama = request.form.get("lama", "")
    baru = request.form.get("baru", "")
    ulang = request.form.get("ulang", "")
    if not auth.verifikasi_login(u["username"], lama):
        flash("Password lama salah.", "error")
        return render_template("ganti_password.html", ai_aktif=ai_terkonfigurasi())
    if len(baru) < 6:
        flash("Password baru minimal 6 karakter.", "error")
        return render_template("ganti_password.html", ai_aktif=ai_terkonfigurasi())
    if baru != ulang:
        flash("Konfirmasi password baru tidak cocok.", "error")
        return render_template("ganti_password.html", ai_aktif=ai_terkonfigurasi())
    auth.set_password(u["username"], baru)
    flash("Password berhasil diganti.", "ok")
    return redirect(url_for("index"))


@app.route("/admin/pengguna")
@admin_required
def pengguna_daftar():
    return render_template("pengguna.html", daftar=auth.muat_pengguna(),
                            ai_aktif=ai_terkonfigurasi())


@app.route("/admin/pengguna/tambah", methods=["POST"])
@admin_required
def pengguna_tambah():
    username = request.form.get("username", "")
    nama = request.form.get("nama", "")
    role = request.form.get("role", "dosen")
    try:
        u, password = auth.buat_pengguna(username, nama, role)
        database.sync_dosen_from_yaml(auth.muat_pengguna())
        flash(f"Pengguna '{u['username']}' dibuat. Password sementara: {password} "
              f"— sampaikan ke dosen ybs, minta segera diganti lewat menu Akun.", "ok")
    except auth.AuthError as x:
        flash(str(x), "error")
    return redirect(url_for("pengguna_daftar"))


@app.route("/admin/pengguna/<username>/reset", methods=["POST"])
@admin_required
def pengguna_reset(username):
    try:
        password = auth.reset_password(username)
        flash(f"Password '{username}' direset. Password baru: {password}", "ok")
    except auth.AuthError as x:
        flash(str(x), "error")
    return redirect(url_for("pengguna_daftar"))


@app.route("/admin/pengguna/<username>/hapus", methods=["POST"])
@admin_required
def pengguna_hapus(username):
    if current_user()["username"] == username.strip().lower():
        flash("Tidak bisa menghapus akun sendiri yang sedang login.", "error")
        return redirect(url_for("pengguna_daftar"))
    auth.hapus_pengguna(username)
    database.sync_dosen_from_yaml(auth.muat_pengguna())
    flash(f"Pengguna '{username}' dihapus.", "ok")
    return redirect(url_for("pengguna_daftar"))


@app.route("/admin/dosen")
@admin_required
def dosen_kelola():
    return render_template("dosen_kelola.html", daftar=database.list_dosen(),
                           ai_aktif=ai_terkonfigurasi())


@app.route("/admin/dosen/tambah", methods=["POST"])
@admin_required
def dosen_tambah():
    username = request.form.get("username", "").strip().lower()
    nama = request.form.get("nama", "").strip()
    role = request.form.get("role", "dosen").strip()
    nip_nidn = request.form.get("nip_nidn", "").strip()
    email = request.form.get("email", "").strip()
    
    try:
        # Tambah ke users.yaml (sekaligus generate password login)
        u, password = auth.buat_pengguna(username, nama, role)
        # Tambah data detail ke SQLite
        database.tambah_dosen(username, nama, role, nip_nidn, email)
        flash(f"Dosen '{nama}' berhasil ditambahkan. Password login sementara: {password}", "ok")
    except Exception as x:
        flash(str(x), "error")
        
    return redirect(url_for("dosen_kelola"))


@app.route("/admin/dosen/<username>/edit", methods=["POST"])
@admin_required
def dosen_edit(username):
    nama = request.form.get("nama", "").strip()
    role = request.form.get("role", "dosen").strip()
    nip_nidn = request.form.get("nip_nidn", "").strip()
    email = request.form.get("email", "").strip()
    
    try:
        # Update di users.yaml
        daftar_users = auth.muat_pengguna()
        for u in daftar_users:
            if u["username"] == username.strip().lower():
                u["nama"] = nama
                u["role"] = role
                break
        auth.simpan_pengguna(daftar_users)
        
        # Update di SQLite
        database.update_dosen(username, nama, role, nip_nidn, email)
        flash(f"Data dosen '{nama}' berhasil diperbarui.", "ok")
    except Exception as x:
        flash(str(x), "error")
        
    return redirect(url_for("dosen_kelola"))


@app.route("/admin/dosen/<username>/hapus", methods=["POST"])
@admin_required
def dosen_hapus(username):
    try:
        # Hapus dari users.yaml
        auth.hapus_pengguna(username)
        # Hapus dari SQLite
        database.hapus_dosen(username)
        flash(f"Dosen '{username}' berhasil dihapus.", "ok")
    except Exception as x:
        flash(str(x), "error")
        
    return redirect(url_for("dosen_kelola"))


@app.route("/prodi/<kode>/matriks/penugasan/<kode_mk>", methods=["GET"])
@admin_required
def penugasan_edit_form(kode, kode_mk):
    f = PRODI_DIR / f"{kode}.yaml"
    if not f.exists():
        abort(404)
        
    # Ambil nama mata kuliah dari matriks
    matriks = muat_matriks_prodi(kode)
    nama_mk = ""
    for m in matriks:
        if m["kode_mk"] == kode_mk.strip().upper():
            nama_mk = m["nama_mk"]
            break
            
    if not nama_mk:
        abort(404)
        
    dosen_list = database.list_dosen()
    assigned = [p["dosen_username"] for p in database.list_penugasan_by_mk(kode, kode_mk)]
    
    return render_template("penugasan_kelola.html", kode=kode, kode_mk=kode_mk, nama_mk=nama_mk,
                           dosen_list=dosen_list, dosen_assigned=assigned,
                           ai_aktif=ai_terkonfigurasi())


@app.route("/prodi/<kode>/matriks/penugasan/<kode_mk>", methods=["POST"])
@admin_required
def penugasan_simpan(kode, kode_mk):
    dosen_usernames = request.form.getlist("dosen_usernames")
    try:
        database.set_penugasan_mk(kode, kode_mk, dosen_usernames)
        flash("Dosen pengampu berhasil diperbarui.", "ok")
    except Exception as x:
        flash(str(x), "error")
        
    return redirect(url_for("prodi_detail", kode=kode))


@app.route("/audit-ai/<kode>", methods=["POST"])
@login_required
def audit_ai(kode):
    f = RPS_DIR / f"{kode}.yaml"
    if not f.exists():
        return {"error": "Berkas RPS tidak ditemukan."}, 404
    if not bisa_akses_mk(kode):
        return {"error": "Anda tidak memiliki hak akses untuk mata kuliah ini."}, 403
        
    try:
        content = f.read_text(encoding="utf8")
        rps_spec = yaml.safe_load(content) or {}
        if not rps_spec:
            return {"error": "Berkas RPS kosong atau format tidak valid."}, 400
            
        # Jalankan audit
        result = ai_assistant.audit_rps_mutu(rps_spec)
        
        # Simpan ke SQLite
        kode_prodi = str(rps_spec.get("prodi", "ti"))
        database.tambah_ai_review(
            kode_prodi, 
            kode, 
            result.get("score_bloom"), 
            result.get("score_alignment"), 
            result
        )
        
        return result
    except Exception as x:
        return {"error": f"Terjadi kesalahan saat memproses audit: {str(x)}"}, 500


@app.route("/dashboard-mutu")
@login_required
def dashboard_mutu_prodi():
    all_prodi = daftar_prodi()
    prodi_stats = []
    
    global_stats = {
        "lengkap": 0,
        "draft": 0,
        "belum": 0,
        "tot_mk": 0
    }
    
    # Kumpulkan daftar nama mata kuliah dari seluruh matriks untuk AI logs mapping
    nama_mk_map = {}
    
    for p in all_prodi:
        kode = p["kode"]
        matriks = muat_matriks_prodi(kode)
        
        tot_mk = len(matriks)
        lengkap = 0
        draft = 0
        belum = 0
        
        for m in matriks:
            kode_mk = m["kode_mk"]
            nama_mk_map[kode_mk] = m["nama_mk"]
            
            f_rps = RPS_DIR / f"{kode_mk}.yaml"
            if not f_rps.exists():
                belum += 1
            else:
                try:
                    content = f_rps.read_text(encoding="utf8")
                    if "TODO" in content:
                        draft += 1
                    else:
                        lengkap += 1
                except Exception:
                    draft += 1 # Default if error reading
                    
        persen_lengkap = (lengkap / tot_mk * 100) if tot_mk > 0 else 0
        persen_draft = (draft / tot_mk * 100) if tot_mk > 0 else 0
        persen_belum = (belum / tot_mk * 100) if tot_mk > 0 else 0
        
        prodi_stats.append({
            "kode": kode,
            "nama": p["nama"],
            "jumlah_cpl": p["jumlah_cpl"],
            "jumlah_bk": p["jumlah_bk"],
            "tot_mk": tot_mk,
            "lengkap": lengkap,
            "draft": draft,
            "belum": belum,
            "persen_lengkap": persen_lengkap,
            "persen_draft": persen_draft,
            "persen_belum": persen_belum
        })
        
        global_stats["lengkap"] += lengkap
        global_stats["draft"] += draft
        global_stats["belum"] += belum
        global_stats["tot_mk"] += tot_mk
        
    # Ambil log review AI
    ai_logs = database.list_all_latest_ai_reviews(limit=15)
    for log in ai_logs:
        log["nama_mk"] = nama_mk_map.get(log["kode_mk"], "Mata Kuliah")
        
    return render_template("dashboard_prodi.html", prodi_stats=prodi_stats,
                           global_stats=global_stats, ai_logs=ai_logs,
                           ai_aktif=ai_terkonfigurasi())


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("FLASK_PORT", "5000")),
            debug=MODE_PENGEMBANGAN)
