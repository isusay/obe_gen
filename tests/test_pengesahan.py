import tempfile
import unittest
import re
from pathlib import Path
from unittest.mock import patch

import yaml
from docx import Document
from docx.oxml.ns import qn

import rps_generator as generator
import webapp


BASE = Path(__file__).resolve().parents[1]


def teks_sel(tc):
    return "".join(node.text or "" for node in tc.iter(qn("w:t"))).strip()


class PengesahanProdiTest(unittest.TestCase):
    def test_urutan_jabatan_pengesah(self):
        self.assertEqual(generator.JABATAN_PENGESAH, (
            "Ketua Penjamu Fakultas",
            "Dekan Fakultas",
            "Ketua Penjamu Rektorat",
        ))

    def test_gambar_tanda_tangan_ditemukan_berdasarkan_posisi(self):
        for posisi in range(1, 4):
            path = generator._cari_file_ttd("Nama Pengesah", posisi)
            self.assertIsNotNone(path)
            self.assertEqual(path.name, f"ttd_p{posisi}.jpeg")

    def test_nama_pengesah_diambil_dari_data_prodi(self):
        data = yaml.safe_load(
            (BASE / "data" / "prodi" / "ti.yaml").read_text(encoding="utf8")
        )
        self.assertEqual(
            generator.muat_pengesahan_prodi("ti"),
            data["pengesahan"],
        )

    def test_docx_memakai_jabatan_dan_nama_terbaru_dari_prodi(self):
        sumber = BASE / "data" / "rps" / "TI60209.yaml"
        rps = yaml.safe_load(sumber.read_text(encoding="utf8"))
        rps["pengesahan"] = ["Nama Lama 1", "Nama Lama 2", "Nama Lama 3"]
        nama_prodi = generator.muat_pengesahan_prodi("ti")

        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            spesifikasi = folder / "TI60209.yaml"
            keluaran = folder / "TI60209.docx"
            spesifikasi.write_text(
                yaml.safe_dump(rps, allow_unicode=True, sort_keys=False),
                encoding="utf8",
            )
            generator.buat_rps(spesifikasi, keluaran)
            doc = Document(keluaran)

        tabel = doc.tables[generator.T_IDENT]._tbl
        jabatan = [
            teks_sel(tc) for tc in generator.cells(tabel.tr_lst[2])[1:4]
        ]
        nama = [
            teks_sel(tc) for tc in generator.cells(tabel.tr_lst[3])[1:4]
        ]
        gambar = [
            len(tc.findall(".//" + qn("w:drawing")))
            for tc in generator.cells(tabel.tr_lst[3])[1:4]
        ]
        self.assertEqual(jabatan, list(generator.JABATAN_PENGESAH))
        self.assertEqual(gambar, [1, 1, 1])
        for posisi, nama_terbaru in enumerate(nama_prodi):
            nilai = (
                nama_terbaru.get("nama", "")
                if isinstance(nama_terbaru, dict)
                else str(nama_terbaru)
            )
            self.assertIn(nilai, nama[posisi])
            self.assertNotIn(f"Nama Lama {posisi + 1}", nama[posisi])

    def test_halaman_prodi_dan_editor_memakai_label_yang_sama(self):
        pengesahan_prodi = generator.muat_pengesahan_prodi("ti")
        pengesah_2 = pengesahan_prodi[1]
        nama_pengesah_2 = (
            pengesah_2.get("nama", "")
            if isinstance(pengesah_2, dict)
            else str(pengesah_2)
        )

        with webapp.app.test_client() as client:
            with client.session_transaction() as sesi:
                sesi["username"] = "admin"
            halaman_prodi = client.get("/prodi/ti").get_data(as_text=True)
            editor = client.get("/edit/TI60209").get_data(as_text=True)

        self.assertEqual(halaman_prodi.count("Ketua Penjamu Fakultas"), 1)
        self.assertEqual(halaman_prodi.count("Dekan Fakultas"), 1)
        self.assertEqual(halaman_prodi.count("Ketua Penjamu Rektorat"), 1)
        self.assertIn("bersumber dari halaman Kelola Prodi", editor)
        nilai_pengesah_2 = re.search(
            r'id="pengesah-rps-2"[^>]*value="([^"]*)"', editor, flags=re.S
        )
        self.assertIsNotNone(nilai_pengesah_2)
        self.assertEqual(
            nilai_pengesah_2.group(1),
            nama_pengesah_2,
        )

    def test_pratinjau_membangun_ulang_docx_usang_dan_tidak_dicache(self):
        nama_docx = "RPS_FKTI60201_Komunikasi_Interpersonal.docx"
        path_docx = generator.OUT / nama_docx
        self.assertTrue(path_docx.exists())

        with webapp.app.test_client() as client:
            with client.session_transaction() as sesi:
                sesi["username"] = "admin"
            with patch("webapp._docx_rps_usang", return_value=True), patch(
                "webapp.gen.buat_rps"
            ) as buat:
                respons = client.get(f"/pratinjau/{nama_docx}")

        self.assertEqual(respons.status_code, 200)
        buat.assert_called_once_with(
            webapp.RPS_DIR / "FKTI60201.yaml",
            path_docx,
        )
        self.assertIn("no-store", respons.headers["Cache-Control"])


if __name__ == "__main__":
    unittest.main()
