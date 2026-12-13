# Notification API + Web Admin (Python Flask + MySQL)

Backend untuk **Materi 8 (API Fundamental)** dan **Materi 9 (Flutter + API)**.
Satu aplikasi Flask yang melayani dua client:

```
 Web Admin (browser) ──fetch + X-API-Key──────────┐
                                                  ▼
                                         Flask  /api/...  ──► MySQL (campus_notification)
                                                  ▲       └─► FCM ──► HP
 Aplikasi Flutter ──http + Bearer Firebase ID token┘
```

## Struktur

```
notification_api/
├── app.py              ← titik masuk: daftar blueprint, error handler JSON
├── config.py           ← membaca .env
├── db.py               ← koneksi MySQL (PyMySQL) + query_all / query_one / execute
├── auth.py             ← @require_api_key (web admin) & @require_firebase_user (Flutter)
├── fcm.py              ← kirim ke FCM HTTP v1 (service account)
├── responses.py        ← format JSON seragam {success, message, data}
├── routes/
│   ├── admin_api.py    ← /api/users, /api/devices, /api/notifications, /api/stats
│   ├── mobile_api.py   ← /api/me/...  (profil, device, kotak masuk)
│   └── web.py          ← halaman HTML web admin
├── templates/          ← send, users, devices, history (data diambil via fetch)
├── static/api.js       ← fungsi api() untuk memanggil API dari browser
├── schema.sql          ← struktur database
├── seed.sql            ← data contoh (opsional)
├── Dockerfile, docker-compose.yml  ← alternatif menjalankan dengan Docker
└── API_Postman_Collection.json
```

## Menjalankan

1. **MySQL**: buka Laragon → *Start All*. Import `schema.sql`, lalu `seed.sql` (opsional),
   lewat HeidiSQL/phpMyAdmin, atau:
   ```bash
   mysql -u root < schema.sql
   mysql -u root < seed.sql
   ```
2. **Konfigurasi**: salin `.env.example` menjadi `.env`, lalu isi `ADMIN_API_KEY`.

   Di Linux dengan MariaDB yang memakai autentikasi `auth_socket`, siapkan
   database dan user khusus lebih dulu:
   ```bash
   sudo mariadb < schema.sql
   sudo mariadb -e "CREATE USER IF NOT EXISTS 'notif'@'localhost' IDENTIFIED BY 'notif123'; \
     GRANT ALL PRIVILEGES ON campus_notification.* TO 'notif'@'localhost'; FLUSH PRIVILEGES;"
   ```
   Lalu isi `.env` dengan `DB_USER=notif` dan `DB_PASSWORD=notif123`
   (ganti password sesuai keinginan).
3. **Service account**: memakai `../notification_sender/service-account.json` (materi 7) secara otomatis,
   atau taruh `service-account.json` di folder ini.
4. **Install & jalankan**:
   ```bash
   cd notification_api
   python -m venv venv
   venv\Scripts\activate          # Windows  (Linux/macOS: source venv/bin/activate)
   pip install -r requirements.txt
   python app.py
   ```
   Di Linux/macOS, perintah venv-nya:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   python app.py
   ```
5. Buka http://localhost:5000, isi **API Key** di kanan atas, lalu klik **Simpan**.

Saat start, terminal mencetak alamat untuk emulator (`10.0.2.2`) dan untuk HP fisik (IP WiFi laptop).

## Alternatif: Docker Compose (tanpa Laragon & venv)

Cukup **Docker Desktop**. MySQL, API, dan web admin berjalan dalam container.

```bash
cd notification_api
copy .env.example .env          # Linux/macOS: cp .env.example .env  → isi ADMIN_API_KEY
docker compose up --build       # Ctrl+C untuk berhenti
```

| Service | Isi | Dari laptop |
|---|---|---|
| `db`  | MySQL 8.4. `schema.sql` + `seed.sql` di-import **otomatis** saat pertama kali | `127.0.0.1:3307`, user `root`, password `MYSQL_ROOT_PASSWORD` (default `rahasia`) |
| `api` | Flask `app.py` (API + web admin) | http://localhost:5000, emulator `http://10.0.2.2:5000/api` |

- Folder ini di-mount ke container, jadi perubahan file `.py`/`html`/`js` langsung terpakai (Flask auto-restart).
- `service-account.json` diberikan sebagai *Docker secret* (default `../notification_sender/service-account.json`, ubah lewat `SERVICE_ACCOUNT_PATH`), jadi tidak ikut masuk image. `.env` juga tidak ikut masuk image.
- Port 3307 dipakai agar tidak bentrok dengan MySQL Laragon. Matikan `python app.py` lokal dulu karena sama-sama memakai port 5000.

| Perintah | Fungsi |
|---|---|
| `docker compose up -d --build` | Jalankan di background |
| `docker compose logs -f api` | Lihat log Flask |
| `docker compose down` | Hentikan (data MySQL tetap ada) |
| `docker compose down -v` | Hentikan + **hapus data**. Saat `up` berikutnya, `schema.sql`/`seed.sql` di-import ulang |
| `docker compose exec db mysql -uroot -prahasia campus_notification` | Masuk ke console MySQL |

## Endpoint

| Untuk | Header | Endpoint |
|---|---|---|
| Umum | – | `GET /api/health`, `GET /api/prodi-list` |
| Web admin | `X-API-Key` | `GET /api/stats`, `GET/PUT/DELETE /api/users[/<id>]`, `GET /api/prodi`, `GET/DELETE /api/devices[/<id>]`, `GET/POST /api/notifications`, `GET /api/notifications/<id>`, `GET /api/users/<id>/notifications` |
| Aplikasi | `Authorization: Bearer <Firebase ID token>` | `POST /api/me/login`, `GET/PUT /api/me`, `POST/DELETE /api/me/devices`, `GET /api/me/notifications`, `PATCH /api/me/notifications/<id>/read`, `PATCH /api/me/notifications/read-all`, `DELETE /api/me/notifications/<id>` |

Rincian tiap endpoint ada di docstring `routes/admin_api.py` dan `routes/mobile_api.py`,
dan contoh request ada di `API_Postman_Collection.json`.

> ⚠️ `.env` dan `service-account.json` berisi rahasia. Keduanya sudah ada di `.gitignore`, jadi jangan dibagikan.

## Latihan §7

- **7a — Filter angkatan:** halaman Data User memiliki pilihan angkatan. Pilihan tersebut dikirim sebagai query `GET /api/users?angkatan=2022`.
- **7b — Kirim per prodi:** `POST /api/notifications` menerima `target_type: "prodi"` dan field `prodi`. Web admin menyediakan pilihan prodi pada halaman Kirim Notifikasi dan menampilkan target prodi pada Riwayat.
- **7c — Kotak masuk user:** `GET /api/users/<id>/notifications` mengembalikan riwayat notifikasi milik user. Hasilnya ditampilkan pada form Ubah User di halaman Data User.

## Latihan §9

- **Hapus notifikasi dari aplikasi:** `DELETE /api/me/notifications/<id>` menghapus satu baris `notification_recipients` milik user yang login. Notifikasi user lain tidak ikut terhapus.
- **Daftar prodi untuk dropdown:** `GET /api/prodi-list` mengembalikan daftar prodi tetap tanpa autentikasi. Aplikasi memakainya untuk dropdown di halaman Profil.

## Kirim ke beberapa device

Selain `user`, `all`, `topic`, dan `prodi`, `POST /api/notifications` menerima
`target_type: "devices"`. Backend mengambil FCM token langsung dari tabel
`devices`, jadi token tidak perlu ditempel di browser.

```json
{
  "target_type": "devices",
  "device_ids": [1, 2, 3],
  "title": "Halo 3 emulator",
  "body": "Notifikasi ini dikirim ke device yang dipilih.",
  "data": { "kategori": "pengumuman" }
}
```

- `device_ids` wajib berisi minimal satu ID dari `GET /api/devices`.
- Satu user boleh punya beberapa device. Kotak masuk tetap satu baris per user,
  sedangkan push dikirim ke setiap device yang dipilih.
- Respons menambahkan `device_count` (jumlah device tujuan) di samping
  `recipient_count` (jumlah user penerima).
- Device dengan token mati dihapus otomatis, sama seperti mode lain.

Database lama perlu disesuaikan sebelum memakai target prodi atau beberapa device:

```sql
ALTER TABLE notifications
MODIFY target_type ENUM('user', 'all', 'topic', 'prodi', 'devices') NOT NULL;
```

## Pengujian

| No | Pengujian | Hasil yang diharapkan | Status |
|---|---|---|---|
| 1 | Buka Data User, pilih angkatan 2022 | Hanya Andi Wijaya dan Rina Lestari yang tampil | Belum dites |
| 2 | Kirim notifikasi ke prodi Sistem Informasi | `recipient_count` bernilai 2 | Belum dites |
| 3 | Kirim notifikasi tanpa field `prodi` | API mengembalikan status 422 | Belum dites |
| 4 | Buka `GET /api/users/<id>/notifications` | Riwayat notifikasi user tampil | Belum dites |
| 5 | Buka form Ubah User | Kotak masuk user tampil di form | Belum dites |
| 6 | Kirim ke 3 device terpilih | `device_count` 3, `sent_count` 3, `failed_count` 0 | Lulus (13 Des 2026, notifikasi id 6) |
| 7 | Kirim `target_type: "devices"` tanpa `device_ids` | API mengembalikan status 422 | Lulus |
| 8 | Kirim ke `device_ids` yang tidak ada | API mengembalikan status 404 | Lulus |

Hasil pengujian aplikasi + screenshot ada di repo `mobile8`:
<https://github.com/Rafreaks06/mobile8/blob/Tugas/docs/pengujian/PENGUJIAN-MULTI-DEVICE.md>
