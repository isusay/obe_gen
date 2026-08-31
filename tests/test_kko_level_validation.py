import copy
import unittest
from pathlib import Path

import yaml

import rps_generator as generator


BASE = Path(__file__).resolve().parents[1]


def rps_sederhana(cpmk=None, sub_cpmk=None):
    return {"cpmk": cpmk or [], "sub_cpmk": sub_cpmk or []}


class PerbandinganLevelKKOTest(unittest.TestCase):
    def test_level_yang_sama_berstatus_sesuai(self):
        rps = rps_sederhana(cpmk=[{
            "id": "CPMK1", "domain": "kognitif", "level_target": "C4",
            "deskripsi": "Mampu menganalisis trafik jaringan."
        }])
        hasil = generator.bandingkan_level_kko(rps)[0]
        self.assertEqual(hasil["status"], "sesuai")
        self.assertEqual(hasil["level_terdeteksi"], "C4")

    def test_level_pasti_yang_berbeda_tidak_sesuai(self):
        rps = rps_sederhana(cpmk=[{
            "id": "CPMK1", "domain": "kognitif", "level_target": "C4",
            "deskripsi": "Mampu menjelaskan konsep jaringan."
        }])
        hasil = generator.bandingkan_level_kko(rps)[0]
        self.assertEqual(hasil["status"], "tidak_sesuai")
        self.assertEqual(hasil["level_terdeteksi"], "C2")

    def test_target_dalam_kandidat_ambigu_perlu_konfirmasi(self):
        rps = rps_sederhana(cpmk=[{
            "id": "CPMK1", "domain": "kognitif", "level_target": "C4",
            "deskripsi": "Mampu melakukan analisis trafik jaringan."
        }])
        hasil = generator.bandingkan_level_kko(rps)[0]
        self.assertEqual(hasil["status"], "perlu_konfirmasi")
        self.assertEqual(hasil["kemungkinan_level"], ["C3", "C4", "C5"])

    def test_target_di_luar_kandidat_ambigu_tidak_sesuai(self):
        rps = rps_sederhana(cpmk=[{
            "id": "CPMK1", "domain": "kognitif", "level_target": "C2",
            "deskripsi": "Mampu melakukan analisis trafik jaringan."
        }])
        hasil = generator.bandingkan_level_kko(rps)[0]
        self.assertEqual(hasil["status"], "tidak_sesuai")

    def test_rps_lama_tanpa_target_tidak_dipaksa(self):
        rps = rps_sederhana(cpmk=[{
            "id": "CPMK1", "bloom": ["C2", "C3"],
            "deskripsi": "Mampu menjelaskan konsep jaringan."
        }])
        hasil = generator.bandingkan_level_kko(rps)[0]
        self.assertEqual(hasil["status"], "target_belum_ditentukan")

    def test_kko_tidak_ditemukan_dilaporkan_tanpa_galat(self):
        rps = rps_sederhana(sub_cpmk=[{
            "id": "Sub-CPMK1", "domain": "kognitif", "level_target": "C3",
            "deskripsi": "Kemampuan keamanan jaringan tingkat lanjut."
        }])
        hasil = generator.bandingkan_level_kko(rps)[0]
        self.assertEqual(hasil["status"], "kko_tidak_ditemukan")

    def test_validator_utama_menolak_level_yang_berbeda(self):
        sumber = BASE / "data" / "rps" / "TI60209.yaml"
        rps = copy.deepcopy(yaml.safe_load(sumber.read_text(encoding="utf8")))
        rps["cpmk"][0]["domain"] = "kognitif"
        rps["cpmk"][0]["level_target"] = "C4"
        with self.assertRaisesRegex(generator.Galat, "CPMK CPMK1.*C2.*C4"):
            generator.periksa(rps, "TI60209-uji")

    def test_rps_lama_tetap_lolos(self):
        sumber = BASE / "data" / "rps" / "TI60209.yaml"
        rps = yaml.safe_load(sumber.read_text(encoding="utf8"))
        generator.periksa(rps, sumber.name)


if __name__ == "__main__":
    unittest.main()
