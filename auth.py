"""
Manajemen pengguna (admin & dosen) untuk webapp.py.
====================================================
Data pengguna disimpan di data/users.yaml. Password disimpan sebagai hash
(werkzeug), tidak pernah plaintext.
"""
from __future__ import annotations

import secrets
import string
from pathlib import Path

import yaml
from werkzeug.security import check_password_hash, generate_password_hash

BASE = Path(__file__).resolve().parent
BERKAS_PENGGUNA = BASE / "data" / "users.yaml"

PERAN = ("admin", "dosen")


class AuthError(Exception):
    pass


def _acak_password(panjang: int = 10) -> str:
    abjad = string.ascii_letters + string.digits
    return "".join(secrets.choice(abjad) for _ in range(panjang))


def muat_pengguna() -> list[dict]:
    if not BERKAS_PENGGUNA.exists():
        return []
    return yaml.safe_load(BERKAS_PENGGUNA.read_text(encoding="utf8")) or []


def simpan_pengguna(daftar: list[dict]) -> None:
    BERKAS_PENGGUNA.parent.mkdir(parents=True, exist_ok=True)
    BERKAS_PENGGUNA.write_text(
        yaml.safe_dump(daftar, allow_unicode=True, sort_keys=False), encoding="utf8")


def cari_pengguna(username: str) -> dict | None:
    username = (username or "").strip().lower()
    for u in muat_pengguna():
        if u["username"] == username:
            return u
    return None


def verifikasi_login(username: str, password: str) -> dict | None:
    u = cari_pengguna(username)
    if u and check_password_hash(u["password_hash"], password):
        return u
    return None


def buat_pengguna(username: str, nama: str, role: str, password: str | None = None) -> tuple[dict, str]:
    """Tambah pengguna baru. Password dibuat acak kalau tidak diisi. Kembalikan (pengguna, password_polos)."""
    username = username.strip().lower()
    if not username or not nama.strip():
        raise AuthError("Username dan nama wajib diisi.")
    if role not in PERAN:
        raise AuthError(f"Peran tidak dikenal: {role}")
    if cari_pengguna(username):
        raise AuthError(f"Username '{username}' sudah dipakai.")

    password = password or _acak_password()
    daftar = muat_pengguna()
    u = {"username": username, "nama": nama.strip(), "role": role,
         "password_hash": generate_password_hash(password)}
    daftar.append(u)
    simpan_pengguna(daftar)
    return u, password


def set_password(username: str, password_baru: str) -> None:
    daftar = muat_pengguna()
    for u in daftar:
        if u["username"] == username.strip().lower():
            u["password_hash"] = generate_password_hash(password_baru)
            simpan_pengguna(daftar)
            return
    raise AuthError(f"Pengguna '{username}' tidak ditemukan.")


def reset_password(username: str) -> str:
    """Set password baru acak, kembalikan password polosnya untuk ditunjukkan ke admin."""
    password_baru = _acak_password()
    set_password(username, password_baru)
    return password_baru


def hapus_pengguna(username: str) -> None:
    daftar = [u for u in muat_pengguna() if u["username"] != username.strip().lower()]
    simpan_pengguna(daftar)


def pastikan_admin_awal() -> str | None:
    """Kalau belum ada pengguna sama sekali, buat 1 akun admin awal.
    Kembalikan password polosnya (untuk dicetak ke konsol), atau None kalau sudah ada pengguna."""
    if muat_pengguna():
        return None
    _, password = buat_pengguna("admin", "Administrator", "admin")
    return password
