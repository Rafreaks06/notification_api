-- =====================================================================
--  Database: campus_notification
--  Dipakai oleh notification_api (Flask) — Materi 8 & 9
--  Cara import: buka HeidiSQL / phpMyAdmin (Laragon) → jalankan file ini.
--  Atau lewat terminal:  mysql -u root < schema.sql
--  Versi ini disesuaikan untuk MariaDB 10.1 (XAMPP 5.6):
--  - devices: index unik pakai prefix 191 karakter (batas key 767 byte)
--  - notifications: tipe JSON diganti LONGTEXT (JSON tidak ada di 10.1)
-- =====================================================================

CREATE DATABASE IF NOT EXISTS campus_notification
    CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE campus_notification;

-- ---------------------------------------------------------------------
-- 1. USERS — data user aplikasi.
--    Akun login tetap di Firebase Authentication; tabel ini menyimpan
--    PROFIL tambahan (NIM, prodi, dst.) yang tidak dimiliki Firebase.
--    Penghubungnya: firebase_uid.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    id             INT AUTO_INCREMENT PRIMARY KEY,
    firebase_uid   VARCHAR(128) NOT NULL UNIQUE,
    email          VARCHAR(255) NOT NULL,
    name           VARCHAR(100) NULL,
    nim            VARCHAR(20)  NULL UNIQUE,
    prodi          VARCHAR(100) NULL,
    angkatan       SMALLINT     NULL,
    phone          VARCHAR(20)  NULL,
    photo_url      VARCHAR(500) NULL,
    role           ENUM('mahasiswa', 'dosen', 'admin') NOT NULL DEFAULT 'mahasiswa',
    is_active      TINYINT(1)   NOT NULL DEFAULT 1,
    last_login_at  DATETIME     NULL,
    created_at     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE = InnoDB;

-- ---------------------------------------------------------------------
-- 2. DEVICES — FCM token milik user. Satu user bisa punya banyak HP.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS devices (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    user_id       INT          NOT NULL,
    fcm_token     VARCHAR(512) NOT NULL,
    platform      VARCHAR(20)  NOT NULL DEFAULT 'android',
    device_name   VARCHAR(100) NULL,
    created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_fcm_token (fcm_token(191)),
    CONSTRAINT fk_devices_user FOREIGN KEY (user_id)
        REFERENCES users (id) ON DELETE CASCADE
) ENGINE = InnoDB;

-- ---------------------------------------------------------------------
-- 3. NOTIFICATIONS — setiap notifikasi yang dikirim dari web admin.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS notifications (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    target_type   ENUM('user', 'all', 'topic', 'prodi', 'devices') NOT NULL,
    target        VARCHAR(255) NULL,          -- email user / topic / prodi / "3 device"
    title         VARCHAR(255) NOT NULL,
    body          TEXT         NOT NULL,
    image_url     VARCHAR(500) NULL,
    data          LONGTEXT     NULL,          -- data payload tambahan (string JSON)
    sent_count    INT          NOT NULL DEFAULT 0,  -- berhasil dikirim FCM
    failed_count  INT          NOT NULL DEFAULT 0,  -- gagal dikirim FCM
    fcm_response  TEXT         NULL,          -- ringkasan respons FCM (untuk belajar)
    created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE = InnoDB;

-- ---------------------------------------------------------------------
-- 4. NOTIFICATION_RECIPIENTS — siapa saja penerima sebuah notifikasi
--    dan apakah SUDAH DIBACA. Inilah "kotak masuk" tiap user.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS notification_recipients (
    id               INT AUTO_INCREMENT PRIMARY KEY,
    notification_id  INT        NOT NULL,
    user_id          INT        NOT NULL,
    is_read          TINYINT(1) NOT NULL DEFAULT 0,
    read_at          DATETIME   NULL,
    UNIQUE KEY uq_recipient (notification_id, user_id),
    CONSTRAINT fk_recipients_notification FOREIGN KEY (notification_id)
        REFERENCES notifications (id) ON DELETE CASCADE,
    CONSTRAINT fk_recipients_user FOREIGN KEY (user_id)
        REFERENCES users (id) ON DELETE CASCADE
) ENGINE = InnoDB;