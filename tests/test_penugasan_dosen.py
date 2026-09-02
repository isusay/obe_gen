"""RPS yang ditugaskan lewat menu Penugasan harus terlihat oleh dosennya.

Kepemilikan datang dari dua arah: `dibuat_oleh` di YAML dan tabel `penugasan`.
Dulu hanya arah pertama yang dihitung, sehingga MK yang ditugaskan prodi tidak
pernah muncul saat dosennya login.
"""
import unittest
from unittest.mock import patch

import webapp


def penugasan(*kode_mk):
    return [{"id": i, "prodi_kode": "ti", "kode_mk": k, "dosen_username": "sudarno"}
            for i, k in enumerate(kode_mk, 1)]


class PenugasanTerlihatOlehDosenTest(unittest.TestCase):
    def test_mk_yang_ditugaskan_muncul_di_daftar(self):
        with patch.object(webapp.database, "list_penugasan_by_dosen",
                          return_value=penugasan("TI60112")):
            kode = [m["kode"] for m in webapp.daftar_mk("sudarno")]
        self.assertIn("TI60112", kode)

    def test_dosen_lain_tidak_ikut_melihat(self):
        with patch.object(webapp.database, "list_penugasan_by_dosen",
                          return_value=[]):
            self.assertEqual(webapp.daftar_mk("dosen_lain"), [])

    def test_admin_tetap_melihat_semua(self):
        semua = webapp.daftar_mk(None)
        self.assertGreater(len(semua), 1)

    def test_kode_mk_tidak_peka_huruf_besar_kecil(self):
        with patch.object(webapp.database, "list_penugasan_by_dosen",
                          return_value=penugasan("ti60112")):
            kode = [m["kode"] for m in webapp.daftar_mk("sudarno")]
        self.assertIn("TI60112", kode)

    def test_galat_database_tidak_menjatuhkan_daftar(self):
        with patch.object(webapp.database, "list_penugasan_by_dosen",
                          side_effect=RuntimeError("db mati")):
            self.assertEqual(webapp.mk_ditugaskan("sudarno"), set())


class AksesMKTest(unittest.TestCase):
    def _dengan_dosen(self, kode, ditugaskan):
        dosen = {"username": "sudarno", "nama": "Sudarno", "role": "dosen"}
        with patch.object(webapp.auth, "cari_pengguna", return_value=dosen), \
             patch.object(webapp.database, "list_penugasan_by_dosen",
                          return_value=penugasan(*ditugaskan)):
            with webapp.app.test_request_context("/"):
                from flask import session
                session["username"] = "sudarno"
                return webapp.bisa_akses_mk(kode)

    def test_boleh_membuka_mk_yang_ditugaskan(self):
        self.assertTrue(self._dengan_dosen("TI60112", ["TI60112"]))

    def test_tidak_boleh_membuka_mk_orang_lain(self):
        self.assertFalse(self._dengan_dosen("TI60209", ["TI60112"]))


if __name__ == "__main__":
    unittest.main()
