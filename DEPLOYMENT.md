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
