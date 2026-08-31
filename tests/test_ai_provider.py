import unittest
from unittest.mock import Mock, patch

import ai_provider


def konfigurasi(base_url):
    return {
        "provider": "openai",
        "api_key": "kunci-uji",
        "base_url": base_url,
        "model": "model-uji",
    }


def respons_ok():
    respons = Mock()
    respons.status_code = 200
    respons.json.return_value = {
        "choices": [{"message": {"content": '{"ok": true}'}}]
    }
    return respons


class StructuredOutputProviderTest(unittest.TestCase):
    def test_openrouter_mengirim_schema_dan_mewajibkan_endpoint_pendukung(self):
        schema = {
            "type": "json_schema",
            "json_schema": {
                "name": "uji",
                "strict": True,
                "schema": {"type": "object"},
            },
        }
        with patch("ai_provider.requests.post", return_value=respons_ok()) as post:
            hasil = ai_provider._panggil_openai(
                "sistem",
                "pengguna",
                konfigurasi("https://openrouter.ai/api/v1/chat/completions"),
                100,
                0.2,
                response_format=schema,
            )

        payload = post.call_args.kwargs["json"]
        self.assertEqual(hasil, '{"ok": true}')
        self.assertEqual(payload["response_format"], schema)
        self.assertEqual(payload["provider"], {"require_parameters": True})

    def test_provider_non_openrouter_tidak_menerima_preferensi_routing(self):
        schema = {
            "type": "json_schema",
            "json_schema": {"name": "uji", "strict": True, "schema": {}},
        }
        with patch("ai_provider.requests.post", return_value=respons_ok()) as post:
            ai_provider._panggil_openai(
                "sistem",
                "pengguna",
                konfigurasi("https://api.openai.com/v1/chat/completions"),
                100,
                0.2,
                response_format=schema,
            )

        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["response_format"], schema)
        self.assertNotIn("provider", payload)

    def test_panggilan_biasa_tidak_diberi_response_format(self):
        with patch("ai_provider.requests.post", return_value=respons_ok()) as post:
            ai_provider._panggil_openai(
                "sistem",
                "pengguna",
                konfigurasi("https://openrouter.ai/api/v1/chat/completions"),
                100,
                0.4,
            )

        payload = post.call_args.kwargs["json"]
        self.assertNotIn("response_format", payload)
        self.assertNotIn("provider", payload)


if __name__ == "__main__":
    unittest.main()
