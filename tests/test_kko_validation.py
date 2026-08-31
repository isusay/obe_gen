import copy
import unittest
from pathlib import Path

import yaml

import rps_generator as generator


BASE = Path(__file__).resolve().parents[1]


class ValidasiKataTidakTerukurTest(unittest.TestCase):
    def test_mendeteksi_di_cpmk_sub_cpmk_dan_indikator(self):
        rps = {
            "deskripsi_singkat": "Mahasiswa memahami gambaran umum mata kuliah.",
            "cpmk": [{"id": "CPMK1", "deskripsi": "Mampu memahami konsep jaringan."}],
            "sub_cpmk": [
                {"id": "Sub-CPMK1", "deskripsi": "Mahasiswa mengetahui fungsi firewall."}
            ],
            "mingguan": [
                {"minggu": 1, "indikator": ["Mengerti cara kerja firewall."]}
            ],
        }
        temuan = generator.temukan_kata_tidak_terukur(rps)
        self.assertEqual([x["kata_kerja"] for x in temuan], [
            "memahami", "mengetahui", "mengerti"
        ])
        self.assertEqual([x["lokasi"] for x in temuan], [
            "CPMK CPMK1", "Sub-CPMK Sub-CPMK1", "Indikator minggu 1.1"
        ])

    def test_tidak_memeriksa_deskripsi_mata_kuliah(self):
        rps = {
            "deskripsi_singkat": "Mahasiswa memahami ruang lingkup mata kuliah.",
            "cpmk": [],
            "sub_cpmk": [],
            "mingguan": [],
        }
        self.assertEqual(generator.temukan_kata_tidak_terukur(rps), [])

    def test_kata_terukur_dan_substring_tidak_dilaporkan(self):
        rps = {
            "cpmk": [{"id": "CPMK1", "deskripsi": "Mampu menganalisis pengetahuan awal."}],
            "sub_cpmk": [],
            "mingguan": [],
        }
        self.assertEqual(generator.temukan_kata_tidak_terukur(rps), [])

    def test_validator_utama_menolak_kata_tidak_terukur(self):
        sumber = BASE / "data" / "rps" / "TI60209.yaml"
        rps = yaml.safe_load(sumber.read_text(encoding="utf8"))
        rps = copy.deepcopy(rps)
        rps["cpmk"][0]["deskripsi"] = "Mampu memahami keamanan jaringan."
        with self.assertRaisesRegex(generator.Galat, "CPMK CPMK1.*memahami"):
            generator.periksa(rps, "TI60209-uji")

    def test_rps_valid_tetap_lolos(self):
        sumber = BASE / "data" / "rps" / "TI60209.yaml"
        rps = yaml.safe_load(sumber.read_text(encoding="utf8"))
        generator.periksa(rps, sumber.name)


if __name__ == "__main__":
    unittest.main()
