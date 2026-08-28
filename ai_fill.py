"""
Penyusun prompt untuk mengisi bagian TODO pada berkas YAML RPS lewat LLM.
Hasil dari model divalidasi lagi lewat rps_generator.periksa() sebelum
disimpan; kalau tidak lolos, draf tetap ditampilkan ke pengguna untuk
ditinjau/diperbaiki manual — TIDAK pernah menimpa berkas otomatis.
"""
from __future__ import annotations

import re
from pathlib import Path

import ai_provider

BASE = Path(__file__).resolve().parent
SKILL = BASE / "skill" / "SKILL.md"
CPL_DIR = BASE / "data" / "cpl"
BK_DIR = BASE / "data" / "bk"

SYSTEM = """\
Kamu adalah asisten penyusun Rencana Pembelajaran Semester (RPS) untuk
program studi {prodi}, Universitas Boyolali. Tugasmu: mengisi setiap
nilai bertanda "TODO" pada berkas YAML RPS yang diberikan, mengikuti aturan
penyusunan yang disertakan di bawah.

ATURAN WAJIB:
- Jangan ubah kunci (key), struktur, urutan, atau nilai yang SUDAH terisi
  (bukan TODO) — termasuk kode_mk, cpl, bahan_kajian, bobot, jumlah baris.
- Isi HANYA nilai yang bertulis literal "TODO" atau berisi "TODO" sebagai
  bagian dari teksnya (mis. "TODO materi 1").
- Keluaran HARUS berupa YAML valid, lengkap (seluruh isi berkas asli plus
  bagian yang sudah kamu isi), TANPA blok markdown ```yaml, TANPA komentar
  tambahan, TANPA penjelasan sebelum atau sesudah YAML.
- Ikuti persis aturan penyusunan CPMK, Sub-CPMK, indikator, kriteria, bobot,
  dan penomoran CPL yang disertakan di bawah ini.

=== ATURAN PENYUSUNAN (skill/SKILL.md) ===
{skill}

=== REFERENSI CPL PRODI ===
{cpl}

=== REFERENSI BAHAN KAJIAN ===
{bk}
"""

USER_TMPL = """\
Isi seluruh bagian TODO pada berkas YAML RPS berikut untuk mata kuliah
{kode} ({nama}). Kembalikan YAML lengkapnya saja.

```yaml
{isi}
```
"""


def _potong_bagian_skill() -> str:
    if not SKILL.exists():
        return ""
    teks = SKILL.read_text(encoding="utf8")
    # buang frontmatter YAML di awal skill file
    teks = re.sub(r"^---.*?---\n", "", teks, flags=re.S)
    return teks.strip()


def buat_draf(kode_mk: str, nama_mk: str, isi_yaml: str,
              kode_prodi: str = "ti", nama_prodi: str = "Teknik Informatika") -> str:
    cpl_path, bk_path = CPL_DIR / f"{kode_prodi}.md", BK_DIR / f"{kode_prodi}.md"
    system = SYSTEM.format(
        prodi=nama_prodi,
        skill=_potong_bagian_skill(),
        cpl=cpl_path.read_text(encoding="utf8") if cpl_path.exists() else "(belum ada data CPL)",
        bk=bk_path.read_text(encoding="utf8") if bk_path.exists() else "(belum ada data bahan kajian)",
    )
    user = USER_TMPL.format(kode=kode_mk, nama=nama_mk or "?", isi=isi_yaml)
    jawaban = ai_provider.panggil(system, user, max_tokens=8000, temperature=0.4)
    return _bersihkan_yaml(jawaban)


def _bersihkan_yaml(teks: str) -> str:
    teks = teks.strip()
    m = re.search(r"```(?:yaml)?\s*\n(.*?)```", teks, flags=re.S)
    if m:
        return m.group(1).strip() + "\n"
    return teks + "\n"
