"""Parser kata kerja operasional (KKO) Bahasa Indonesia.

Modul ini hanya mendeteksi KKO dan kandidat levelnya. Keputusan mutu,
kesesuaian level target, serta hubungan CPMK/Sub-CPMK ditangani oleh
validator pada tahap terpisah.
"""
from __future__ import annotations

import argparse
import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml


BASE = Path(__file__).resolve().parent
KAMUS_DEFAULT = BASE / "data" / "kko.yaml"


DOMAIN_PREFIKS = {"C": "kognitif", "A": "afektif", "P": "psikomotorik"}


def domain_dari_level(level: object, kamus: dict[str, Any] | None = None) -> str:
    """Ranah ditentukan oleh prefiks level: C kognitif, A afektif, P psikomotorik.

    Mengikuti Panduan Kurikulum OBE APTIKOM hal. 31, yang memberi simbol C pada
    cognitive dan pola penomoran yang sama untuk affective dan psychomotor.
    """
    cocok = re.match(r"\s*([A-Za-z])", str(level or ""))
    if not cocok:
        return ""
    huruf = cocok.group(1).upper()
    peta = (kamus or {}).get("domain_per_prefiks") or DOMAIN_PREFIKS
    return str(peta.get(huruf, "") or "")


class KamusKKOError(ValueError):
    """Kamus KKO tidak tersedia atau strukturnya tidak valid."""


def _normalisasi_frasa(teks: object) -> str:
    hasil = unicodedata.normalize("NFKC", str(teks or "")).casefold()
    hasil = re.sub(r"[^\w]+", " ", hasil, flags=re.UNICODE)
    return re.sub(r"\s+", " ", hasil).strip()


def normalisasi_teks(teks: object) -> str:
    """Normalkan kapitalisasi, Unicode, tanda baca, dan spasi kalimat."""
    return _normalisasi_frasa(teks)


@lru_cache(maxsize=4)
def _muat_kamus_cached(path: str) -> dict[str, Any]:
    berkas = Path(path)
    if not berkas.exists():
        raise KamusKKOError(f"Kamus KKO tidak ditemukan: {berkas}")
    try:
        data = yaml.safe_load(berkas.read_text(encoding="utf8")) or {}
    except yaml.YAMLError as x:
        raise KamusKKOError(f"Kamus KKO bukan YAML valid: {x}") from x
    if not isinstance(data, dict) or not isinstance(data.get("level"), dict):
        raise KamusKKOError("Kamus KKO wajib memiliki objek 'level'.")
    return data


def muat_kamus(path: str | Path | None = None) -> dict[str, Any]:
    """Muat kamus KKO. Hasil pembacaan berkas disimpan dalam cache."""
    berkas = Path(path or KAMUS_DEFAULT).resolve()
    return _muat_kamus_cached(str(berkas))


def _urut_level(level: str) -> tuple[str, int]:
    cocok = re.fullmatch(r"([A-Z]+)(\d+)", str(level).upper())
    return (cocok.group(1), int(cocok.group(2))) if cocok else (str(level), 0)


def _buat_indeks(kamus: dict[str, Any]) -> dict[str, dict[str, Any]]:
    indeks: dict[str, dict[str, Any]] = {}

    def entri(frasa: object) -> dict[str, Any] | None:
        kata = _normalisasi_frasa(frasa)
        if not kata:
            return None
        return indeks.setdefault(kata, {
            "kata_kerja": kata,
            "level_langsung": set(),
            "level_ambigu": set(),
            "ambigu": False,
            "petunjuk": "",
            "tidak_terukur": False,
            "alasan": "",
        })

    for level, rincian in kamus.get("level", {}).items():
        if not isinstance(rincian, dict):
            continue
        for frasa in rincian.get("kata_kerja", []):
            item = entri(frasa)
            if item is not None:
                item["level_langsung"].add(str(level).upper())

    for rincian in kamus.get("kata_kerja_ambigu", []):
        if not isinstance(rincian, dict):
            continue
        item = entri(rincian.get("kata"))
        if item is None:
            continue
        item["ambigu"] = True
        item["level_ambigu"].update(
            str(level).upper() for level in rincian.get("kemungkinan_level", [])
        )
        item["petunjuk"] = str(rincian.get("petunjuk", "")).strip()

    for rincian in kamus.get("kata_kerja_tidak_terukur", []):
        if not isinstance(rincian, dict):
            continue
        item = entri(rincian.get("kata"))
        if item is None:
            continue
        item["tidak_terukur"] = True
        item["alasan"] = str(rincian.get("alasan", "")).strip()

    return indeks


def _hapus_frasa_pembuka(teks: str, kamus: dict[str, Any]) -> tuple[str, str]:
    pembuka = sorted(
        {_normalisasi_frasa(x) for x in kamus.get("frasa_pembuka_diabaikan", []) if x},
        key=len,
        reverse=True,
    )
    for frasa in pembuka:
        if teks == frasa:
            return "", frasa
        if teks.startswith(frasa + " "):
            return teks[len(frasa):].strip(), frasa
    return teks, ""


def _beririsan(a: dict[str, Any], b: dict[str, Any]) -> bool:
    return a["mulai"] < b["selesai"] and b["mulai"] < a["selesai"]


def _temukan(teks: str, indeks: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    kandidat: list[dict[str, Any]] = []
    for frasa, metadata in indeks.items():
        pola = rf"(?<!\w){re.escape(frasa)}(?!\w)"
        for cocok in re.finditer(pola, teks, flags=re.UNICODE):
            kandidat.append({
                "mulai": cocok.start(),
                "selesai": cocok.end(),
                "panjang": cocok.end() - cocok.start(),
                "metadata": metadata,
            })

    # Pilih frasa terpanjang pada rentang yang saling tumpang tindih. Contoh:
    # "mengidentifikasi pola" menang atas "mengidentifikasi".
    kandidat.sort(key=lambda x: (x["mulai"], -x["panjang"]))
    terpilih: list[dict[str, Any]] = []
    for item in kandidat:
        if any(_beririsan(item, lama) for lama in terpilih):
            continue
        terpilih.append(item)
    return sorted(terpilih, key=lambda x: x["mulai"])


def _format_temuan(item: dict[str, Any]) -> dict[str, Any]:
    metadata = item["metadata"]
    kemungkinan = sorted(
        metadata["level_langsung"] | metadata["level_ambigu"],
        key=_urut_level,
    )
    if metadata["tidak_terukur"]:
        kategori = "tidak_terukur"
        level = None
    elif metadata["ambigu"] or len(kemungkinan) != 1:
        kategori = "ambigu"
        level = None
    else:
        kategori = "terukur"
        level = kemungkinan[0]

    return {
        "kata_kerja": metadata["kata_kerja"],
        "kategori": kategori,
        "level": level,
        "kemungkinan_level": kemungkinan,
        "alasan": metadata["alasan"],
        "petunjuk": metadata["petunjuk"],
        "posisi": {"mulai": item["mulai"], "selesai": item["selesai"]},
    }


def parse_kko(teks: object, kamus: dict[str, Any] | None = None) -> dict[str, Any]:
    """Parse satu rumusan dan kembalikan semua KKO serta KKO utamanya.

    Posisi temuan mengacu pada ``teks_dianalisis`` yang sudah dinormalkan dan
    sudah tidak memuat frasa pembuka yang diabaikan.
    """
    teks_asli = str(teks or "")
    kamus = kamus or muat_kamus()
    teks_normal = normalisasi_teks(teks_asli)
    teks_dianalisis, frasa_pembuka = _hapus_frasa_pembuka(teks_normal, kamus)
    temuan = [_format_temuan(x) for x in _temukan(teks_dianalisis, _buat_indeks(kamus))]
    utama = temuan[0] if temuan else None

    return {
        "teks_asli": teks_asli,
        "teks_normal": teks_normal,
        "teks_dianalisis": teks_dianalisis,
        "frasa_pembuka": frasa_pembuka,
        "domain": domain_dari_level(utama["level"], kamus) if utama else "",
        "kko_utama": utama,
        "temuan": temuan,
        "tidak_terukur": [x for x in temuan if x["kategori"] == "tidak_terukur"],
        "ambigu": [x for x in temuan if x["kategori"] == "ambigu"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Deteksi KKO pada rumusan Bahasa Indonesia")
    parser.add_argument("teks", nargs="+", help="rumusan CPMK, Sub-CPMK, atau indikator")
    args = parser.parse_args()
    print(json.dumps(parse_kko(" ".join(args.teks)), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
