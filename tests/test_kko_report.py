import copy
import unittest
from pathlib import Path

import yaml

import rps_generator as generator


BASE = Path(__file__).resolve().parents[1]


def laporan_lulus():
    return {
        "cpmk": [{
            "id": "CPMK1", "domain": "kognitif", "level_target": "C2",
            "deskripsi": "Mampu menjelaskan konsep jaringan."
        }],
        "sub_cpmk": [
            {
                "id": "Sub-CPMK1", "cpmk": [1], "domain": "kognitif",
                "level_target": "C2", "deskripsi": "Menjelaskan konsep jaringan."
            },
            {"id": "Sub-CPMK2", "deskripsi": "UTS - Evaluasi capaian CPMK1."},
        ],
        "mingguan": [{
            "minggu": 1, "cpmk": [1], "sub_cpmk": "Sub-CPMK1",
            "indikator": ["Menjelaskan konsep jaringan dengan benar."]
        }],
    }


class LaporanMutuKKOTest(unittest.TestCase):
    def test_laporan_tanpa_masalah_berstatus_lulus(self):
        laporan = generator.buat_laporan_mutu_kko(laporan_lulus())
        self.assertEqual(laporan["status"], "lulus")
        self.assertEqual(laporan["ringkasan"], {
            "sesuai": 2, "peringatan": 0, "error": 0, "total": 2
        })

    def test_sub_ujian_legacy_tidak_dihitung_sebagai_capaian(self):
        laporan = generator.buat_laporan_mutu_kko(laporan_lulus())
        self.assertEqual(len(laporan["hasil_level"]), 2)
        self.assertNotIn("Sub-CPMK Sub-CPMK2", {
            x["lokasi"] for x in laporan["hasil_level"]
        })

    def test_level_tidak_sesuai_membuat_panel_gagal(self):
        rps = copy.deepcopy(laporan_lulus())
        rps["cpmk"][0]["level_target"] = "C4"
        laporan = generator.buat_laporan_mutu_kko(rps)
        self.assertEqual(laporan["status"], "gagal")
        self.assertGreater(laporan["ringkasan"]["error"], 0)
        self.assertIn("tidak_sesuai", {x["kode"] for x in laporan["temuan"]})

    def test_ringkasan_rps_keamanan_jaringan(self):
        sumber = BASE / "data" / "rps" / "TI60209.yaml"
        rps = yaml.safe_load(sumber.read_text(encoding="utf8"))
        laporan = generator.buat_laporan_mutu_kko(rps)
        self.assertEqual(laporan["status"], "peringatan")
        self.assertEqual(laporan["ringkasan"]["total"], 19)
        self.assertEqual(laporan["ringkasan"]["error"], 0)
        self.assertEqual(
            sum(x["kode"] == "kko_indikator_tidak_ditemukan" for x in laporan["temuan"]),
            2,
        )


if __name__ == "__main__":
    unittest.main()
