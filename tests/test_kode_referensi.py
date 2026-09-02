"""Editor dan validator harus mengenal kode CPL/BK yang sama persis.

Dulu `rps_generator` membuang tanda hubung saat membaca berkas referensi
sedangkan `webapp` tidak, sehingga `CPL-08` dikenal validator sebagai CPL08
tetapi dikenal editor sebagai CPL-08. Akibatnya 17 RPS yang menulis CPL08
lolos validasi tetapi centangnya tidak pernah menyala di editor, dan satu
RPS yang menulis CPL-08 ditolak validator.
"""
import unittest
from pathlib import Path

import yaml

import rps_generator as generator
import webapp


BASE = Path(__file__).resolve().parents[1]


class NormalisasiKodeTest(unittest.TestCase):
    def test_membuang_tanda_hubung_dan_spasi(self):
        for masukan, harapan in [
            ("CPL-08", "CPL08"), ("CPL08", "CPL08"), (" cpl-08 ", "CPL08"),
            ("BK 01", "BK01"), ("", ""), (None, ""),
        ]:
            self.assertEqual(generator.normalisasi_kode(masukan), harapan, masukan)


class KonsistensiReferensiTest(unittest.TestCase):
    def test_editor_dan_validator_mengenal_kode_yang_sama(self):
        for prodi in ("ti", "si"):
            cpl_editor, bk_editor = webapp.cpl_bk_prodi(prodi)
            cpl_valid, bk_valid = generator.muat_referensi(prodi)
            self.assertEqual(set(cpl_editor), set(cpl_valid), f"CPL prodi {prodi}")
            self.assertEqual(set(bk_editor), set(bk_valid), f"BK prodi {prodi}")

    def test_kode_referensi_tidak_bertanda_hubung(self):
        for berkas in sorted((BASE / "data" / "cpl").glob("*.md")):
            for baris in berkas.read_text(encoding="utf8").splitlines():
                kode = baris.partition(" - ")[0].strip()
                if kode:
                    self.assertEqual(kode, generator.normalisasi_kode(kode),
                                     f"{berkas.name}: '{kode}' perlu dinormalkan")

    def test_semua_rps_merujuk_cpl_yang_dikenal(self):
        dikenal = set(webapp.cpl_bk_prodi("ti")[0])
        for berkas in sorted((BASE / "data" / "rps").glob("*.yaml")):
            try:
                s = yaml.safe_load(berkas.read_text(encoding="utf8")) or {}
            except yaml.YAMLError:
                continue
            if (s.get("prodi") or "ti") != "ti":
                continue
            for kode in (s.get("cpl") or []):
                self.assertIn(generator.normalisasi_kode(kode), dikenal,
                              f"{berkas.name} merujuk CPL tak dikenal: {kode}")


if __name__ == "__main__":
    unittest.main()
