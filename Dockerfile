FROM python:3.11-slim

WORKDIR /app

# Tanpa ini, print() ke stdout diblok-buffer karena bukan TTY, sehingga
# password admin awal dari auth.pastikan_admin_awal() tidak pernah muncul
# di `docker logs` dan akun jadi tak bisa diakses.
ENV PYTHONUNBUFFERED=1

# Install system dependencies if needed
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application files
COPY . .

# Ensure data and out directories exist
RUN mkdir -p data out

EXPOSE 5000

# Dilayani gunicorn, bukan server dev Werkzeug (yang mengaktifkan debugger).
# --preload: init_db() dan sync_dosen_from_yaml() jalan sekali di master.
# --timeout 180: panggilan AI di ai_provider.py memakai timeout 120 detik.
CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:${FLASK_PORT:-5000} --workers 2 --threads 4 --timeout 180 --preload --access-logfile - webapp:app"]
