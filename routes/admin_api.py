"""API untuk WEB ADMIN (juga bisa dicoba dari Postman).

Semua endpoint di sini wajib header:  X-API-Key: <ADMIN_API_KEY dari .env>

| Method | Endpoint                    | Fungsi                                      |
|--------|-----------------------------|---------------------------------------------|
| GET    | /api/stats                  | ringkasan jumlah data                       |
| GET    | /api/users                  | daftar user (?search=&prodi=&role=&angkatan=)|
| GET    | /api/users/<id>             | detail user + device + statistik            |
| GET    | /api/users/<id>/notifications | kotak masuk user + status baca          |
| PUT    | /api/users/<id>             | ubah data user (termasuk role & is_active)  |
| DELETE | /api/users/<id>             | hapus user                                  |
| GET    | /api/prodi                  | daftar prodi yang ada (untuk dropdown)      |
| GET    | /api/devices                | daftar device + pemiliknya                  |
| DELETE | /api/devices/<id>           | hapus device                                |
| GET    | /api/notifications          | riwayat notifikasi + jumlah sudah dibaca    |
| GET    | /api/notifications/<id>     | detail + daftar penerima & status baca      |
| POST   | /api/notifications          | KIRIM notifikasi (FCM) + simpan ke database |
"""
import json

from flask import Blueprint, request
from pymysql.err import IntegrityError

import fcm
from auth import require_api_key
from db import execute, query_all, query_one
from responses import error, ok
from routes.helpers import USER_FIELDS, build_update, clean_notification, clean_user, validate_profile

bp = Blueprint("admin_api", __name__, url_prefix="/api")


@bp.before_request
@require_api_key
def _check_api_key():
    """Dijalankan sebelum SETIAP endpoint di blueprint ini.
    Jika API key salah, respons 401 langsung dikembalikan."""
    return None


# ----------------------------------------------------------------- STATS
@bp.get("/stats")
def stats():
    row = query_one(
        "SELECT "
        " (SELECT COUNT(*) FROM users) AS users, "
        " (SELECT COUNT(*) FROM devices) AS devices, "
        " (SELECT COUNT(*) FROM notifications) AS notifications, "
        " (SELECT COUNT(*) FROM notification_recipients WHERE is_read = 0) AS unread"
    )
    return ok(row)


# ----------------------------------------------------------------- USERS
@bp.get("/users")
def list_users():
    """Contoh query parameter:
    /api/users?search=budi
    /api/users?prodi=Teknik%20Informatika&angkatan=2023&role=mahasiswa
    """
    where, params = ["1=1"], []
    search = request.args.get("search", "").strip()
    if search:
        where.append("(u.name LIKE %s OR u.email LIKE %s OR u.nim LIKE %s)")
        params += [f"%{search}%"] * 3
    for field in ("prodi", "role", "angkatan"):
        value = request.args.get(field, "").strip()
        if value:
            where.append(f"u.{field} = %s")
            params.append(value)

    rows = query_all(
        f"SELECT {', '.join('u.' + f.strip() for f in USER_FIELDS.split(','))}, "
        "COUNT(d.id) AS device_count "
        "FROM users u LEFT JOIN devices d ON d.user_id = u.id "
        f"WHERE {' AND '.join(where)} GROUP BY u.id ORDER BY u.name IS NULL, u.name, u.email",
        params,
    )
    return ok([clean_user(r) for r in rows], total=len(rows))


@bp.get("/users/<int:user_id>")
def get_user(user_id):
    user = clean_user(query_one(f"SELECT {USER_FIELDS} FROM users WHERE id = %s", (user_id,)))
    if user is None:
        return error("User tidak ditemukan", 404)
    user["devices"] = query_all(
        "SELECT id, platform, device_name, created_at, last_seen_at, "
        "CONCAT(LEFT(fcm_token, 20), '...') AS fcm_token_short "
        "FROM devices WHERE user_id = %s ORDER BY last_seen_at DESC",
        (user_id,),
    )
    user["notification_stats"] = query_one(
        "SELECT COUNT(*) AS received, COALESCE(SUM(is_read), 0) AS read_count "
        "FROM notification_recipients WHERE user_id = %s",
        (user_id,),
    )
    return ok(user)


@bp.get("/users/<int:user_id>/notifications")
def list_user_notifications(user_id):
    """Kotak masuk seorang user: daftar notifikasi + status baca.
    Latihan (c) — JOIN notification_recipients dengan notifications."""
    if query_one("SELECT id FROM users WHERE id = %s", (user_id,)) is None:
        return error("User tidak ditemukan", 404)
    rows = query_all(
        "SELECT n.*, r.is_read, r.read_at "
        "FROM notification_recipients r JOIN notifications n ON n.id = r.notification_id "
        "WHERE r.user_id = %s ORDER BY n.created_at DESC, n.id DESC",
        (user_id,),
    )
    for r in rows:
        r.pop("fcm_response", None)  # terlalu panjang untuk daftar
    return ok([clean_notification(r) for r in rows], total=len(rows))


@bp.put("/users/<int:user_id>")
def update_user(user_id):
    if query_one("SELECT id FROM users WHERE id = %s", (user_id,)) is None:
        return error("User tidak ditemukan", 404)
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return error("Body harus JSON object", 400)
    data, errors = validate_profile(body, admin=True)
    if errors:
        return error("Data tidak valid", 422, errors)
    if not data:
        return error("Tidak ada field yang diubah", 400)
    try:
        execute(build_update("users", data, "id = %s"), (*data.values(), user_id))
    except IntegrityError:
        return error("NIM sudah dipakai user lain", 409, {"nim": "NIM sudah terdaftar"})
    return get_user(user_id)


@bp.delete("/users/<int:user_id>")
def delete_user(user_id):
    if not execute("DELETE FROM users WHERE id = %s", (user_id,)):
        return error("User tidak ditemukan", 404)
    return ok(None, "User dihapus (beserta device & kotak masuknya)")


@bp.get("/prodi")
def list_prodi():
    rows = query_all(
        "SELECT prodi, COUNT(*) AS total FROM users WHERE prodi IS NOT NULL "
        "GROUP BY prodi ORDER BY prodi"
    )
    return ok(rows)


# --------------------------------------------------------------- DEVICES
@bp.get("/devices")
def list_devices():
    rows = query_all(
        "SELECT d.id, d.platform, d.device_name, d.created_at, d.last_seen_at, "
        "CONCAT(LEFT(d.fcm_token, 20), '...') AS fcm_token_short, "
        "u.id AS user_id, u.name AS user_name, u.email AS user_email "
        "FROM devices d JOIN users u ON u.id = d.user_id ORDER BY d.last_seen_at DESC"
    )
    return ok(rows, total=len(rows))


@bp.delete("/devices/<int:device_id>")
def delete_device(device_id):
    if not execute("DELETE FROM devices WHERE id = %s", (device_id,)):
        return error("Device tidak ditemukan", 404)
    return ok(None, "Device dihapus")


# --------------------------------------------------------- NOTIFICATIONS
@bp.get("/notifications")
def list_notifications():
    limit = min(request.args.get("limit", 50, type=int), 200)
    rows = query_all(
        "SELECT n.*, COUNT(r.id) AS recipient_count, COALESCE(SUM(r.is_read), 0) AS read_count "
        "FROM notifications n LEFT JOIN notification_recipients r ON r.notification_id = n.id "
        "GROUP BY n.id ORDER BY n.created_at DESC, n.id DESC LIMIT %s",
        (limit,),
    )
    for r in rows:
        r.pop("fcm_response", None)  # terlalu panjang untuk daftar
    return ok([clean_notification(r) for r in rows])


@bp.get("/notifications/<int:notification_id>")
def get_notification(notification_id):
    row = query_one("SELECT * FROM notifications WHERE id = %s", (notification_id,))
    if row is None:
        return error("Notifikasi tidak ditemukan", 404)
    notif = clean_notification(row)
    notif["fcm_response"] = json.loads(row["fcm_response"]) if row["fcm_response"] else None
    notif["recipients"] = query_all(
        "SELECT u.id AS user_id, u.name, u.email, u.nim, r.is_read, r.read_at "
        "FROM notification_recipients r JOIN users u ON u.id = r.user_id "
        "WHERE r.notification_id = %s ORDER BY r.is_read DESC, u.name",
        (notification_id,),
    )
    for rec in notif["recipients"]:
        rec["is_read"] = bool(rec["is_read"])
    return ok(notif)


def _devices_for_users(user_ids: list[int]) -> list[dict]:
    """Ambil semua device milik user-user tertentu (dipakai target user/all/prodi)."""
    if not user_ids:
        return []
    placeholders = ", ".join(["%s"] * len(user_ids))
    return query_all(
        "SELECT d.id, d.fcm_token, u.email "
        "FROM devices d JOIN users u ON u.id = d.user_id "
        f"WHERE d.user_id IN ({placeholders}) ORDER BY d.id",
        user_ids,
    )


@bp.post("/notifications")
def send_notification():
    """Body JSON:
    {
      "target_type": "user" | "all" | "topic" | "prodi" | "devices",
      "user_id": 1,            ← wajib jika target_type = "user"
      "topic": "kelas",        ← wajib jika target_type = "topic"
      "prodi": "Sistem Informasi", ← wajib jika target_type = "prodi"
      "device_ids": [1, 2, 3], ← wajib jika target_type = "devices"
      "title": "Judul",
      "body": "Isi pesan",
      "image": "https://...",  ← opsional
      "data": {"kategori": "pengumuman"}   ← opsional
    }

    Khusus target_type "devices", backend mengambil FCM token dari database
    berdasarkan device_ids. Token tidak perlu (dan tidak sebaiknya) ditempel
    di web admin, jadi token tetap tersembunyi dari browser.
    """
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return error("Body harus JSON object", 400)

    # 1. VALIDASI
    target_type = body.get("target_type")
    title = str(body.get("title", "")).strip()
    text = str(body.get("body", "")).strip()
    image = str(body.get("image") or "").strip() or None
    data = body.get("data") or {}

    errors = {}
    if target_type not in ("user", "all", "topic", "prodi", "devices"):
        errors["target_type"] = "Harus 'user', 'all', 'topic', 'prodi', atau 'devices'"
    if not title:
        errors["title"] = "Judul wajib diisi"
    if not text:
        errors["body"] = "Isi pesan wajib diisi"
    if not isinstance(data, dict):
        errors["data"] = "data harus JSON object"
    if target_type == "topic" and not str(body.get("topic", "")).strip():
        errors["topic"] = "Nama topic wajib diisi"
    if target_type == "user" and not isinstance(body.get("user_id"), int):
        errors["user_id"] = "user_id (angka) wajib diisi"
    if target_type == "prodi" and not str(body.get("prodi", "")).strip():
        errors["prodi"] = "Nama prodi wajib diisi"

    device_ids: list[int] = []
    if target_type == "devices":
        raw_ids = body.get("device_ids")
        if not isinstance(raw_ids, list) or not raw_ids:
            errors["device_ids"] = "Pilih minimal satu device"
        else:
            for value in raw_ids:
                try:
                    device_ids.append(int(value))
                except (TypeError, ValueError):
                    errors["device_ids"] = "device_ids harus berupa daftar angka"
                    break
            else:
                # Buang duplikat, urutan tetap seperti pilihan user.
                device_ids = list(dict.fromkeys(device_ids))
                if len(device_ids) > 100:
                    errors["device_ids"] = "Maksimal 100 device sekali kirim"
    if errors:
        return error("Data tidak valid", 422, errors)

    # 2. TENTUKAN PENERIMA (untuk kotak masuk) + DEVICE (untuk push FCM)
    device_rows: list[dict] = []
    if target_type == "user":
        user = query_one("SELECT id, email FROM users WHERE id = %s", (body["user_id"],))
        if user is None:
            return error("User tujuan tidak ditemukan", 404)
        recipients, target = [user["id"]], user["email"]
        device_rows = _devices_for_users(recipients)
    elif target_type == "prodi":
        prodi = str(body.get("prodi", "")).strip()
        recipients = [r["id"] for r in query_all(
            "SELECT id FROM users WHERE prodi = %s AND is_active = 1", (prodi,))]
        target = prodi
        device_rows = _devices_for_users(recipients)
    elif target_type == "topic":
        # "topic": semua user aktif dianggap penerima di kotak masuk,
        # karena aplikasi otomatis subscribe ke topic "kelas".
        recipients = [r["id"] for r in query_all("SELECT id FROM users WHERE is_active = 1")]
        target = body["topic"].strip()
    elif target_type == "devices":
        placeholders = ", ".join(["%s"] * len(device_ids))
        device_rows = query_all(
            "SELECT d.id, d.fcm_token, d.user_id, u.email "
            "FROM devices d JOIN users u ON u.id = d.user_id "
            f"WHERE d.id IN ({placeholders}) ORDER BY d.id",
            device_ids,
        )
        if not device_rows:
            return error("Device tidak ditemukan", 404)
        # Satu user bisa punya beberapa device; kotak masuk cukup satu baris.
        recipients = sorted({d["user_id"] for d in device_rows})
        target = f"{len(device_rows)} device"
    else:  # all
        recipients = [r["id"] for r in query_all("SELECT id FROM users WHERE is_active = 1")]
        target = None
        device_rows = _devices_for_users(recipients)

    # Target user/all/prodi tanpa user aktif tidak perlu disimpan.
    if target_type != "topic" and not recipients:
        return error("Tidak ada user penerima untuk target ini", 404)

    # 3. SIMPAN NOTIFIKASI + PENERIMA
    notif_id = execute(
        "INSERT INTO notifications (target_type, target, title, body, image_url, data) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        (target_type, target, title, text, image, json.dumps(data, ensure_ascii=False)),
    )
    for uid in recipients:
        execute(
            "INSERT INTO notification_recipients (notification_id, user_id) VALUES (%s, %s)",
            (notif_id, uid),
        )

    # 4. KIRIM KE FCM
    # notification_id ikut dikirim agar aplikasi bisa menandai "sudah dibaca"
    payload_data = {**data, "notification_id": notif_id}
    results, sent, failed = [], 0, 0
    device_count = len(device_rows) if target_type != "topic" else 0
    try:
        if target_type == "topic":
            status, resp = fcm.send(fcm.build_message("topic", target, title, text, image, payload_data))
            results.append({"topic": target, "status": status, "response": resp})
            sent, failed = (1, 0) if status == 200 else (0, 1)
        else:
            for dev in device_rows:
                msg = fcm.build_message("token", dev["fcm_token"], title, text, image, payload_data)
                status, resp = fcm.send(msg)
                result = {"device_id": dev["id"], "email": dev["email"], "status": status}
                if status == 200:
                    sent += 1
                else:
                    failed += 1
                    result["response"] = resp
                    if fcm.is_token_dead(status, resp):
                        execute("DELETE FROM devices WHERE id = %s", (dev["id"],))
                        result["note"] = "Token tidak berlaku → device dihapus otomatis"
                results.append(result)
    except Exception as e:  # service account hilang, internet mati, dst.
        results.append({"error": str(e)})
        failed += 1

    # 5. SIMPAN HASIL PENGIRIMAN
    execute(
        "UPDATE notifications SET sent_count = %s, failed_count = %s, fcm_response = %s WHERE id = %s",
        (sent, failed, json.dumps(results, ensure_ascii=False), notif_id),
    )

    return ok(
        {
            "id": notif_id,
            "recipient_count": len(recipients),
            "device_count": device_count,
            "sent_count": sent,
            "failed_count": failed,
            "results": results,
        },
        "Notifikasi disimpan & dikirim" if failed == 0 else "Notifikasi disimpan, sebagian gagal dikirim",
        201,
    )
