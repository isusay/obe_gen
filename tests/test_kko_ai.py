import json
import unittest
from pathlib import Path
from unittest.mock import patch

import ai_provider
import kko_ai
import webapp


BASE = Path(__file__).resolve().parents[1]


def respons_saran():
    return {
        "ringkasan": "Satu rumusan perlu disesuaikan.",
        "saran": [{
            "komponen": "CPMK",
            "identitas": "CPMK1",
            "teks_asli": "Mampu memahami keamanan jaringan.",
            "level_target": "C2",
            "level_target_saran": "C2",
            "rumusan_saran": "Mampu menjelaskan konsep keamanan jaringan.",
            "alasan": "Menjelaskan merupakan KKO terukur pada C2.",
            "prioritas": "tinggi",
        }],
    }


class SaranKKOAITest(unittest.TestCase):
    def test_membuat_payload_ringkas_dan_respons_terstruktur(self):
        rps = {
            "kode_mk": "TI0001",
            "nama_mk": "Contoh",
            "cpmk": [{"id": "CPMK1", "deskripsi": "Mampu memahami konsep."}],
            "sub_cpmk": [],
            "mingguan": [
                {"minggu": 1, "indikator": ["Menjelaskan konsep."]},
                {"minggu": 8, "ujian": "UTS", "indikator": []},
            ],
            "pustaka": ["Tidak perlu dikirim"],
        }
        laporan = {
            "hasil_level": [],
            "temuan": [{"lokasi": "CPMK CPMK1", "pesan": "Tidak terukur."}],
        }
        with patch(
            "kko_ai.ai_provider.panggil",
            return_value=json.dumps(respons_saran(), ensure_ascii=False),
        ) as panggil:
            hasil = kko_ai.buat_saran(rps, laporan)

        self.assertEqual(hasil["saran"][0]["prioritas"], "tinggi")
        _, prompt = panggil.call_args.args
        payload = json.loads(prompt.split("payload JSON RPS:\n", 1)[1])
        self.assertEqual(len(payload["mingguan"]), 1)
        self.assertNotIn("pustaka", payload)
        self.assertEqual(panggil.call_args.kwargs["temperature"], 0.2)
        format_respons = panggil.call_args.kwargs["response_format"]
        self.assertEqual(format_respons["type"], "json_schema")
        self.assertTrue(format_respons["json_schema"]["strict"])
        self.assertEqual(
            format_respons["json_schema"]["schema"]["required"],
            ["ringkasan", "saran"],
        )

    def test_menerima_json_dalam_markdown_fence(self):
        teks = "```json\n" + json.dumps(respons_saran()) + "\n```"
        with patch("kko_ai.ai_provider.panggil", return_value=teks):
            hasil = kko_ai.buat_saran({}, {"temuan": []})
        self.assertEqual(len(hasil["saran"]), 1)

    def test_menerima_markdown_fence_dengan_teks_pembuka_dan_penutup(self):
        fence = chr(96) * 3
        teks = (
            "Berikut hasil analisis saya.\n"
            + fence + "json\n"
            + json.dumps(respons_saran())
            + "\n" + fence
            + "\nSilakan tinjau sebelum diterapkan."
        )
        with patch("kko_ai.ai_provider.panggil", return_value=teks):
            hasil = kko_ai.buat_saran({}, {"temuan": []})
        self.assertEqual(hasil["ringkasan"], "Satu rumusan perlu disesuaikan.")

    def test_menerima_objek_json_di_antara_teks_biasa(self):
        teks = (
            "Analisis selesai.\n"
            + json.dumps(respons_saran())
            + "\nRespons ini belum diterapkan."
        )
        with patch("kko_ai.ai_provider.panggil", return_value=teks):
            hasil = kko_ai.buat_saran({}, {"temuan": []})
        self.assertEqual(hasil["saran"][0]["identitas"], "CPMK1")

    def test_melewati_kurung_kurawal_teks_yang_bukan_json(self):
        teks = (
            "Catatan {ini bukan JSON}. Hasil:\n"
            + json.dumps(respons_saran())
        )
        with patch("kko_ai.ai_provider.panggil", return_value=teks):
            hasil = kko_ai.buat_saran({}, {"temuan": []})
        self.assertEqual(len(hasil["saran"]), 1)

    def test_menolak_respons_bukan_json(self):
        with patch("kko_ai.ai_provider.panggil", return_value="jawaban bebas"):
            with self.assertRaises(ai_provider.PanggilanAIError):
                kko_ai.buat_saran({}, {"temuan": [{}]})

    def test_menolak_respons_kosong_dan_json_terpotong(self):
        for teks in ("   ", '{"ringkasan": "belum selesai"'):
            with self.subTest(teks=teks):
                with patch("kko_ai.ai_provider.panggil", return_value=teks):
                    with self.assertRaises(ai_provider.PanggilanAIError):
                        kko_ai.buat_saran({}, {"temuan": [{}]})

    def test_menolak_json_array(self):
        with patch(
            "kko_ai.ai_provider.panggil",
            return_value=json.dumps([respons_saran()]),
        ):
            with self.assertRaisesRegex(
                ai_provider.PanggilanAIError, "harus berupa objek"
            ):
                kko_ai.buat_saran({}, {"temuan": [{}]})

    def test_route_tidak_menyimpan_perubahan_rps(self):
        sumber = BASE / "data" / "rps" / "TI60209.yaml"
        sebelum = sumber.read_bytes()
        hasil_ai = respons_saran()

        with webapp.app.test_client() as client:
            with client.session_transaction() as sesi:
                sesi["username"] = "admin"
                sesi["_csrf"] = "token-uji"
            with patch("webapp.ai_terkonfigurasi", return_value=True), patch(
                "webapp.kko_ai.buat_saran", return_value=hasil_ai
            ):
                respons = client.post(
                    "/saran-kko/TI60209",
                    data={"mode": "yaml", "isi": sebelum.decode("utf8"),
                          "_csrf": "token-uji"},
                )

        self.assertEqual(respons.status_code, 200)
        self.assertIn("Menjelaskan merupakan KKO terukur", respons.get_data(as_text=True))
        self.assertEqual(sumber.read_bytes(), sebelum)


class ContohJSONPadaPromptTest(unittest.TestCase):
    """Contoh 'Format respons' di SYSTEM_PROMPT harus JSON yang valid.

    Pernah rusak karena tanda kutip bersarang (\"C3\") ditulis di dalam string
    tiga-kutip Python, sehingga model diberi contoh cacat lalu mengembalikan
    struktur yang gagal divalidasi.
    """

    def _contoh(self):
        return kko_ai.SYSTEM_PROMPT.split("Format respons:")[1].strip()

    def test_contoh_dapat_diparse(self):
        json.loads(self._contoh())

    def test_contoh_memuat_kunci_yang_divalidasi(self):
        data = json.loads(self._contoh())
        self.assertIsInstance(data.get("ringkasan"), str)
        self.assertIsInstance(data.get("saran"), list)
        self.assertTrue(data["saran"])
        for kunci in ("komponen", "identitas", "teks_asli", "level_target",
                      "level_target_saran", "rumusan_saran", "alasan", "prioritas"):
            self.assertIn(kunci, data["saran"][0])

    def test_contoh_lolos_validator_respons(self):
        """Contoh pada prompt harus lolos pemeriksaan yang sama dengan respons asli."""
        kko_ai._validasi_respons(json.loads(self._contoh()))


if __name__ == "__main__":
    unittest.main()
