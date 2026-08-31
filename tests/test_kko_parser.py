import unittest

from kko_parser import normalisasi_teks, parse_kko


class ParserKKOTest(unittest.TestCase):
    def test_mendeteksi_kko_tunggal_dan_frasa_pembuka(self):
        hasil = parse_kko(
            "Mahasiswa mampu menganalisis log firewall untuk menemukan pola serangan."
        )
        self.assertEqual(hasil["frasa_pembuka"], "mahasiswa mampu")
        self.assertEqual(hasil["kko_utama"]["kata_kerja"], "menganalisis")
        self.assertEqual(hasil["kko_utama"]["level"], "C4")
        self.assertEqual(hasil["kko_utama"]["kategori"], "terukur")

    def test_frasa_terpanjang_mengalahkan_kata_yang_ambigu(self):
        hasil = parse_kko("Mahasiswa mampu mengidentifikasi pola serangan jaringan.")
        self.assertEqual(len(hasil["temuan"]), 1)
        self.assertEqual(hasil["kko_utama"]["kata_kerja"], "mengidentifikasi pola")
        self.assertEqual(hasil["kko_utama"]["level"], "C4")

    def test_kata_kerja_ambigu_membawa_semua_kandidat_level(self):
        hasil = parse_kko("Mahasiswa mampu menentukan konfigurasi yang sesuai.")
        self.assertEqual(hasil["kko_utama"]["kategori"], "ambigu")
        self.assertIsNone(hasil["kko_utama"]["level"])
        self.assertEqual(hasil["kko_utama"]["kemungkinan_level"], ["C3", "C5"])

    def test_kata_melakukan_tidak_dipaksa_ke_satu_level(self):
        hasil = parse_kko("Mahasiswa mampu melakukan analisis trafik jaringan.")
        self.assertEqual(hasil["kko_utama"]["kata_kerja"], "melakukan")
        self.assertEqual(hasil["kko_utama"]["kategori"], "ambigu")
        self.assertEqual(hasil["kko_utama"]["kemungkinan_level"], ["C3", "C4", "C5"])

    def test_kata_tidak_terukur(self):
        hasil = parse_kko("Mahasiswa memahami konsep keamanan jaringan.")
        self.assertEqual(hasil["kko_utama"]["kategori"], "tidak_terukur")
        self.assertEqual(hasil["kko_utama"]["kata_kerja"], "memahami")
        self.assertTrue(hasil["kko_utama"]["alasan"])

    def test_mendeteksi_beberapa_kko_dan_memilih_yang_pertama(self):
        hasil = parse_kko("Menjelaskan konsep lalu menganalisis hasil pengujian.")
        self.assertEqual(
            [x["kata_kerja"] for x in hasil["temuan"]],
            ["menjelaskan", "menganalisis"],
        )
        self.assertEqual(hasil["kko_utama"]["level"], "C2")

    def test_normalisasi_tidak_mencocokkan_substring(self):
        self.assertEqual(normalisasi_teks("  ANALISIS—JARINGAN!  "), "analisis jaringan")
        hasil = parse_kko("Mahasiswa memiliki pengetahuan keamanan jaringan.")
        self.assertIsNone(hasil["kko_utama"])

    def test_input_kosong(self):
        hasil = parse_kko("")
        self.assertEqual(hasil["temuan"], [])
        self.assertIsNone(hasil["kko_utama"])


if __name__ == "__main__":
    unittest.main()
