# Panduan Setup Server & GitHub CI/CD

## Arsitektur Deploy

```
GitHub Repository
       │
       ├─ push ke main    ──► GitHub Actions ──► SSH ──► Production (rps.isusay.my.id:5000)
       │
       └─ push ke develop ──► GitHub Actions ──► SSH ──► Staging (dev-rps.isusay.my.id:5001)
```

---

## Langkah 1 — Push ke GitHub

```bash
# Buat repository baru di GitHub (mis. https://github.com/isusay/rps-generator)
# Kemudian sambungkan local repo ke GitHub:

git remote add origin https://github.com/NAMA_USER/NAMA_REPO.git

# Push branch main
git push -u origin main

# Push branch develop
git checkout develop
git push -u origin develop
```

---

## Langkah 2A — Jalankan Lokal di Windows (Docker Desktop)

> Gunakan ini untuk pengembangan di laptop/PC Windows sebelum deploy ke server.

**Prasyarat**: Docker Desktop sudah terinstall dan berjalan.

### Jalankan Production (port 5000)

```powershell
# Dari folder project
cd D:\project\obe_generator_v2\rps-generator

# Salin .env.example menjadi .env dan isi API key
copy .env.example .env

# Jalankan container production
docker compose -f docker-compose.yml -f docker-compose.production.yml up -d --build

# Akses di browser: http://localhost:5000
```

### Jalankan Staging (port 5001) — Secara Bersamaan

```powershell
# Jalankan container staging di port 5001 (bisa jalan bersamaan dengan production)
docker compose -f docker-compose.yml -f docker-compose.staging.yml up -d --build

# Akses di browser: http://localhost:5001
```

### Perintah Berguna

```powershell
# Lihat status container yang berjalan
docker ps

# Lihat log realtime
docker logs rps-generator-production -f
docker logs rps-generator-staging -f

# Stop semua container
docker compose -f docker-compose.yml -f docker-compose.production.yml down
docker compose -f docker-compose.yml -f docker-compose.staging.yml down

# Rebuild setelah ada perubahan kode
docker compose -f docker-compose.yml -f docker-compose.production.yml up -d --build
```

> **Catatan**: Data production tersimpan di folder `data/` dan staging di `data-staging/` —
> keduanya terpisah sehingga tidak saling mengganggu.

---

## Langkah 2B — Setup Server VPS/Linux (untuk Deploy ke Internet)

Lakukan ini di **setiap server** (production & staging, bisa server yang sama):

```bash
# 1. Install Docker & Docker Compose (jika belum ada)
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER

# 2. Clone repository ke server
# Production:
git clone https://github.com/NAMA_USER/NAMA_REPO.git /opt/rps-generator
cd /opt/rps-generator
git checkout main

# Staging (bisa di folder berbeda di server yang sama):
git clone https://github.com/NAMA_USER/NAMA_REPO.git /opt/rps-generator-staging
cd /opt/rps-generator-staging
git checkout develop

# 3. Buat file .env di setiap folder dari template
cp .env.example .env
nano .env  # Isi API key dan konfigurasi

# 4. Jalankan pertama kali secara manual
# Production:
cd /opt/rps-generator
docker compose -f docker-compose.yml -f docker-compose.production.yml up -d --build

# Staging:
cd /opt/rps-generator-staging
docker compose -f docker-compose.yml -f docker-compose.staging.yml up -d --build
```

---

## Langkah 3 — Generate SSH Key untuk GitHub Actions

```bash
# Buat SSH key khusus untuk GitHub Actions (di laptop/PC Anda)
ssh-keygen -t ed25519 -C "github-actions-deploy" -f ~/.ssh/github_actions_deploy

# Salin PUBLIC key ke server (agar GitHub Actions bisa SSH ke server)
# Untuk production:
ssh-copy-id -i ~/.ssh/github_actions_deploy.pub user@production-server

# Untuk staging (jika server berbeda):
ssh-copy-id -i ~/.ssh/github_actions_deploy.pub user@staging-server
```

---

## Langkah 4 — Setup GitHub Secrets

Buka repository GitHub → **Settings** → **Secrets and variables** → **Actions**

Tambahkan secrets berikut:

| Nama Secret | Nilai | Keterangan |
|---|---|---|
| `SSH_PRIVATE_KEY` | Isi dari `cat ~/.ssh/github_actions_deploy` | Private key (bukan public!) |
| `PRODUCTION_HOST` | mis. `103.x.x.x` atau `rps.isusay.my.id` | IP/hostname server produksi |
| `PRODUCTION_USER` | mis. `ubuntu` atau `root` | Username SSH produksi |
| `PRODUCTION_PATH` | mis. `/opt/rps-generator` | Folder deploy di server produksi |
| `STAGING_HOST` | IP/hostname server staging | Bisa sama dengan produksi |
| `STAGING_USER` | Username SSH staging | |
| `STAGING_PATH` | mis. `/opt/rps-generator-staging` | Folder deploy di server staging |

---

## Langkah 5 — Setup Nginx Reverse Proxy (Opsional tapi Dianjurkan)

Agar `rps.isusay.my.id` dan `dev-rps.isusay.my.id` berfungsi tanpa nomor port:

```nginx
# /etc/nginx/sites-available/rps-production
server {
    listen 80;
    server_name rps.isusay.my.id;

    location / {
        proxy_pass http://localhost:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}

# /etc/nginx/sites-available/rps-staging
server {
    listen 80;
    server_name dev-rps.isusay.my.id;

    location / {
        proxy_pass http://localhost:5001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

```bash
# Aktifkan konfigurasi Nginx
sudo ln -s /etc/nginx/sites-available/rps-production /etc/nginx/sites-enabled/
sudo ln -s /etc/nginx/sites-available/rps-staging /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx

# SSL dengan Certbot (HTTPS)
sudo certbot --nginx -d rps.isusay.my.id -d dev-rps.isusay.my.id
```

---

## Alur Kerja Pengembangan Sehari-hari

```bash
# 1. Selalu bekerja di branch develop (atau feature branch)
git checkout develop

# 2. Buat feature branch untuk fitur baru
git checkout -b feature/nama-fitur

# 3. Kerjakan fitur, commit, push
git add .
git commit -m "feat: deskripsi fitur"
git push origin feature/nama-fitur

# 4. Merge ke develop (via Pull Request atau langsung)
git checkout develop
git merge feature/nama-fitur
git push origin develop
# ➡️ GitHub Actions otomatis deploy ke STAGING

# 5. Setelah tes di staging OK, merge develop ke main
git checkout main
git merge develop
git push origin main
# ➡️ GitHub Actions otomatis deploy ke PRODUCTION
```

---

## Struktur Direktori di Server

```
/opt/rps-generator/          ← PRODUCTION (branch: main)
├── data/                    ← data produksi (di-mount Docker volume)
├── out/                     ← output dokumen produksi
├── .env                     ← konfigurasi produksi (TIDAK di git)
└── ...

/opt/rps-generator-staging/  ← STAGING (branch: develop)
├── data-staging/            ← data dummy/testing
├── out-staging/             ← output dokumen staging
├── .env                     ← konfigurasi staging (TIDAK di git)
└── ...
```

---

## Deploy Staging ke Server aaPanel di LAN (10.60.0.181)

Lingkungan uji internal. Production `rps.isusay.my.id` tidak tersentuh.

**Kondisi server (hasil pemeriksaan):** SSH port 22 terbuka, port 80 terbuka,
443 tertutup (belum HTTPS), port 5001 bebas. IP publik `103.169.232.19` tidak
menjawab dari dalam LAN, jadi **GitHub Actions tidak bisa SSH ke server ini** —
deploy dilakukan manual dari laptop. Alur CI/CD lama tetap berlaku untuk
production yang sekarang.

### Langkah A — Di laptop: push perubahan lebih dulu

Server meng-clone dari GitHub, jadi apa pun yang belum di-push tidak akan ikut.

```bash
git add .dockerignore .gitignore Dockerfile webapp.py ai_provider.py .env.example
git commit -m "fix: gunicorn di container, tutup open redirect, cegah rahasia masuk image"
git add data/
git commit -m "data: pembaruan RPS dan matriks"
git push origin develop
```

### Langkah B — Di server: clone dan siapkan data

Proyek diletakkan di `/www/dk_project/`, direktori tempat aaPanel menyimpan
proyek Docker-nya, supaya panel ikut mengenali. Tidak perlu mengunggah lewat
file manager — repo ini publik, jadi `git clone` di server lebih cepat dan
update berikutnya cukup `git pull`.

Compose dijalankan lewat CLI, bukan lewat UI Docker Compose aaPanel. Alasannya:
setup ini memakai dua berkas (base + override staging), sedangkan UI panel
mengharapkan satu berkas. Container tetap muncul di tab **Container** karena
panel membaca daemon Docker yang sama.

> **Jangan** menempelkan hasil `docker compose config` ke UI panel atau ke mana
> pun. Perintah itu me-resolve `env_file: .env` menjadi blok `environment:`
> berisi API key dalam teks polos.

```bash
ssh <user>@10.60.0.181

sudo mkdir -p /www/dk_project/rps-generator-staging
sudo chown "$USER" /www/dk_project/rps-generator-staging
git clone -b develop https://github.com/isusay/obe_gen.git /www/dk_project/rps-generator-staging
cd /www/dk_project/rps-generator-staging

# Compose staging memakai volume terpisah. Isi dari data yang ada di repo.
cp -r data data-staging
mkdir -p out-staging
```

`users.yaml`, `.secret_key`, dan `prodi_management.db` sengaja tidak ada di repo.
Ketiganya dibuat otomatis saat container pertama kali jalan, termasuk satu akun
admin dengan password acak yang dicetak ke log (lihat Langkah D).

### Langkah C — Buat .env

```bash
cp .env.example .env
nano .env
```

Isi `RPS_AI_PROVIDER`, `RPS_AI_API_KEY`, `RPS_AI_MODEL`, `RPS_AI_BASE_URL`
sesuai provider. Biarkan `SESSION_COOKIE_SECURE=0` selama server masih HTTP —
kalau diisi `1` tanpa HTTPS, login tidak akan pernah berhasil.

### Langkah D — Build dan jalankan

```bash
docker compose -f docker-compose.yml -f docker-compose.staging.yml up -d --build

# Ambil password admin awal (hanya muncul saat pertama kali jalan)
docker compose -f docker-compose.yml -f docker-compose.staging.yml logs | grep -A3 "Akun admin awal"
```

### Kalau password admin awal terlanjur hilang

Akun `admin` tetap ada di `data-staging/users.yaml`, hanya passwordnya yang
tidak terbaca. Set ulang dari dalam container:

```bash
docker compose -f docker-compose.yml -f docker-compose.staging.yml   exec app python -c "import auth; auth.set_password('admin', 'GantiPasswordIni')"
```

Langsung login dengan password itu, lalu ubah lewat menu **Akun**.

### Langkah E — Buka port di firewall aaPanel

Panel aaPanel → **Security** → tambahkan port **5001** (TCP). Tanpa ini
container jalan tapi tidak bisa diakses dari luar server.

### Langkah F — Verifikasi

```bash
# Harus "Server: gunicorn", bukan Werkzeug
curl -sI http://10.60.0.181:5001/ | head -3

# Harus 404. Kalau 200, berarti masih memakai image lama yang debug-nya aktif.
curl -s -o /dev/null -w "%{http_code}\n" http://10.60.0.181:5001/console
```

Container akan muncul di halaman **Docker → Container** pada aaPanel.

### Memperbarui setelah ada perubahan kode

```bash
cd /www/dk_project/rps-generator-staging
git pull origin develop
docker compose -f docker-compose.yml -f docker-compose.staging.yml up -d --build
```

`data-staging/` dan `out-staging/` tidak ikut ter-overwrite oleh `git pull`,
jadi data uji tetap aman.

### Catatan

- `FLASK_ENV=development` pada `docker-compose.staging.yml` kini tidak
  berpengaruh apa-apa: container dilayani gunicorn, dan nilai itu hanya dibaca
  oleh blok `__main__` di `webapp.py` yang tidak pernah dieksekusi gunicorn.
  Debugger memang sengaja dimatikan di semua lingkungan ter-deploy.
- Pengembangan sehari-hari tetap di laptop dengan
  `flask --app webapp run --host 127.0.0.1 --port 5001 --debug`.

### Langkah G — Akses lewat domain rps-dev.uby.ac.id (HTTPS)

Penamaan: `rps-dev.uby.ac.id` untuk staging ini, `rps.uby.ac.id` dicadangkan
untuk production RPS nanti. Jangan pakai `fti.uby.ac.id` — itu Proxmox
(`pve-api-daemon` di port 8006), dan aaPanel ini adalah VM di dalamnya.

**Port tidak bisa dipakai di URL.** Cloudflare proxy hanya melayani HTTPS pada
443, 2053, 2083, 2087, 2096, dan 8443. Port 5001 timeout. Jadi aplikasi diakses
tanpa port, lewat reverse proxy.

#### 1. DNS di Cloudflare

Zona `uby.ac.id` ada di Cloudflare (`jill`/`leif.ns.cloudflare.com`). Tambah
record:

| Type | Name | Target | Proxy |
|---|---|---|---|
| CNAME | `rps-dev` | `hostfti.uby.ac.id` | Proxied (oranye) |

CNAME ke `hostfti` dipilih supaya mewarisi jalur origin yang sudah terbukti
jalan, tanpa perlu tahu IP origin-nya. Mode SSL zona sudah berlaku otomatis.

#### 2. Site + reverse proxy di aaPanel

Website → Add site `rps-dev.uby.ac.id` → **Reverse proxy**:

- Target URL: `http://127.0.0.1:5001`
- Send Domain: `rps-dev.uby.ac.id`

Pastikan konfigurasi Nginx memuat header berikut dan **timeout yang dinaikkan**:

```nginx
proxy_set_header Host              $host;
proxy_set_header X-Real-IP         $remote_addr;
proxy_set_header X-Forwarded-For   $proxy_add_x_forwarded_for;
proxy_set_header X-Forwarded-Proto $scheme;

# Panggilan AI di ai_provider.py memakai timeout 120 detik, sedangkan default
# Nginx cuma 60 detik -> fitur AI gagal 504 tanpa baris ini.
proxy_read_timeout    180s;
proxy_connect_timeout 60s;
proxy_send_timeout    180s;
```

#### 3. Aktifkan cookie Secure

Baru setelah HTTPS benar-benar jalan:

```bash
cd /www/dk_project/rps-generator-staging
sed -i 's/^SESSION_COOKIE_SECURE=0/SESSION_COOKIE_SECURE=1/' .env
docker compose -f docker-compose.yml -f docker-compose.staging.yml up -d --force-recreate
```

#### Wajib dilakukan karena aplikasi kini publik

1. **Ganti password akun `admin`** lewat menu Akun. Password bawaan hasil
   generate otomatis tercetak di `docker logs` dan tidak boleh dipakai di
   layanan yang terbuka ke internet.
2. **Pasang rate limit di Cloudflare** untuk `/login`. Aplikasi belum punya
   pembatasan percobaan login maupun penguncian akun, jadi brute force tidak
   tertahan apa pun di sisi aplikasi. Rule Cloudflare menutup ini tanpa perlu
   ubah kode.
3. **CSRF belum terpasang.** Semua POST — hapus RPS, reset password pengguna,
   ganti password — belum bertoken. Cookie `SameSite=Lax` menutup sebagian
   besar kasus, tapi ini jadi jauh lebih mendesak sekarang.

#### Batas 100 detik Cloudflare

Paket gratis memutus koneksi ke origin setelah 100 detik (error 524), sedangkan
panggilan AI bisa sampai 120 detik. Generate materi atau audit AI yang berat
berpotensi gagal lewat domain walau sukses lewat `http://10.60.0.181:5001`.
Kalau mengganggu, turunkan `timeout=120` di `ai_provider.py` ke sekitar 90
detik, atau kerjakan tugas AI berat lewat alamat LAN/Tailnet
(`http://100.77.26.99:5001`).
