# Panduan Deploy Server OCR Arsip

Panduan ini untuk admin PC kantor yang memasang server OCR Arsip di satu mesin
Linux (server kantor) agar Desktop dan pengguna lain bisa memakai satu basis
data. Ini panduan **server**; aplikasi desktop tetap dipakai seperti biasa.

Status: **eksperimental, belum siap dipakai** di produksi. Fase 7–9 baru
sebagian: skrip dan konfigurasi sudah dibuat, tetapi **BELUM TERVERIFIKASI**
pada server produksi sungguhan (PostgreSQL, systemd, HTTPS, Google service
account, `pg_dump`/`pg_restore`, OCR/worker nyata). Uji cobakan dulu di server
uji. Daftar yang belum ada ada di README utama dan
`docs/fase-1-9-ringkasan-laporan.md`.

## 1. Prasyarat

- Linux (disarankan Ubuntu 22.04/24.04), Python 3.12.
- PostgreSQL 15+ di mesin yang sama.
- Nginx (atau Caddy) sebagai reverse proxy HTTPS.
- RAM minimal 4 GB; ruang disk untuk dokumen PDF.

## 2. Pasang kode dan dependensi

```bash
sudo useradd -r -m -d /opt/ocr-arsip -s /usr/sbin/nologin ocr-arsip
sudo -u ocr-arsip git clone <repo> /opt/ocr-arsip/app
cd /opt/ocr-arsip/app
sudo -u ocr-arsip python3.12 -m venv .venv
sudo -u ocr-arsip .venv/bin/pip install -r requirements-core.txt -r requirements-server.txt
```

Aplikasi desktop tidak dipasang di server, jadi `requirements-desktop.txt`
tidak diperlukan.

## 3. Siapkan PostgreSQL

```bash
sudo -u postgres psql <<'SQL'
CREATE ROLE ocr_arsip LOGIN PASSWORD '<kata-sandi-kuat>';
CREATE DATABASE ocr_arsip OWNER ocr_arsip;
REVOKE ALL ON DATABASE ocr_arsip FROM PUBLIC;
SQL
```

PostgreSQL **jangan** dibuka ke jaringan luar. Di `pg_hba.conf`, batasi ke
`127.0.0.1/32` dengan `scram-sha-256`:

```
local   all             all                                     scram-sha-256
host    ocr_arsip       ocr_arsip       127.0.0.1/32            scram-sha-256
```

## 4. Konfigurasi rahasia

Salin contoh konfigurasi lalu isi nilainya. **Jangan commit berkas ini.**

```bash
sudo cp deploy/server.env.example /etc/ocr-arsip/server.env
sudo chmod 600 /etc/ocr-arsip/server.env
sudo chown ocr-arsip /etc/ocr-arsip/server.env
sudo -u ocr-arsip /opt/ocr-arsip/app/.venv/bin/python -m server.cli create-secret-key
```

Isi `/etc/ocr-arsip/server.env`:

| Variabel | Isi |
| --- | --- |
| `OCR_ARSIP_SERVER_DATABASE_URL` | `postgresql+psycopg://ocr_arsip:<sandi>@127.0.0.1:5432/ocr_arsip` |
| `OCR_ARSIP_SERVER_SECRET_KEY` | hasil `create-secret-key` (>= 32 karakter) |
| `OCR_ARSIP_SERVER_COOKIE_SECURE` | `1` (produksi HTTPS) |
| `OCR_ARSIP_SERVER_SERVICE_ACCOUNT_FILE` | path JSON service account Google (Fase 8) |
| `OCR_ARSIP_SERVER_DOCUMENTS_DIR` | `/var/lib/ocr-arsip/documents` |

Periksa tanpa menjalankan server:

```bash
sudo -u ocr-arsip bash -c 'set -a; . /etc/ocr-arsip/server.env; set +a; /opt/ocr-arsip/app/.venv/bin/python -m server.cli check-config'
```

## 5. Admin pertama

```bash
sudo -u ocr-arsip bash -c 'set -a; . /etc/ocr-arsip/server.env; set +a; \
  /opt/ocr-arsip/app/.venv/bin/python -m server.cli create-admin \
  --email admin@kantor.id --name "Admin Kantor" --password "<sandi-panjang>"'
```

Kata sandi minimal 12 karakter (Argon2id). Perintah ini hanya dari server,
tidak tersedia lewat halaman web.

## 6. systemd

```bash
sudo cp deploy/ocr-arsip-server.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now ocr-arsip-server
sudo systemctl status ocr-arsip-server
```

Worker antrean Sekre berjalan lewat timer terpisah:

```bash
sudo cp deploy/ocr-arsip-worker.service deploy/ocr-arsip-worker.timer /etc/systemd/system/
sudo systemctl enable --now ocr-arsip-worker.timer
```

## 7. HTTPS (Nginx)

```bash
sudo cp deploy/nginx-ocr-arsip.conf /etc/nginx/sites-available/ocr-arsip
sudo ln -s /etc/nginx/sites-available/ocr-arsip /etc/nginx/sites-enabled/ocr-arsip
sudo certbot --nginx -d arsip.kantor.local   # atau sertifikat internal
sudo nginx -t && sudo systemctl reload nginx
```

Aplikasi mendengarkan hanya di `127.0.0.1:8000`, sehingga tidak bisa diakses
langsung tanpa melewati HTTPS.

## 8. Selftest

```bash
curl -fsS https://arsip.kantor.local/healthz
# {"ok":true,"service":"ocr-arsip-server"}
```

## 9. Backup, restore, update

Lihat `deploy/README.md` untuk jadwal backup, uji restore, dan prosedur update.

## Catatan keamanan

- Jangan pernah menaruh kata sandi/kunci di argumen baris perintah yang
  terlihat di `ps`; pakai berkas env 600.
- Simpan JSON service account di luar folder aplikasi dan web root, dengan
  izin 600 milik `ocr-arsip`.
- PostgreSQL hanya `127.0.0.1`; jangan buka port 5432 ke LAN.
- Log tidak memuat kata sandi; pesan galat service account hanya nama berkas
  dan `client_email`.
