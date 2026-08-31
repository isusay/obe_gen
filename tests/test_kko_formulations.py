import unittest

import rps_generator as generator
from kko_parser import parse_kko


def capaian(teks, target):
    return {
        "cpmk": [{
            "id": "CPMK-UJI",
            "domain": "kognitif",
            "level_target": target,
            "deskripsi": teks,
        }],
        "sub_cpmk": [],
    }


class VariasiRumusanKKOTest(unittest.TestCase):
    def test_rumusan_benar_untuk_setiap_level_c1_sampai_c6(self):
        kasus = [
            ("C1", "Mahasiswa mampu menyebutkan komponen utama firewall.", "menyebutkan"),
            ("C2", "Mahasiswa mampu menjelaskan fungsi access control list.", "menjelaskan"),
            ("C3", "Mahasiswa mampu mengonfigurasi firewall sesuai prosedur.", "mengonfigurasi"),
            ("C4", "Mahasiswa mampu menganalisis pola serangan pada log firewall.", "menganalisis"),
            ("C5", "Mahasiswa mampu mengevaluasi aturan firewall berdasarkan standar keamanan.", "mengevaluasi"),
            ("C6", "Mahasiswa mampu merancang arsitektur keamanan jaringan organisasi.", "merancang"),
        ]
        for target, teks, kata in kasus:
            with self.subTest(target=target, teks=teks):
                hasil = generator.bandingkan_level_kko(capaian(teks, target))[0]
                self.assertEqual(hasil["status"], "sesuai")
                self.assertEqual(hasil["kata_kerja"], kata)
                self.assertEqual(hasil["level_terdeteksi"], target)

    def test_rumusan_benar_dengan_variasi_frasa_pembuka_dan_tanda_baca(self):
        kasus = [
            ("Mampu MENJELASKAN fungsi router.", "menjelaskan", "C2"),
            ("Mahasiswa dapat menerapkan autentikasi dua faktor.", "menerapkan", "C3"),
            ("Peserta didik mampu mendiagnosis gangguan jaringan.", "mendiagnosis", "C4"),
            (
                "Setelah mengikuti perkuliahan mahasiswa mampu merancang solusi keamanan.",
                "merancang",
                "C6",
            ),
        ]
        for teks, kata, level in kasus:
            with self.subTest(teks=teks):
                hasil = parse_kko(teks)
                self.assertEqual(hasil["kko_utama"]["kata_kerja"], kata)
                self.assertEqual(hasil["kko_utama"]["level"], level)

    def test_rumusan_salah_karena_kko_tidak_sesuai_level_target(self):
        kasus = [
            ("C4", "Mahasiswa mampu menjelaskan konsep enkripsi.", "C2"),
            ("C3", "Mahasiswa mampu merancang sistem deteksi intrusi.", "C6"),
            ("C5", "Mahasiswa mampu mengonfigurasi access control list.", "C3"),
            ("C1", "Mahasiswa mampu menganalisis penyebab serangan.", "C4"),
        ]
        for target, teks, terdeteksi in kasus:
            with self.subTest(target=target, teks=teks):
                hasil = generator.bandingkan_level_kko(capaian(teks, target))[0]
                self.assertEqual(hasil["status"], "tidak_sesuai")
                self.assertEqual(hasil["level_terdeteksi"], terdeteksi)

    def test_rumusan_salah_karena_kata_kerja_tidak_terukur(self):
        kasus = [
            ("Mahasiswa mampu memahami keamanan jaringan.", "memahami"),
            ("Mahasiswa mengetahui fungsi firewall.", "mengetahui"),
            ("Mahasiswa mengerti prinsip kriptografi.", "mengerti"),
            ("Mahasiswa mampu menguasai administrasi jaringan.", "menguasai"),
            ("Mahasiswa menyadari pentingnya keamanan data.", "menyadari"),
            ("Mahasiswa mempelajari mekanisme autentikasi.", "mempelajari"),
        ]
        for teks, kata in kasus:
            with self.subTest(teks=teks):
                hasil = generator.bandingkan_level_kko(capaian(teks, "C2"))[0]
                self.assertEqual(hasil["status"], "kata_tidak_terukur")
                self.assertEqual(hasil["kata_kerja"], kata)

    def test_rumusan_ambigu_memerlukan_konfirmasi_jika_target_mungkin(self):
        kasus = [
            ("C4", "Mahasiswa mampu mengidentifikasi aset jaringan.", ["C1", "C4"]),
            ("C5", "Mahasiswa mampu menentukan kebijakan keamanan.", ["C3", "C5"]),
            ("C4", "Mahasiswa mampu menguji keamanan aplikasi.", ["C3", "C4", "C5"]),
            ("C6", "Mahasiswa mampu menyusun dokumentasi teknis.", ["C3", "C6"]),
        ]
        for target, teks, kandidat in kasus:
            with self.subTest(target=target, teks=teks):
                hasil = generator.bandingkan_level_kko(capaian(teks, target))[0]
                self.assertEqual(hasil["status"], "perlu_konfirmasi")
                self.assertEqual(hasil["kemungkinan_level"], kandidat)

    def test_rumusan_ambigu_dinyatakan_salah_jika_target_di_luar_kandidat(self):
        hasil = generator.bandingkan_level_kko(capaian(
            "Mahasiswa mampu menentukan konfigurasi yang sesuai.", "C2"
        ))[0]
        self.assertEqual(hasil["status"], "tidak_sesuai")
        self.assertEqual(hasil["kemungkinan_level"], ["C3", "C5"])

    def test_rumusan_tanpa_kko_yang_dikenali(self):
        kasus = [
            "Kemampuan keamanan jaringan tingkat lanjut.",
            "Wawasan mengenai perlindungan data dan privasi.",
            "Keamanan jaringan dalam lingkungan organisasi.",
        ]
        for teks in kasus:
            with self.subTest(teks=teks):
                hasil = generator.bandingkan_level_kko(capaian(teks, "C3"))[0]
                self.assertEqual(hasil["status"], "kko_tidak_ditemukan")
                self.assertIsNone(hasil["kata_kerja"])

    def test_frasa_spesifik_mengalahkan_kata_kerja_ambigu(self):
        kasus = [
            (
                "Mahasiswa mampu menguji berdasarkan kriteria keamanan yang ditetapkan.",
                "menguji berdasarkan kriteria",
                "C5",
            ),
            (
                "Mahasiswa mampu melakukan prosedur pemindaian kerentanan.",
                "melakukan prosedur",
                "C3",
            ),
            (
                "Mahasiswa mampu mengidentifikasi penyebab kegagalan autentikasi.",
                "mengidentifikasi penyebab",
                "C4",
            ),
        ]
        for teks, kata, level in kasus:
            with self.subTest(teks=teks):
                hasil = parse_kko(teks)
                self.assertEqual(hasil["kko_utama"]["kategori"], "terukur")
                self.assertEqual(hasil["kko_utama"]["kata_kerja"], kata)
                self.assertEqual(hasil["kko_utama"]["level"], level)

    def test_indikator_benar_dan_salah(self):
        rps = {
            "cpmk": [],
            "sub_cpmk": [],
            "mingguan": [{
                "minggu": 1,
                "indikator": [
                    "Menjelaskan fungsi firewall dengan benar.",
                    "Memahami fungsi firewall.",
                    "Wawasan keamanan jaringan.",
                ],
            }],
        }
        tidak_terukur = generator.temukan_kata_tidak_terukur(rps)
        self.assertEqual(
            [(x["lokasi"], x["kata_kerja"]) for x in tidak_terukur],
            [("Indikator minggu 1.2", "memahami")],
        )

        laporan = generator.buat_laporan_mutu_kko(rps)
        indikator_tidak_dikenali = [
            x for x in laporan["temuan"]
            if x["kode"] == "kko_indikator_tidak_ditemukan"
        ]
        self.assertEqual(len(indikator_tidak_dikenali), 1)
        self.assertEqual(indikator_tidak_dikenali[0]["lokasi"], "Indikator minggu 1.3")


if __name__ == "__main__":
    unittest.main()
