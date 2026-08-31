import copy
import unittest
from pathlib import Path

import yaml

import rps_generator as generator


BASE = Path(__file__).resolve().parents[1]


def data_valid():
    return {
        "cpmk": [
            {"id": "CPMK1", "deskripsi": "Mampu menjelaskan konsep."},
            {"id": "CPMK2", "deskripsi": "Mampu menerapkan prosedur."},
        ],
        "sub_cpmk": [
            {"id": "Sub-CPMK1", "cpmk": [1], "deskripsi": "Menjelaskan konsep dasar."},
            {"id": "Sub-CPMK2", "cpmk": [2], "deskripsi": "Menerapkan prosedur kerja."},
            {"id": "Sub-CPMK3", "deskripsi": "UTS - Evaluasi capaian CPMK1."},
        ],
        "mingguan": [
            {"minggu": 1, "cpmk": [1], "sub_cpmk": "Sub-CPMK1", "indikator": ["Menjelaskan konsep."]},
            {"minggu": 2, "cpmk": [2], "sub_cpmk": "Menerapkan prosedur kerja.", "indikator": ["Menerapkan prosedur."]},
            {"minggu": 8, "ujian": True, "indikator": []},
        ],
    }


class HubunganCapaianTest(unittest.TestCase):
    def test_relasi_valid_mendukung_id_deskripsi_dan_ujian_legacy(self):
        self.assertEqual(generator.periksa_hubungan_capaian(data_valid()), [])

    def test_cpmk_wajib_dijabarkan_sub_cpmk(self):
        rps = data_valid()
        rps["sub_cpmk"] = rps["sub_cpmk"][:1]
        kode = [x["kode"] for x in generator.periksa_hubungan_capaian(rps)]
        self.assertIn("cpmk_tanpa_sub", kode)

    def test_sub_biasa_wajib_merujuk_cpmk(self):
        rps = data_valid()
        rps["sub_cpmk"][0].pop("cpmk")
        kode = [x["kode"] for x in generator.periksa_hubungan_capaian(rps)]
        self.assertIn("sub_tanpa_cpmk", kode)

    def test_sub_wajib_digunakan_dalam_mingguan(self):
        rps = data_valid()
        rps["mingguan"] = rps["mingguan"][:1]
        kode = [x["kode"] for x in generator.periksa_hubungan_capaian(rps)]
        self.assertIn("sub_tidak_dipakai", kode)

    def test_referensi_deskripsi_ganda_dinyatakan_ambigu(self):
        rps = data_valid()
        rps["sub_cpmk"][0]["deskripsi"] = "Rumusan sama"
        rps["sub_cpmk"][1]["deskripsi"] = "Rumusan sama"
        rps["mingguan"][0]["sub_cpmk"] = "Rumusan sama"
        kode = [x["kode"] for x in generator.periksa_hubungan_capaian(rps)]
        self.assertIn("referensi_sub_ambigu", kode)

    def test_cpmk_mingguan_harus_sama_dengan_sub_cpmk(self):
        rps = data_valid()
        rps["mingguan"][0]["cpmk"] = [2]
        kode = [x["kode"] for x in generator.periksa_hubungan_capaian(rps)]
        self.assertIn("cpmk_minggu_tidak_konsisten", kode)

    def test_minggu_reguler_wajib_memiliki_indikator(self):
        rps = data_valid()
        rps["mingguan"][0]["indikator"] = []
        kode = [x["kode"] for x in generator.periksa_hubungan_capaian(rps)]
        self.assertIn("minggu_tanpa_indikator", kode)

    def test_referensi_sub_tidak_dikenal(self):
        rps = data_valid()
        rps["mingguan"][0]["sub_cpmk"] = "Sub-CPMK99"
        kode = [x["kode"] for x in generator.periksa_hubungan_capaian(rps)]
        self.assertIn("referensi_sub_tidak_dikenal", kode)

    def test_rps_contoh_memiliki_relasi_valid(self):
        sumber = BASE / "data" / "rps" / "TI60209.yaml"
        rps = yaml.safe_load(sumber.read_text(encoding="utf8"))
        self.assertEqual(generator.periksa_hubungan_capaian(rps), [])

    def test_validator_utama_menolak_relasi_rusak(self):
        sumber = BASE / "data" / "rps" / "TI60209.yaml"
        rps = copy.deepcopy(yaml.safe_load(sumber.read_text(encoding="utf8")))
        rps["mingguan"][0]["cpmk"] = [99]
        with self.assertRaisesRegex(generator.Galat, "tidak konsisten"):
            generator.periksa(rps, "TI60209-uji")


if __name__ == "__main__":
    unittest.main()
