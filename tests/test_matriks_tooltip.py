import unittest

import webapp


class TooltipMatriksTest(unittest.TestCase):
    def test_edit_matriks_memuat_rumusan_cpl_dan_bk_sebagai_tooltip(self):
        with webapp.app.test_client() as client:
            with client.session_transaction() as sesi:
                sesi["username"] = "admin"
            respons = client.get("/prodi/ti/matriks/edit/TI60102")

        html = respons.get_data(as_text=True)
        self.assertEqual(respons.status_code, 200)
        self.assertIn(
            'data-tooltip="Memiliki pengetahuan yang memadai terkait cara kerja sistem komputer',
            html,
        )
        self.assertIn('data-tooltip="Programming Fundamentals"', html)
        self.assertIn('id="mapping-tooltip"', html)
        self.assertIn('aria-label="CPL03 — Memiliki pengetahuan', html)
        self.assertIn('aria-label="BK14 — Programming Fundamentals"', html)
        self.assertNotRegex(
            html,
            r'class="mapping-option"[^>]*\stitle=',
        )


if __name__ == "__main__":
    unittest.main()
