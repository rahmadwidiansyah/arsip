# Deploy: backup, restore, update

Ringkasan operasional server. Pemasangan awal ada di
[`PANDUAN-DEPLOY.md`](./PANDUAN-DEPLOY.md).

## Backup

Backup terdiri dari dua bagian:

1. `ocr-arsip-db-<stamp>.dump` — dump PostgreSQL format custom (`pg_dump`).
2. `ocr-arsip-docs-<stamp>.tar.gz` — arsip folder dokumen.

```bash
sudo -u ocr-arsip bash -c 'set -a; . /etc/ocr-arsip/server.env; set +a; \
  /opt/ocr-arsip/app/.venv/bin/python -m server.backup backup \
  --out /var/lib/ocr-arsip/backup'
```

Keluaran JSON memuat `database`, `documents`, dan ukuran berkas. Timer
`ocr-arsip-backup.timer` menjalankan ini tiap hari 02:30 dan menyimpan 14 set
terakhir (`prune --keep 14`).

Kata sandi PostgreSQL tidak pernah masuk ke argumen `pg_dump`; hanya
`PGPASSWORD` di lingkungan proses anak.

## Uji restore berkala (wajib)

Restore **jangan** diuji di database produksi. Buat database uji:

```bash
sudo -u postgres psql <<'SQL'
CREATE DATABASE ocr_arsip_restore OWNER ocr_arsip;
SQL

sudo -u ocr-arsip bash -c 'set -a; . /etc/ocr-arsip/server.env; set +a; \
  OCR_ARSIP_SERVER_DATABASE_URL="${OCR_ARSIP_SERVER_DATABASE_URL/ocr_arsip/ocr_arsip_restore}" \
  /opt/ocr-arsip/app/.venv/bin/python -m server.backup restore \
  --stamp 20260101T023000Z --dir /var/lib/ocr-arsip/backup \
  --docs /tmp/uji-restore-docs'
```

Periksa:

```bash
sudo -u postgres psql -d ocr_arsip_restore -c 'SELECT count(*) FROM users;'
sudo -u postgres psql -d ocr_arsip_restore -c 'SELECT count(*) FROM sekre_jobs;'
ls /tmp/uji-restore-docs/documents | head
```

Bila jumlahnya sesuai data produksi dan dokumen terbuka, backup dinyatakan
sah. Catat tanggal uji di buku operasional kantor.

Restore ke database produksi (hanya saat pemulihan darurat):

```bash
sudo systemctl stop ocr-arsip-server ocr-arsip-worker.timer
# backup dulu kondisi sekarang sebelum menimpa
sudo -u ocr-arsip bash -c 'set -a; . /etc/ocr-arsip/server.env; set +a; \
  /opt/ocr-arsip/app/.venv/bin/python -m server.backup backup --out /var/lib/ocr-arsip/backup-sebelum-restore'
sudo -u ocr-arsip bash -c 'set -a; . /etc/ocr-arsip/server.env; set +a; \
  /opt/ocr-arsip/app/.venv/bin/python -m server.backup restore \
  --stamp <stamp> --dir /var/lib/ocr-arsip/backup --docs /var/lib/ocr-arsip/documents'
sudo systemctl start ocr-arsip-server ocr-arsip-worker.timer
```

## Update rilis

```bash
sudo systemctl stop ocr-arsip-server ocr-arsip-worker.timer
sudo -u ocr-arsip bash -c 'cd /opt/ocr-arsip/app && git fetch --tags && git checkout <tag>'
sudo -u ocr-arsip /opt/ocr-arsip/app/.venv/bin/pip install -r requirements-core.txt -r requirements-server.txt
sudo -u ocr-arsip bash -c 'set -a; . /etc/ocr-arsip/server.env; set +a; \
  /opt/ocr-arsip/app/.venv/bin/python -m server.cli check-config'
sudo systemctl start ocr-arsip-server ocr-arsip-worker.timer
curl -fsS https://arsip.kantor.local/healthz
```

Migrasi skema berjalan otomatis saat server mulai (tabel
`schema_migrations`), jadi tidak ada perintah migrasi manual. Tetap lakukan
backup sebelum update.

## Pemulihan cepat

| Gejala | Tindakan |
| --- | --- |
| `/healthz` gagal | `journalctl -u ocr-arsip-server -n 100` |
| Login selalu gagal | cek `login_attempts` (rate-limit 5/15 menit) dan `users.is_active` |
| Job tertahan `queued` | `systemctl status ocr-arsip-worker.timer`, lalu `python -m server.cli process-jobs --limit 5` manual |
| Sync Sheets gagal | `sekre_jobs.sheets_error`; periksa JSON service account dan izin share spreadsheet ke `client_email` |
| Dokumen hilang | restore arsip dokumen, lalu periksa `sekre_jobs.stored_name` |

Status: server **eksperimental, belum siap dipakai** untuk produksi
(Fase 7–9 sebagian). Skrip backup/restore diuji dengan `pg_dump`/`pg_restore`
palsu. **BELUM TERVERIFIKASI** pada PostgreSQL, systemd/nginx/HTTPS, dan
Google Sheets sungguhan; uji restore pertama adalah tanggung jawab operator.
Daftar yang belum ada ada di README utama dan
`docs/fase-1-9-ringkasan-laporan.md`.
