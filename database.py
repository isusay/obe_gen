"""
Modul Database SQLite untuk Manajemen Program Studi dan AI Review History.
========================================================================
Menyimpan data dosen, penugasan mata kuliah, dan riwayat hasil audit mutu AI.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
DB_PATH = BASE / "data" / "prodi_management.db"


def get_db_connection() -> sqlite3.Connection:
    """Membuka koneksi ke database SQLite dengan format dictionary-like row."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    # Aktifkan Foreign Key constraints
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    """Membuat tabel-tabel database jika belum ada."""
    with get_db_connection() as conn:
        # Tabel Dosen
        conn.execute("""
            CREATE TABLE IF NOT EXISTS dosen (
                username TEXT PRIMARY KEY,
                nama TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'dosen',
                nip_nidn TEXT,
                email TEXT
            );
        """)
        
        # Tabel Penugasan Dosen Pengampu Mata Kuliah
        conn.execute("""
            CREATE TABLE IF NOT EXISTS penugasan (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                prodi_kode TEXT NOT NULL,
                kode_mk TEXT NOT NULL,
                dosen_username TEXT NOT NULL,
                FOREIGN KEY(dosen_username) REFERENCES dosen(username) ON DELETE CASCADE,
                UNIQUE(prodi_kode, kode_mk, dosen_username)
            );
        """)
        
        # Tabel Riwayat Review AI Academic Quality Assistant
        conn.execute("""
            CREATE TABLE IF NOT EXISTS ai_reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                prodi_kode TEXT NOT NULL,
                kode_mk TEXT NOT NULL,
                tanggal TEXT NOT NULL,
                score_alignment INTEGER,
                score_bloom INTEGER,
                detail TEXT
            );
        """)
        conn.commit()


def sync_dosen_from_yaml(users_list: list[dict]) -> None:
    """Menyelaraskan data dosen di database dengan data pengguna di users.yaml."""
    with get_db_connection() as conn:
        for u in users_list:
            username = u["username"].strip().lower()
            nama = u.get("nama", "").strip()
            role = u.get("role", "dosen").strip()
            
            # Cek apakah sudah ada di db
            cur = conn.execute("SELECT 1 FROM dosen WHERE username = ?", (username,))
            row = cur.fetchone()
            if row:
                # Update nama & role
                conn.execute(
                    "UPDATE dosen SET nama = ?, role = ? WHERE username = ?",
                    (nama, role, username)
                )
            else:
                # Insert baru
                conn.execute(
                    "INSERT INTO dosen (username, nama, role) VALUES (?, ?, ?)",
                    (username, nama, role)
                )
        
        # Hapus dosen di db yang sudah tidak ada di users_list (kecuali jika dia ditunjuk tapi user terhapus)
        active_usernames = [u["username"].strip().lower() for u in users_list]
        if active_usernames:
            placeholders = ",".join("?" for _ in active_usernames)
            conn.execute(
                f"DELETE FROM dosen WHERE username NOT IN ({placeholders})",
                active_usernames
            )
        else:
            conn.execute("DELETE FROM dosen")
            
        conn.commit()


# --- FUNGSI CRUD DOSEN ---

def list_dosen() -> list[dict]:
    """Mengembalikan daftar semua dosen."""
    with get_db_connection() as conn:
        cur = conn.execute("SELECT * FROM dosen ORDER BY nama ASC")
        return [dict(row) for row in cur.fetchall()]


def get_dosen(username: str) -> dict | None:
    """Mendapatkan data dosen berdasarkan username."""
    with get_db_connection() as conn:
        cur = conn.execute("SELECT * FROM dosen WHERE username = ?", (username.strip().lower(),))
        row = cur.fetchone()
        return dict(row) if row else None


def tambah_dosen(username: str, nama: str, role: str, nip_nidn: str | None = None, email: str | None = None) -> None:
    """Menambahkan dosen baru ke database."""
    with get_db_connection() as conn:
        conn.execute(
            "INSERT INTO dosen (username, nama, role, nip_nidn, email) VALUES (?, ?, ?, ?, ?)",
            (username.strip().lower(), nama.strip(), role.strip(), 
             (nip_nidn or "").strip() or None, (email or "").strip() or None)
        )
        conn.commit()


def update_dosen(username: str, nama: str, role: str, nip_nidn: str | None = None, email: str | None = None) -> None:
    """Mengupdate data dosen."""
    with get_db_connection() as conn:
        conn.execute(
            "UPDATE dosen SET nama = ?, role = ?, nip_nidn = ?, email = ? WHERE username = ?",
            (nama.strip(), role.strip(), (nip_nidn or "").strip() or None, 
             (email or "").strip() or None, username.strip().lower())
        )
        conn.commit()


def hapus_dosen(username: str) -> None:
    """Menghapus dosen dari database."""
    with get_db_connection() as conn:
        conn.execute("DELETE FROM dosen WHERE username = ?", (username.strip().lower(),))
        conn.commit()


# --- FUNGSI CRUD PENUGASAN ---

def list_penugasan(prodi_kode: str) -> list[dict]:
    """Mendapatkan semua penugasan untuk prodi tertentu."""
    with get_db_connection() as conn:
        cur = conn.execute("""
            SELECT p.*, d.nama as dosen_nama 
            FROM penugasan p
            JOIN dosen d ON p.dosen_username = d.username
            WHERE p.prodi_kode = ?
        """, (prodi_kode,))
        return [dict(row) for row in cur.fetchall()]


def list_penugasan_by_mk(prodi_kode: str, kode_mk: str) -> list[dict]:
    """Mendapatkan daftar dosen pengampu untuk suatu mata kuliah."""
    with get_db_connection() as conn:
        cur = conn.execute("""
            SELECT p.*, d.nama as dosen_nama 
            FROM penugasan p
            JOIN dosen d ON p.dosen_username = d.username
            WHERE p.prodi_kode = ? AND p.kode_mk = ?
        """, (prodi_kode, kode_mk.strip().upper()))
        return [dict(row) for row in cur.fetchall()]


def list_penugasan_by_dosen(dosen_username: str) -> list[dict]:
    """Mendapatkan daftar mata kuliah yang diampu oleh dosen tertentu."""
    with get_db_connection() as conn:
        cur = conn.execute("SELECT * FROM penugasan WHERE dosen_username = ?", (dosen_username.strip().lower(),))
        return [dict(row) for row in cur.fetchall()]


def set_penugasan_mk(prodi_kode: str, kode_mk: str, daftar_username: list[str]) -> None:
    """Mengatur daftar dosen pengampu untuk suatu mata kuliah (menimpa penugasan sebelumnya)."""
    with get_db_connection() as conn:
        # Hapus penugasan lama untuk MK ini
        conn.execute(
            "DELETE FROM penugasan WHERE prodi_kode = ? AND kode_mk = ?",
            (prodi_kode, kode_mk.strip().upper())
        )
        # Tambah penugasan baru
        for username in daftar_username:
            if username.strip():
                conn.execute(
                    "INSERT INTO penugasan (prodi_kode, kode_mk, dosen_username) VALUES (?, ?, ?)",
                    (prodi_kode, kode_mk.strip().upper(), username.strip().lower())
                )
        conn.commit()


# --- FUNGSI AI REVIEW ---

def tambah_ai_review(prodi_kode: str, kode_mk: str, score_alignment: int | None, score_bloom: int | None, detail: dict) -> None:
    """Menyimpan log hasil audit mutu AI."""
    with get_db_connection() as conn:
        now_str = datetime.now().isoformat()
        detail_json = json.dumps(detail, ensure_ascii=False)
        conn.execute("""
            INSERT INTO ai_reviews (prodi_kode, kode_mk, tanggal, score_alignment, score_bloom, detail)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (prodi_kode, kode_mk.strip().upper(), now_str, score_alignment, score_bloom, detail_json))
        conn.commit()


def get_latest_ai_review(prodi_kode: str, kode_mk: str) -> dict | None:
    """Mendapatkan hasil audit mutu AI terbaru untuk mata kuliah tertentu."""
    with get_db_connection() as conn:
        cur = conn.execute("""
            SELECT * FROM ai_reviews 
            WHERE prodi_kode = ? AND kode_mk = ? 
            ORDER BY tanggal DESC LIMIT 1
        """, (prodi_kode, kode_mk.strip().upper()))
        row = cur.fetchone()
        if row:
            d = dict(row)
            try:
                d["detail"] = json.loads(d["detail"])
            except Exception:
                d["detail"] = {}
            return d
        return None


def list_ai_reviews_summary(prodi_kode: str) -> list[dict]:
    """Mendapatkan ringkasan review AI terbaru untuk seluruh mata kuliah di suatu prodi."""
    with get_db_connection() as conn:
        # Mengambil baris terbaru untuk masing-masing kode_mk
        cur = conn.execute("""
            SELECT r.* FROM ai_reviews r
            INNER JOIN (
                SELECT kode_mk, MAX(tanggal) as max_t 
                FROM ai_reviews 
                WHERE prodi_kode = ? 
                GROUP BY kode_mk
            ) tm ON r.kode_mk = tm.kode_mk AND r.tanggal = tm.max_t
            WHERE r.prodi_kode = ?
        """, (prodi_kode, prodi_kode))
        res = []
        for row in cur.fetchall():
            d = dict(row)
            try:
                d["detail"] = json.loads(d["detail"])
            except Exception:
                d["detail"] = {}
            res.append(d)
        return res


def list_all_latest_ai_reviews(limit: int = 15) -> list[dict]:
    """Mendapatkan daftar log review AI terbaru lintas prodi."""
    with get_db_connection() as conn:
        cur = conn.execute("""
            SELECT * FROM ai_reviews 
            ORDER BY tanggal DESC LIMIT ?
        """, (limit,))
        res = []
        for row in cur.fetchall():
            d = dict(row)
            try:
                d["detail"] = json.loads(d["detail"])
            except Exception:
                d["detail"] = {}
            res.append(d)
        return res
