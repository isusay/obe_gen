"""
Modul AI Academic Quality Assistant.
===================================
Menganalisis keselarasan konstruktif (constructive alignment) dan keselarasan 
Taksonomi Bloom pada rancangan pembelajaran (RPS) menggunakan LLM.
"""
from __future__ import annotations

import json
import logging
import re
import ai_provider

logger = logging.getLogger(__name__)


def audit_rps_mutu(rps_spec: dict) -> dict:
    """Menganalisis kualitas akademik RPS secara mendalam menggunakan LLM.
    
    Mengembalikan dictionary dengan struktur hasil audit mutu, skor, temuan, 
    dan saran perbaikan dalam bentuk JSON.
    """
    # Bersihkan / perkecil payload spec agar tidak boros token
    spec_clean = {
        "mata_kuliah": rps_spec.get("mata_kuliah", {}),
        "cpl_dibebankan": rps_spec.get("cpl_dibebankan", []),
        "cpmk": rps_spec.get("cpmk", {}),
        "sub_cpmk": rps_spec.get("sub_cpmk", {}),
        "minggu": []
    }
    
    # Ambil data penting tiap minggu
    for m in rps_spec.get("minggu", []):
        spec_clean["minggu"].append({
            "nomor": m.get("nomor"),
            "sub_cpmk": m.get("sub_cpmk", []),
            "indikator": m.get("indikator", []),
            "kriteria_penilaian": m.get("kriteria_penilaian", []),
            "metode_pembelajaran": m.get("metode_pembelajaran", []),
            "materi_pembelajaran": m.get("materi_pembelajaran", []),
            "bobot_penilaian": m.get("bobot_penilaian", 0)
        })

    system_prompt = """Anda adalah pakar penjaminan mutu kurikulum perguruan tinggi berbasis OBE (Outcome-Based Education).
Tugas Anda adalah melakukan audit mutu akademik terhadap dokumen Rencana Pembelajaran Semester (RPS) mata kuliah.

Fokus audit Anda mencakup 2 kriteria utama:
1. Keselarasan Taksonomi Bloom (Bloom's Taxonomy):
   - Periksa apakah rumusan CPL, CPMK, dan Sub-CPMK menggunakan Kata Kerja Operasional (KKO) yang terukur.
   - Deteksi penggunaan kata kerja yang tidak terukur dan sulit dievaluasi (seperti "memahami", "mengerti", "mengetahui", "mempelajari").
   
2. Keselarasan Konstruktif (Constructive Alignment):
   - Periksa keselarasan vertikal: Apakah Bentuk/Kriteria Penilaian dan Metode Pembelajaran di tiap minggu sejalan dengan level kognitif Sub-CPMK?
   - Contoh mismatch: Sub-CPMK menuntut tingkat kognitif C6 (Mencipta/Mendesain - misalnya "mampu mendesain arsitektur jaringan"), namun Metode Pembelajaran hanya Kuliah Teori dan Penilaiannya hanya Pilihan Ganda (C1/C2). Ini adalah Mismatch yang harus dilaporkan.

Tanggapan Anda HARUS hanya berupa valid JSON. Jangan menulis pembuka, penutup, penjelasan di luar JSON, atau tanda kutip markdown (seperti ```json). JSON harus mematuhi skema berikut:

{
  "score_bloom": 85, // Integer 0-100 (Kualitas rumusan KKO taksonomi)
  "score_alignment": 90, // Integer 0-100 (Tingkat keselarasan metode & evaluasi dengan Sub-CPMK)
  "catatan_utama": "Teks ringkasan hasil audit keseluruhan...",
  "bloom_findings": [
    {
      "komponen": "CPMK1 / Sub-CPMK 3",
      "teks_asli": "Teks rumusan yang salah...",
      "masalah": "Menggunakan kata tidak terukur 'memahami'...",
      "saran": "Ganti dengan 'menjelaskan' atau 'mengidentifikasi'..."
    }
  ],
  "alignment_findings": [
    {
      "minggu": "Minggu 3 & 4",
      "sub_cpmk": "Teks Sub-CPMK bersangkutan...",
      "metode": "Teks Metode Pembelajaran...",
      "penilaian": "Teks Bentuk/Kriteria Penilaian...",
      "masalah": "Ketidakselarasan metode/evaluasi dengan tingkat kognitif...",
      "saran": "Saran perubahan bentuk ujian atau metode pengajaran..."
    }
  ]
}
"""

    user_prompt = f"Berikut adalah data spesifikasi RPS dalam format JSON:\n{json.dumps(spec_clean, indent=2, ensure_ascii=False)}"
    
    try:
        response_text = ai_provider.panggil(system_prompt, user_prompt, temperature=0.3)
        # Bersihkan pembungkus json jika ada
        response_text = re.sub(r"^```(?:json)?\s*", "", response_text.strip(), flags=re.IGNORECASE)
        response_text = re.sub(r"\s*```$", "", response_text, flags=re.IGNORECASE)
        
        result = json.loads(response_text)
        
        # Validasi struktur minimal
        if "score_bloom" not in result or "score_alignment" not in result:
            raise ValueError("Struktur JSON tidak lengkap dari LLM.")
            
        return result
    except Exception as x:
        logger.exception("Kesalahan saat menjalankan audit AI.")
        # Fallback response jika AI gagal
        return {
            "score_bloom": 0,
            "score_alignment": 0,
            "catatan_utama": f"Gagal melakukan audit AI: {str(x)}",
            "bloom_findings": [],
            "alignment_findings": []
        }
