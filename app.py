import email
import email.policy
from email.message import EmailMessage
from email.utils import formataddr
import hashlib
import hmac
import imaplib
import io
import json
import os
import re
import secrets
import shutil
import smtplib
import sqlite3
import ssl
import subprocess
import tempfile
import threading
import time
import urllib.request
import uuid
from datetime import datetime, timedelta
from typing import List, Optional

from aiosmtpd.controller import Controller
from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
import pyotp
import qrcode
import qrcode.image.svg
import uvicorn

DATA_DIR = os.environ.get("DATA_DIR", "/data")
DB_PATH = os.path.join(DATA_DIR, "gateway.db")
QUARANTINE_DIR = os.path.join(DATA_DIR, "quarantine")
LOGO_PATH = os.path.join(DATA_DIR, "logo.png")
os.makedirs(QUARANTINE_DIR, exist_ok=True)

APP_TITLE = os.environ.get("APP_TITLE", "DATEV Mail Gateway")
FOOTER_TEXT_NAME = os.environ.get("FOOTER_AUTHOR", "Alexander Eidlish")
AUTH_USER = os.environ.get("ADMIN_EMAIL", "admin@example.com")
_RAW_PASS = os.environ.get("ADMIN_PASSWORD", "changeme")
AUTH_PASS_SALT = os.environ.get("AUTH_SALT", "datev_gw_salt_2026")
AUTH_PASS_HASH = hashlib.pbkdf2_hmac("sha256", _RAW_PASS.encode(), AUTH_PASS_SALT.encode(), 100000).hex()

ENABLE_SMTP_SERVER = os.environ.get("ENABLE_SMTP_SERVER", "true").lower() == "true"
SMTP_LISTEN_PORT = int(os.environ.get("SMTP_LISTEN_PORT", "25"))
WEB_PORT = int(os.environ.get("WEB_PORT", "8080"))

ALLOWED_EXTS = (".pdf", ".xml", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".gif")
ALLOWED_MIMES = (
    "application/pdf",
    "text/xml",
    "application/xml",
    "image/jpeg",
    "image/png",
    "image/tiff",
    "image/gif",
)

DEFAULT_SETTINGS = {
    "smtp_host": os.environ.get("DEFAULT_SMTP_HOST", "smtp.gmail.com"),
    "smtp_port": os.environ.get("DEFAULT_SMTP_PORT", "465"),
    "smtp_tls": os.environ.get("DEFAULT_SMTP_TLS", "ssl"),
    "smtp_user": os.environ.get("DEFAULT_SMTP_USER", ""),
    "smtp_pass": os.environ.get("DEFAULT_SMTP_PASS", ""),
    "smtp_from": os.environ.get("DEFAULT_SMTP_FROM", ""),
    "max_size_mb": os.environ.get("MAX_SIZE_MB", "18"),
    "poll_interval_sec": os.environ.get("POLL_INTERVAL_SEC", "60"),
    "tg_bot_token": os.environ.get("TG_BOT_TOKEN", ""),
    "tg_chat_id": os.environ.get("TG_CHAT_ID", ""),
    "alert_email": os.environ.get("ALERT_EMAIL", ""),
    "session_secret": secrets.token_hex(32),
    "totp_secret": pyotp.random_base32(),
    "totp_enabled": "0",
}

TRANSLATIONS = {
    "de": {
        "subtitle": "E-Mail-Gateway (IMAP + SMTP) ➔ <code>uploadmail.datev.de</code> | Standard-SMTP:",
        "smtp_ok": "✅ Konfiguriert",
        "smtp_missing": "⚠️ Nicht konfiguriert",
        "card_sent": "Erfolgreich an DATEV",
        "card_sent_sub": "Gesamt / Monat / Heute",
        "card_split": "Geteilt / Komprimiert",
        "card_quar": "In Quarantäne (Fehler)",
        "card_routes": "Aktive Postfächer",
        "tab_logs": "📋 E-Mail-Protokoll",
        "tab_stats": "📊 Statistik",
        "tab_routes": "🔀 Routen & IMAP",
        "tab_settings": "⚙️ SMTP & Benachrichtigungen",
        "prev_page": "← Zurück",
        "next_page": "Weiter →",
        "page_info": "Seite {page} von {pages} ({total} Einträge, max. 3 Monate)",
        "stats_title": "Versandstatistik nach Postfach (erfolgreich an DATEV)",
        "th_mailbox": "Postfach",
        "th_day": "Heute (Tag)",
        "th_week": "Woche (7 Tage)",
        "th_month": "Dieser Monat",
        "th_all": "Seit Start (Gesamt)",
        "th_total_row": "Summe",
        "th_time": "Zeit",
        "th_sender_rcpt": "Postfach / Absender",
        "th_subject": "Betreff",
        "th_size": "Größe",
        "th_status": "Status",
        "th_actions": "Aktionen",
        "no_logs": "Noch keine neuen E-Mails seit dem Start.",
        "btn_retry": "↻ Wiederholen",
        "btn_eml": "⬇ .EML",
        "btn_delete": "🗑 Löschen",
        "th_in_addr": "Quell-Postfach",
        "th_out_addr": "Zieladresse (DATEV)",
        "th_mode": "Modus / UID",
        "th_branch": "Standort / Beschreibung",
        "status_active": "✅ Aktiv",
        "status_off": "⏸ Aus",
        "btn_toggle": "Ein/Aus",
        "add_route_title": "Route / IMAP-Postfach hinzufügen oder aktualisieren",
        "lbl_in_email": "Quell-E-Mail",
        "lbl_out_email": "Ziel (DATEV)",
        "lbl_desc": "Beschreibung",
        "lbl_mode": "Modus",
        "lbl_imap_host": "IMAP-Host (z. B. imap.gmail.com)",
        "lbl_app_pass": "App-Passwort (für IMAP & SMTP)",
        "ph_branch": "Standort",
        "btn_save_route": "Route speichern",
        "lbl_smtp_host": "Standard-SMTP-Host",
        "lbl_smtp_port": "SMTP-Port (465 SSL / 587 STARTTLS)",
        "lbl_smtp_tls": "Verschlüsselung",
        "opt_ssl": "SSL/TLS (Port 465)",
        "opt_starttls": "STARTTLS (Port 587)",
        "lbl_smtp_from": "Standard-Absender (From)",
        "lbl_smtp_user": "Standard-SMTP-Benutzer",
        "lbl_smtp_pass": "Standard-SMTP-Passwort",
        "lbl_max_mb": "Größenlimit pro DATEV-E-Mail (MB)",
        "lbl_poll_sec": "IMAP-Abfrageintervall (Sekunden)",
        "lbl_alert_email": "E-Mail für Fehlerbenachrichtigungen",
        "lbl_tg_token": "Telegram Bot Token",
        "lbl_tg_chat": "Telegram Chat ID",
        "btn_save_settings": "💾 Einstellungen speichern",
        "btn_test_alerts": "🔔 Test-Alarm senden (TG + E-Mail)",
        "files_unit": "Dat.",
        "mb_unit": "MB",
        "login_title": "Anmeldung — DATEV Gateway",
        "login_user": "Benutzername (E-Mail)",
        "login_pass": "Passwort",
        "login_btn": "Anmelden",
        "login_err": "Ungültige E-Mail, Passwort oder 2FA-Code",
        "login_otp": "2FA-Code (6-stellig)",
        "logout": "Abmelden",
        "tfa_title": "🔐 Zwei-Faktor-Authentifizierung (2FA)",
        "tfa_active": "✅ 2FA ist aktiv (Google Authenticator / Bitwarden)",
        "tfa_setup_hint": "Scannen Sie den QR-Code mit Ihrer Authenticator-App und geben Sie den 6-stelligen Code ein, um 2FA zu aktivieren:",
        "tfa_btn_enable": "🔐 2FA aktivieren",
        "tfa_btn_disable": "2FA deaktivieren",
        "tfa_secret_lbl": "Manueller Schlüssel:",
        "footer": f"Entwickelt für den internen Gebrauch • Entwickler: {FOOTER_TEXT_NAME} • Alle Rechte vorbehalten",
    },
    "en": {
        "subtitle": "Mail Gateway (IMAP + SMTP) ➔ <code>uploadmail.datev.de</code> | Fallback SMTP:",
        "smtp_ok": "✅ Configured",
        "smtp_missing": "⚠️ Not configured",
        "card_sent": "Delivered to DATEV",
        "card_sent_sub": "Total / Month / Today",
        "card_split": "Split / Compressed",
        "card_quar": "Quarantine (Errors)",
        "card_routes": "Active Mailboxes",
        "tab_logs": "📋 Mail Log",
        "tab_stats": "📊 Statistics",
        "tab_routes": "🔀 Routes & IMAP",
        "tab_settings": "⚙️ SMTP & Alerts",
        "prev_page": "← Prev",
        "next_page": "Next →",
        "page_info": "Page {page} of {pages} ({total} entries, 3-month retention)",
        "stats_title": "Delivery Statistics per Mailbox (Delivered to DATEV)",
        "th_mailbox": "Mailbox",
        "th_day": "Today (Day)",
        "th_week": "Week (7 Days)",
        "th_month": "This Month",
        "th_all": "Since Start (Total)",
        "th_total_row": "Total",
        "th_time": "Time",
        "th_sender_rcpt": "Mailbox / Sender",
        "th_subject": "Subject",
        "th_size": "Size",
        "th_status": "Status",
        "th_actions": "Actions",
        "no_logs": "No new emails since startup.",
        "btn_retry": "↻ Retry",
        "btn_eml": "⬇ .EML",
        "btn_delete": "🗑 Delete",
        "th_in_addr": "Source Mailbox",
        "th_out_addr": "Target Address (DATEV)",
        "th_mode": "Mode / UID",
        "th_branch": "Branch / Description",
        "status_active": "✅ Active",
        "status_off": "⏸ Off",
        "btn_toggle": "Toggle",
        "add_route_title": "Add / Update Route or IMAP Mailbox",
        "lbl_in_email": "Source Email",
        "lbl_out_email": "Target (DATEV)",
        "lbl_desc": "Description",
        "lbl_mode": "Mode",
        "lbl_imap_host": "IMAP Host (e.g. imap.gmail.com)",
        "lbl_app_pass": "App Password (for IMAP & SMTP)",
        "ph_branch": "Branch",
        "btn_save_route": "Save Route",
        "lbl_smtp_host": "Fallback SMTP Host",
        "lbl_smtp_port": "SMTP Port (465 SSL or 587 STARTTLS)",
        "lbl_smtp_tls": "Encryption",
        "opt_ssl": "SSL/TLS (Port 465)",
        "opt_starttls": "STARTTLS (Port 587)",
        "lbl_smtp_from": "Default From Email",
        "lbl_smtp_user": "Default SMTP User",
        "lbl_smtp_pass": "Default SMTP Password",
        "lbl_max_mb": "Max Size per DATEV Email (MB)",
        "lbl_poll_sec": "IMAP Poll Interval (seconds)",
        "lbl_alert_email": "Error Alert Email",
        "lbl_tg_token": "Telegram Bot Token",
        "lbl_tg_chat": "Telegram Chat ID",
        "btn_save_settings": "💾 Save Settings",
        "btn_test_alerts": "🔔 Send Test Alert (TG + Email)",
        "files_unit": "files",
        "mb_unit": "MB",
        "login_title": "Login — DATEV Gateway",
        "login_user": "Username (Email)",
        "login_pass": "Password",
        "login_btn": "Sign In",
        "login_err": "Invalid email, password or 2FA code",
        "login_otp": "2FA Code (6 digits)",
        "logout": "Logout",
        "tfa_title": "🔐 Two-Factor Authentication (2FA)",
        "tfa_active": "✅ 2FA is active (Google Authenticator / Bitwarden)",
        "tfa_setup_hint": "Scan the QR code with your Authenticator app and enter the 6-digit code to enable 2FA:",
        "tfa_btn_enable": "🔐 Enable 2FA",
        "tfa_btn_disable": "Disable 2FA",
        "tfa_secret_lbl": "Manual key:",
        "footer": f"Developed for internal use • Developer: {FOOTER_TEXT_NAME} • All rights reserved",
    },
    "ru": {
        "subtitle": "Почтовый шлюз (IMAP + SMTP) ➔ <code>uploadmail.datev.de</code> | Базовый SMTP:",
        "smtp_ok": "✅ Настроен",
        "smtp_missing": "⚠️ Не настроен",
        "card_sent": "Успешно в DATEV",
        "card_sent_sub": "Всего / Месяц / Сегодня",
        "card_split": "Разбито / Сжато",
        "card_quar": "В карантине (ошибки)",
        "card_routes": "Активных ящиков",
        "tab_logs": "📋 Журнал писем",
        "tab_stats": "📊 Статистика",
        "tab_routes": "🔀 Маршруты и IMAP",
        "tab_settings": "⚙️ Настройки SMTP и Алерты",
        "prev_page": "← Назад",
        "next_page": "Вперёд →",
        "page_info": "Стр. {page} из {pages} (всего {total} записей, хранение 3 мес.)",
        "stats_title": "Статистика отправки по ящикам (успешно в DATEV)",
        "th_mailbox": "Почтовый ящик",
        "th_day": "Сегодня (день)",
        "th_week": "Неделя (7 дней)",
        "th_month": "Этот месяц",
        "th_all": "С начала работы",
        "th_total_row": "Итого",
        "th_time": "Время",
        "th_sender_rcpt": "Ящик / Отправитель",
        "th_subject": "Тема",
        "th_size": "Размер",
        "th_status": "Статус",
        "th_actions": "Действия",
        "no_logs": "Новых писем с момента запуска пока нет.",
        "btn_retry": "↻ Повторить",
        "btn_eml": "⬇ .EML",
        "btn_delete": "🗑 Удалить",
        "th_in_addr": "Входящий ящик",
        "th_out_addr": "Назначение (DATEV)",
        "th_mode": "Режим / UID",
        "th_branch": "Филиал / Описание",
        "status_active": "✅ Активен",
        "status_off": "⏸ Выкл",
        "btn_toggle": "Вкл/Выкл",
        "add_route_title": "Добавить / Обновить маршрут или IMAP-ящик",
        "lbl_in_email": "Входящий email",
        "lbl_out_email": "Куда (DATEV)",
        "lbl_desc": "Описание",
        "lbl_mode": "Режим",
        "lbl_imap_host": "IMAP Хост (напр. imap.gmail.com)",
        "lbl_app_pass": "Пароль приложения (для IMAP и SMTP)",
        "ph_branch": "Филиал",
        "btn_save_route": "Сохранить маршрут",
        "lbl_smtp_host": "Базовый SMTP Хост",
        "lbl_smtp_port": "SMTP Порт (465 SSL или 587 STARTTLS)",
        "lbl_smtp_tls": "Шифрование",
        "opt_ssl": "SSL/TLS (порт 465)",
        "opt_starttls": "STARTTLS (порт 587)",
        "lbl_smtp_from": "Базовый отправитель (From)",
        "lbl_smtp_user": "Базовый SMTP Логин",
        "lbl_smtp_pass": "Базовый SMTP Пароль",
        "lbl_max_mb": "Лимит размера на 1 письмо в DATEV (МБ)",
        "lbl_poll_sec": "Интервал опроса IMAP (секунды)",
        "lbl_alert_email": "Email для уведомлений об ошибках",
        "lbl_tg_token": "Telegram Bot Token",
        "lbl_tg_chat": "Telegram Chat ID",
        "btn_save_settings": "💾 Сохранить настройки",
        "btn_test_alerts": "🔔 Отправить тестовый алерт (TG + Email)",
        "files_unit": "ф.",
        "mb_unit": "МБ",
        "login_title": "Вход — DATEV Gateway",
        "login_user": "Логин (Email)",
        "login_pass": "Пароль",
        "login_btn": "Войти",
        "login_err": "Неверный логин, пароль или 2FA-код",
        "login_otp": "Код 2FA (6 цифр)",
        "logout": "Выйти",
        "tfa_title": "🔐 Двухфакторная аутентификация (2FA)",
        "tfa_active": "✅ 2FA включена (Google Authenticator / Bitwarden)",
        "tfa_setup_hint": "Отсканируйте QR-код в приложении Authenticator и введите 6-значный код для включения 2FA:",
        "tfa_btn_enable": "🔐 Включить 2FA",
        "tfa_btn_disable": "Отключить 2FA",
        "tfa_secret_lbl": "Ключ вручную:",
        "footer": f"Разработано для внутреннего использования • Разработчик: {FOOTER_TEXT_NAME} • Все права защищены",
    },
}


def get_db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS routes (
            source_email TEXT PRIMARY KEY,
            target_email TEXT NOT NULL,
            label TEXT DEFAULT '',
            enabled INTEGER DEFAULT 1,
            mode TEXT DEFAULT 'imap',
            imap_host TEXT DEFAULT 'imap.gmail.com',
            app_pass TEXT DEFAULT '',
            last_uid INTEGER DEFAULT 0,
            last_error TEXT DEFAULT ''
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT NOT NULL,
            sender TEXT,
            recipient TEXT,
            target_datev TEXT,
            subject TEXT,
            size_mb REAL,
            att_count INTEGER,
            status TEXT NOT NULL,
            details TEXT,
            quarantine_id TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS stats_archive (
            recipient TEXT PRIMARY KEY,
            sent_count INTEGER DEFAULT 0
        )
    """)
    for k, v in DEFAULT_SETTINGS.items():
        c.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))
    conn.commit()
    conn.close()


def get_settings() -> dict:
    conn = get_db()
    rows = conn.execute("SELECT key, value FROM settings").fetchall()
    conn.close()
    res = dict(DEFAULT_SETTINGS)
    for r in rows:
        res[r["key"]] = r["value"]
    return res


def make_session_token(username: str) -> str:
    secret = get_settings().get("session_secret", "fallback_secret")
    sig = hmac.new(secret.encode(), username.encode(), hashlib.sha256).hexdigest()
    return f"{username}|{sig}"


def is_authenticated(request: Request) -> bool:
    cookie = request.cookies.get("gw_session", "")
    if "|" not in cookie:
        return False
    user, sig = cookie.split("|", 1)
    if user.lower() != AUTH_USER.lower():
        return False
    expected = make_session_token(user).split("|", 1)[1]
    return hmac.compare_digest(sig, expected)


def get_cur_lang(request: Request, lang: Optional[str] = None) -> str:
    c = lang if lang in ("de", "en", "ru") else request.cookies.get("lang", "de")
    return c if c in ("de", "en", "ru") else "de"


def get_route(recipient: str) -> Optional[dict]:
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM routes WHERE lower(source_email) = lower(?) AND enabled = 1",
        (recipient.strip(),),
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def log_event(sender, recipient, target_datev, subject, size_mb, att_count, status, details, quarantine_id=None):
    conn = get_db()
    conn.execute(
        """INSERT INTO logs (ts, sender, recipient, target_datev, subject, size_mb, att_count, status, details, quarantine_id)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            sender,
            recipient,
            target_datev,
            subject,
            round(size_mb, 2),
            att_count,
            status,
            details,
            quarantine_id,
        ),
    )
    conn.commit()
    conn.close()


def send_telegram_alert(text: str):
    st = get_settings()
    token = st.get("tg_bot_token", "").strip()
    chat_id = st.get("tg_chat_id", "").strip()
    if not token or not chat_id:
        return
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = json.dumps({"chat_id": chat_id, "text": text, "parse_mode": "HTML"}).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10):
            pass
    except Exception as e:
        print(f"[TG ERROR] {e}")


def smtp_send_message(msg: EmailMessage, override_user: str = "", override_pass: str = ""):
    st = get_settings()
    host = st.get("smtp_host", "").strip() or "smtp.gmail.com"
    port = int(st.get("smtp_port", "465") or 465)
    tls_mode = st.get("smtp_tls", "ssl").strip().lower()
    user = override_user.strip() or st.get("smtp_user", "").strip()
    password = override_pass or st.get("smtp_pass", "")

    if not host or not user or not password:
        raise RuntimeError("SMTP credentials not configured")

    ctx = ssl.create_default_context()
    if tls_mode == "ssl" or port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=30, context=ctx) as server:
            server.login(user, password)
            server.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=30) as server:
            server.ehlo()
            if tls_mode == "starttls":
                server.starttls(context=ctx)
                server.ehlo()
            server.login(user, password)
            server.send_message(msg)


def notify_problem(sender: str, recipient: str, subject: str, size_mb: float, problem: str, solution: str, q_id: str = ""):
    tg_msg = (
        f"🚨 <b>DATEV Gateway Alert</b>\n\n"
        f"📥 <b>Mailbox:</b> {recipient}\n"
        f"👤 <b>From:</b> {sender}\n"
        f"📝 <b>Subject:</b> {subject}\n"
        f"📦 <b>Size:</b> {size_mb:.2f} MB\n\n"
        f"❌ <b>Error:</b> {problem}\n"
        f"💡 <b>Solution:</b> {solution}\n"
    )
    send_telegram_alert(tg_msg)

    st = get_settings()
    alert_email = st.get("alert_email", "").strip()
    smtp_from = st.get("smtp_from", "").strip() or st.get("smtp_user", "").strip()
    if alert_email and st.get("smtp_host") and st.get("smtp_pass"):
        try:
            m = EmailMessage()
            m["From"] = smtp_from
            m["To"] = alert_email
            m["Subject"] = f"[DATEV Gateway ERROR] {recipient}: {subject}"
            m.set_content(
                f"Error forwarding email to DATEV:\n\n"
                f"Mailbox: {recipient}\n"
                f"From: {sender}\n"
                f"Subject: {subject}\n"
                f"Size: {size_mb:.2f} MB\n\n"
                f"Error: {problem}\n"
                f"Solution: {solution}\n"
                f"Quarantine ID: {q_id}\n"
            )
            smtp_send_message(m)
        except Exception as e:
            print(f"[ALERT EMAIL ERROR] {e}")


def compress_pdf_bytes(raw_bytes: bytes) -> Optional[bytes]:
    with tempfile.TemporaryDirectory() as tmpdir:
        in_path = os.path.join(tmpdir, "in.pdf")
        out_path = os.path.join(tmpdir, "out.pdf")
        with open(in_path, "wb") as f:
            f.write(raw_bytes)
        try:
            subprocess.run(
                [
                    "gs",
                    "-sDEVICE=pdfwrite",
                    "-dCompatibilityLevel=1.4",
                    "-dPDFSETTINGS=/ebook",
                    "-dNOPAUSE",
                    "-dQUIET",
                    "-dBATCH",
                    f"-sOutputFile={out_path}",
                    in_path,
                ],
                check=True,
                timeout=60,
            )
            if os.path.exists(out_path):
                with open(out_path, "rb") as f:
                    compressed = f.read()
                if len(compressed) < len(raw_bytes):
                    return compressed
        except Exception as e:
            print(f"[GS COMPRESS ERROR] {e}")
    return None


def is_valid_doc_attachment(fname: Optional[str], ctype: str, disp: Optional[str], data_len: int) -> bool:
    ctype_l = (ctype or "").lower()
    fname_l = (fname or "").lower().strip()
    is_allowed_ext = any(fname_l.endswith(ext) for ext in ALLOWED_EXTS)
    is_allowed_mime = ctype_l in ALLOWED_MIMES

    if not (is_allowed_ext or is_allowed_mime):
        return False

    if ctype_l.startswith("image/") or fname_l.endswith((".jpg", ".jpeg", ".png", ".gif")):
        if data_len < 15360 and disp != "attachment":
            return False

    return True


def build_forward_email(sender_orig: str, from_addr: str, to_addr: str, subject: str, body_text: str, attachments: list) -> EmailMessage:
    out = EmailMessage()
    out["From"] = formataddr((f"Gateway ({sender_orig})", from_addr))
    out["To"] = to_addr
    out["Reply-To"] = sender_orig
    out["Subject"] = subject
    out.set_content(body_text or f"Forwarded document from {sender_orig}")
    for att in attachments:
        maintype, subtype = att["ctype"].split("/", 1) if "/" in att["ctype"] else ("application", "octet-stream")
        out.add_attachment(att["data"], maintype=maintype, subtype=subtype, filename=att["filename"])
    return out


def save_quarantine(raw_eml: bytes, meta: dict) -> str:
    q_id = datetime.now().strftime("%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:6]
    q_path = os.path.join(QUARANTINE_DIR, q_id)
    os.makedirs(q_path, exist_ok=True)
    with open(os.path.join(q_path, "original.eml"), "wb") as f:
        f.write(raw_eml)
    with open(os.path.join(q_path, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    return q_id


def is_system_or_datev_reply(msg, sender: str, subject: str, rcpt: str) -> Optional[str]:
    """Detect bounces, DSNs, DATEV status replies, and self-loops."""
    s_low = sender.lower()
    subj_low = subject.lower()
    ctype_root = (msg.get_content_type() or "").lower()
    auto_sub = str(msg.get("Auto-Submitted", "")).lower()

    is_bounce_sender = any(x in s_low for x in [
        "mailer-daemon", "mail delivery subsystem", "postmaster@", "bounce", "noreply@google.com"
    ])
    is_datev_sender = any(x in s_low for x in [
        "datev.de", "datev@", "uploadmail", "unternehmen online"
    ])
    is_self = rcpt.lower() in s_low
    is_bounce_subj = any(x in subj_low for x in [
        "delivery status notification", "undeliverable", "mail delivery failed",
        "returned mail", "unzustellbar", "fehler beim hochladen"
    ])

    if ctype_root == "multipart/report" or is_bounce_sender or is_bounce_subj:
        return "error"
    if is_datev_sender:
        if any(w in subj_low for w in ["fehler", "error", "abgelehnt", "nicht möglich", "failed"]):
            return "error"
        return "info"
    if is_self or auto_sub in ("auto-replied", "auto-generated"):
        return "info"
    return None


def process_email(raw_bytes: bytes, mail_from: str, rcpt_tos: List[str], via_imap: bool = False):
    msg = email.message_from_bytes(raw_bytes, policy=email.policy.default)
    subject = str(msg.get("Subject", "(ohne Betreff)"))
    sender = str(msg.get("From", mail_from))
    total_mb = len(raw_bytes) / (1024 * 1024)

    body_text = ""
    text_part = msg.get_body(preferencelist=("plain", "html"))
    if text_part:
        try:
            body_text = text_part.get_content()
        except Exception:
            body_text = ""

    attachments = []
    for part in msg.walk():
        if part.is_multipart():
            continue
        disp = part.get_content_disposition()
        fname = part.get_filename()
        ctype = part.get_content_type()
        data = part.get_payload(decode=True)
        if not data:
            continue
        if not is_valid_doc_attachment(fname, ctype, disp, len(data)):
            continue
        if not fname:
            ext = ".pdf" if "pdf" in ctype else (".xml" if "xml" in ctype else ".bin")
            fname = f"document_{len(attachments)+1}{ext}"
        attachments.append({"filename": fname, "ctype": ctype, "data": data})

    st = get_settings()
    max_mb = float(st.get("max_size_mb", "18") or 18)
    max_bytes = int(max_mb * 1024 * 1024 * 0.72)

    for rcpt in rcpt_tos:
        route = get_route(rcpt)
        if not route:
            log_event(sender, rcpt, "-", subject, total_mb, len(attachments), "IGNORED", "Unbekannter Empfänger / Route deaktiviert")
            continue

        target_datev = route["target_email"]

        loop_kind = is_system_or_datev_reply(msg, sender, subject, rcpt)
        if loop_kind == "error":
            q_id = save_quarantine(raw_bytes, {"sender": sender, "recipient": rcpt, "target": target_datev, "subject": subject})
            prob = f"DATEV / Mail-Server meldet Fehler: {subject}"
            sol = "Schleife gestoppt. Bitte .EML aus Quarantäne prüfen."
            log_event(sender, rcpt, target_datev, subject, total_mb, len(attachments), "QUARANTINE", prob, q_id)
            notify_problem(sender, rcpt, subject, total_mb, prob, sol, q_id)
            continue
        elif loop_kind == "info":
            log_event(sender, rcpt, target_datev, subject, total_mb, len(attachments), "IGNORED", "System-/DATEV-Bestätigung (Schleife verhindert)")
            continue

        smtp_user = route["source_email"] if route.get("app_pass") else st.get("smtp_user", "").strip()
        smtp_pass = route.get("app_pass") or st.get("smtp_pass", "")
        smtp_from = route["source_email"] if route.get("app_pass") else (st.get("smtp_from", "").strip() or smtp_user)

        if not attachments:
            if via_imap:
                log_event(sender, rcpt, target_datev, subject, total_mb, 0, "IGNORED", "Keine gültigen Belege (PDF/XML/Bild)")
            else:
                q_id = save_quarantine(raw_bytes, {"sender": sender, "recipient": rcpt, "target": target_datev, "subject": subject})
                prob = "Keine gültigen Anhänge (PDF/XML/Bild) gefunden."
                sol = "DATEV akzeptiert nur E-Mails mit Beleg-Anhängen. Bitte im Web-Panel prüfen."
                log_event(sender, rcpt, target_datev, subject, total_mb, 0, "QUARANTINE", prob, q_id)
                notify_problem(sender, rcpt, subject, total_mb, prob, sol, q_id)
            continue

        compressed_any = False
        processed_atts = []
        oversized_single = None
        for att in attachments:
            if len(att["data"]) > max_bytes and ("pdf" in att["ctype"].lower() or att["filename"].lower().endswith(".pdf")):
                comp = compress_pdf_bytes(att["data"])
                if comp and len(comp) <= max_bytes:
                    att["data"] = comp
                    compressed_any = True
                else:
                    oversized_single = att["filename"]
            elif len(att["data"]) > max_bytes:
                oversized_single = att["filename"]
            processed_atts.append(att)

        if oversized_single:
            q_id = save_quarantine(raw_bytes, {"sender": sender, "recipient": rcpt, "target": target_datev, "subject": subject})
            prob = f"Datei '{oversized_single}' überschreitet das DATEV-Limit ({max_mb} MB) auch nach Komprimierung."
            sol = "Datei aus Quarantäne herunterladen, PDF aufteilen und manuell an DATEV senden."
            log_event(sender, rcpt, target_datev, subject, total_mb, len(attachments), "QUARANTINE", prob, q_id)
            notify_problem(sender, rcpt, subject, total_mb, prob, sol, q_id)
            continue

        batches = []
        cur_batch = []
        cur_size = 0
        for att in processed_atts:
            sz = len(att["data"])
            if cur_batch and (cur_size + sz > max_bytes):
                batches.append(cur_batch)
                cur_batch = [att]
                cur_size = sz
            else:
                cur_batch.append(att)
                cur_size += sz
        if cur_batch:
            batches.append(cur_batch)

        try:
            for idx, batch in enumerate(batches, 1):
                subj = subject if len(batches) == 1 else f"[Part {idx}/{len(batches)}] {subject}"
                out_msg = build_forward_email(sender, smtp_from, target_datev, subj, body_text, batch)
                smtp_send_message(out_msg, override_user=smtp_user, override_pass=smtp_pass)

            if len(batches) > 1:
                status = "SPLIT_SENT"
                details = f"Aufgeteilt in {len(batches)} E-Mails" + (" + PDF komprimiert" if compressed_any else "")
            elif compressed_any:
                status = "COMPRESSED_SENT"
                details = "PDF komprimiert & an DATEV zugestellt"
            else:
                status = "SENT"
                details = "Erfolgreich an DATEV zugestellt"
            log_event(sender, rcpt, target_datev, subject, total_mb, len(attachments), status, details)
            print(f"[{status}] {rcpt} -> {target_datev} | {subject} ({total_mb:.2f} MB)")
        except Exception as e:
            q_id = save_quarantine(raw_bytes, {"sender": sender, "recipient": rcpt, "target": target_datev, "subject": subject})
            prob = f"SMTP-Sendefehler: {e}"
            sol = "App-Passwort / SMTP-Einstellungen prüfen und auf 'Wiederholen' klicken."
            log_event(sender, rcpt, target_datev, subject, total_mb, len(attachments), "QUARANTINE", prob, q_id)
            notify_problem(sender, rcpt, subject, total_mb, prob, sol, q_id)


def poll_imap_route(route: dict):
    src = route["source_email"]
    host = route["imap_host"] or "imap.gmail.com"
    pw = route["app_pass"]
    last_uid = int(route["last_uid"] or 0)

    if not pw:
        return

    try:
        M = imaplib.IMAP4_SSL(host, 993, timeout=20)
        M.login(src, pw)
        M.select("INBOX", readonly=True)

        if last_uid == 0:
            typ, st_data = M.status("INBOX", "(UIDNEXT)")
            m = re.search(r"UIDNEXT\s+(\d+)", st_data[0].decode())
            baseline = max(1, int(m.group(1)) - 1) if m else 1
            conn = get_db()
            conn.execute("UPDATE routes SET last_uid = ?, last_error = '' WHERE source_email = ?", (baseline, src))
            conn.commit()
            conn.close()
            print(f"[IMAP INIT] {src} baseline UID set to {baseline}")
            M.logout()
            return

        typ, data = M.uid("SEARCH", None, f"UID {last_uid + 1}:*")
        if typ == "OK" and data[0]:
            uids = [int(x) for x in data[0].split() if int(x) > last_uid]
            uids.sort()
            for uid in uids:
                t_f, msg_data = M.uid("FETCH", str(uid), "(BODY.PEEK[])")
                if t_f == "OK" and msg_data and isinstance(msg_data[0], tuple):
                    raw_bytes = msg_data[0][1]
                    process_email(raw_bytes, src, [src], via_imap=True)
                conn = get_db()
                conn.execute("UPDATE routes SET last_uid = ?, last_error = '' WHERE source_email = ?", (uid, src))
                conn.commit()
                conn.close()
        else:
            conn = get_db()
            conn.execute("UPDATE routes SET last_error = '' WHERE source_email = ?", (src,))
            conn.commit()
            conn.close()

        M.logout()
    except Exception as e:
        err_str = str(e)
        print(f"[IMAP ERROR] {src}: {err_str}")
        conn = get_db()
        conn.execute("UPDATE routes SET last_error = ? WHERE source_email = ?", (err_str[:180], src))
        conn.commit()
        conn.close()


def cleanup_old_logs():
    conn = get_db()
    cutoff = (datetime.now() - timedelta(days=90)).strftime("%Y-%m-%d %H:%M:%S")
    old_sent = conn.execute(
        "SELECT lower(recipient) as rcpt, COUNT(*) as cnt FROM logs WHERE ts < ? AND status IN ('SENT','SPLIT_SENT','COMPRESSED_SENT') GROUP BY lower(recipient)",
        (cutoff,),
    ).fetchall()
    for r in old_sent:
        conn.execute(
            "INSERT INTO stats_archive (recipient, sent_count) VALUES (?, ?) ON CONFLICT(recipient) DO UPDATE SET sent_count = sent_count + excluded.sent_count",
            (r["rcpt"], r["cnt"]),
        )
    old_q = conn.execute("SELECT quarantine_id FROM logs WHERE ts < ? AND quarantine_id IS NOT NULL", (cutoff,)).fetchall()
    for q in old_q:
        q_dir = os.path.join(QUARANTINE_DIR, q["quarantine_id"])
        if os.path.exists(q_dir):
            shutil.rmtree(q_dir, ignore_errors=True)
    conn.execute("DELETE FROM logs WHERE ts < ?", (cutoff,))
    conn.commit()
    conn.close()


def imap_poller_loop():
    print("IMAP Poller thread started.")
    last_cleanup = 0
    while True:
        try:
            if time.time() - last_cleanup > 21600:
                cleanup_old_logs()
                last_cleanup = time.time()
            conn = get_db()
            imap_routes = [dict(r) for r in conn.execute("SELECT * FROM routes WHERE mode = 'imap' AND enabled = 1").fetchall()]
            conn.close()
            for r in imap_routes:
                poll_imap_route(r)
        except Exception as e:
            print(f"[IMAP LOOP ERROR] {e}")

        st = get_settings()
        interval = max(20, int(st.get("poll_interval_sec", "60") or 60))
        time.sleep(interval)


class GatewayHandler:
    async def handle_DATA(self, server, session, envelope):
        try:
            process_email(envelope.content, envelope.mail_from, envelope.rcpt_tos, via_imap=False)
            return "250 Message accepted for DATEV delivery"
        except Exception as e:
            print(f"[HANDLER ERROR] {e}")
            return "451 Requested action aborted: local error in processing"


app = FastAPI(title=APP_TITLE)


@app.get("/logo.png")
def get_logo():
    if not os.path.exists(LOGO_PATH):
        raise HTTPException(404, "Logo not found")
    return FileResponse(LOGO_PATH, media_type="image/png")


@app.get("/set_lang/{lang_code}")
def set_lang(lang_code: str, tab: str = "logs", next_url: str = ""):
    if lang_code not in ("de", "en", "ru"):
        lang_code = "de"
    target = next_url if next_url.startswith("/") else f"/?tab={tab}"
    resp = RedirectResponse(target, status_code=303)
    resp.set_cookie(key="lang", value=lang_code, max_age=31536000)
    return resp


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request, err: str = "", lang: Optional[str] = None):
    if is_authenticated(request):
        return RedirectResponse("/", status_code=303)
    cur_lang = get_cur_lang(request, lang)
    t = TRANSLATIONS[cur_lang]
    st = get_settings()
    totp_on = st.get("totp_enabled", "0") == "1"
    otp_html = (
        f'<label>{t["login_otp"]}</label>'
        f'<input type="text" name="otp_code" inputmode="numeric" pattern="[0-9]*" maxlength="6" autocomplete="one-time-code" required>'
    ) if totp_on else ""
    err_html = f'<div class="err">{t["login_err"]}</div>' if err else ""
    logo_html = '<div class="logo-bottom"><img src="/logo.png" alt="Logo"></div>' if os.path.exists(LOGO_PATH) else ""
    return f"""<!DOCTYPE html>
<html lang="{cur_lang}">
<head>
<meta charset="utf-8">
<title>{t['login_title']}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #f8fafc; color: #0f172a; display: flex; flex-direction: column; min-height: 100vh; margin: 0; }}
  .main-wrap {{ flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; padding: 24px; gap: 28px; }}
  .logo-bottom {{ text-align: center; margin-top: 8px; }}
  .logo-bottom img {{ max-width: 320px; width: 70vw; height: auto; mix-blend-mode: multiply; opacity: 0.92; }}
  .box {{ background: #ffffff; border: 1px solid #cbd5e1; border-radius: 14px; padding: 32px; width: 370px; box-shadow: 0 12px 35px rgba(15,23,42,0.08); }}
  h2 {{ margin: 0 0 18px; font-size: 20px; color: #0f172a; }}
  label {{ font-size: 13px; font-weight: 600; color: #334155; }}
  input {{ width: 100%; padding: 10px 12px; margin: 6px 0 16px; background: #ffffff; border: 1px solid #cbd5e1; border-radius: 6px; color: #0f172a; box-sizing: border-box; font-size: 14px; }}
  input:focus {{ outline: none; border-color: #16a34a; box-shadow: 0 0 0 3px rgba(22,163,74,0.15); }}
  button {{ width: 100%; padding: 11px; background: #16a34a; border: none; border-radius: 6px; color: #fff; font-weight: 600; cursor: pointer; font-size: 15px; }}
  button:hover {{ background: #15803d; }}
  .err {{ background: #fef2f2; border: 1px solid #ef4444; color: #b91c1c; padding: 10px; border-radius: 6px; margin-bottom: 16px; font-size: 13px; }}
  .langs {{ display: flex; gap: 6px; justify-content: flex-end; margin-bottom: 12px; }}
  .langs a {{ color: #475569; text-decoration: none; font-size: 12px; font-weight: 700; padding: 4px 8px; border-radius: 4px; background: #e2e8f0; }}
  .langs a.active {{ background: #16a34a; color: #fff; }}
  .footer {{ text-align: center; padding: 12px 16px; font-size: 11px; color: #64748b; }}
</style>
</head>
<body>
<div class="main-wrap">
  <div class="box">
    <div class="langs">
      <a href="/set_lang/de?next_url=/login" class="{'active' if cur_lang=='de' else ''}">DE</a>
      <a href="/set_lang/en?next_url=/login" class="{'active' if cur_lang=='en' else ''}">EN</a>
      <a href="/set_lang/ru?next_url=/login" class="{'active' if cur_lang=='ru' else ''}">RU</a>
    </div>
    <h2>📨 {t['login_title']}</h2>
    {err_html}
    <form method="post" action="/login" autocomplete="off">
      <label>{t['login_user']}</label>
      <input type="text" name="username" required autofocus>
      <label>{t['login_pass']}</label>
      <input type="password" name="password" required>
      {otp_html}
      <button type="submit">{t['login_btn']}</button>
    </form>
  </div>
  {logo_html}
</div>
<div class="footer">{t['footer']}</div>
</body>
</html>"""


@app.post("/login")
def login_submit(username: str = Form(...), password: str = Form(...), otp_code: str = Form("")):
    calc_hash = hashlib.pbkdf2_hmac("sha256", password.encode(), AUTH_PASS_SALT.encode(), 100000).hex()
    if username.strip().lower() != AUTH_USER.lower() or not hmac.compare_digest(calc_hash, AUTH_PASS_HASH):
        return RedirectResponse("/login?err=1", status_code=303)
    st = get_settings()
    if st.get("totp_enabled", "0") == "1":
        totp = pyotp.TOTP(st["totp_secret"])
        if not totp.verify(otp_code.strip(), valid_window=1):
            return RedirectResponse("/login?err=1", status_code=303)
    token = make_session_token(AUTH_USER)
    resp = RedirectResponse("/", status_code=303)
    resp.set_cookie(key="gw_session", value=token, httponly=True, samesite="lax", max_age=86400 * 7)
    return resp


@app.get("/logout")
def logout():
    resp = RedirectResponse("/login", status_code=303)
    resp.delete_cookie("gw_session")
    return resp


def generate_totp_svg(secret: str) -> str:
    uri = pyotp.TOTP(secret).provisioning_uri(name=AUTH_USER, issuer_name=APP_TITLE)
    img = qrcode.make(uri, image_factory=qrcode.image.svg.SvgPathImage, box_size=6)
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue().decode("utf-8")


@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request, tab: str = "logs", page: int = 1, lang: Optional[str] = None):
    if not is_authenticated(request):
        return RedirectResponse("/login", status_code=303)

    cur_lang = get_cur_lang(request, lang)
    t = TRANSLATIONS[cur_lang]

    page = max(1, page)
    per_page = 50
    offset = (page - 1) * per_page

    now = datetime.now()
    today_prefix = now.strftime("%Y-%m-%d")
    month_prefix = now.strftime("%Y-%m")
    week_cutoff = (now - timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S")

    conn = get_db()
    total_logs = conn.execute("SELECT COUNT(*) FROM logs").fetchone()[0]
    total_pages = max(1, (total_logs + per_page - 1) // per_page)
    if page > total_pages:
        page = total_pages
        offset = (page - 1) * per_page

    logs = conn.execute("SELECT * FROM logs ORDER BY id DESC LIMIT ? OFFSET ?", (per_page, offset)).fetchall()
    routes = conn.execute("SELECT * FROM routes ORDER BY mode, source_email").fetchall()

    archived_total = conn.execute("SELECT COALESCE(SUM(sent_count), 0) FROM stats_archive").fetchone()[0]
    sent_logs_total = conn.execute("SELECT COUNT(*) FROM logs WHERE status IN ('SENT','SPLIT_SENT','COMPRESSED_SENT')").fetchone()[0]
    stats_total = archived_total + sent_logs_total
    stats_month = conn.execute(
        "SELECT COUNT(*) FROM logs WHERE status IN ('SENT','SPLIT_SENT','COMPRESSED_SENT') AND ts LIKE ?",
        (f"{month_prefix}%",),
    ).fetchone()[0]
    stats_today = conn.execute(
        "SELECT COUNT(*) FROM logs WHERE status IN ('SENT','SPLIT_SENT','COMPRESSED_SENT') AND ts LIKE ?",
        (f"{today_prefix}%",),
    ).fetchone()[0]

    stats_quar = conn.execute("SELECT COUNT(*) FROM logs WHERE status = 'QUARANTINE'").fetchone()[0]
    stats_split = conn.execute("SELECT COUNT(*) FROM logs WHERE status IN ('SPLIT_SENT','COMPRESSED_SENT')").fetchone()[0]

    archive_map = {
        r["recipient"]: r["sent_count"]
        for r in conn.execute("SELECT recipient, sent_count FROM stats_archive").fetchall()
    }
    mailbox_stats_html = ""
    sum_day = sum_week = sum_month = sum_all = 0
    for r in routes:
        mbox = r["source_email"]
        c_day = conn.execute(
            "SELECT COUNT(*) FROM logs WHERE lower(recipient)=lower(?) AND status IN ('SENT','SPLIT_SENT','COMPRESSED_SENT') AND ts LIKE ?",
            (mbox, f"{today_prefix}%"),
        ).fetchone()[0]
        c_week = conn.execute(
            "SELECT COUNT(*) FROM logs WHERE lower(recipient)=lower(?) AND status IN ('SENT','SPLIT_SENT','COMPRESSED_SENT') AND ts >= ?",
            (mbox, week_cutoff),
        ).fetchone()[0]
        c_month = conn.execute(
            "SELECT COUNT(*) FROM logs WHERE lower(recipient)=lower(?) AND status IN ('SENT','SPLIT_SENT','COMPRESSED_SENT') AND ts LIKE ?",
            (mbox, f"{month_prefix}%"),
        ).fetchone()[0]
        c_all = archive_map.get(mbox.lower(), 0) + conn.execute(
            "SELECT COUNT(*) FROM logs WHERE lower(recipient)=lower(?) AND status IN ('SENT','SPLIT_SENT','COMPRESSED_SENT')",
            (mbox,),
        ).fetchone()[0]
        sum_day += c_day
        sum_week += c_week
        sum_month += c_month
        sum_all += c_all
        mailbox_stats_html += f"""
        <tr>
          <td><b>{mbox}</b><br><small style="color:#64748b">{r['label']}</small></td>
          <td><b>{c_day}</b></td>
          <td><b>{c_week}</b></td>
          <td><b>{c_month}</b></td>
          <td><b style="color:#16a34a">{c_all}</b></td>
        </tr>"""
    mailbox_stats_html += f"""
        <tr style="background:#f1f5f9;font-weight:700">
          <td>{t['th_total_row']}</td>
          <td>{sum_day}</td>
          <td>{sum_week}</td>
          <td>{sum_month}</td>
          <td style="color:#16a34a">{sum_all}</td>
        </tr>"""

    conn.close()
    st = get_settings()

    prev_btn = f'<a href="/?tab=logs&page={page-1}" class="btn-sm btn-gray">{t["prev_page"]}</a>' if page > 1 else ""
    next_btn = f'<a href="/?tab=logs&page={page+1}" class="btn-sm btn-gray">{t["next_page"]}</a>' if page < total_pages else ""
    pager_html = f"""
    <div style="display:flex;justify-content:space-between;align-items:center;margin-top:16px;font-size:13px;color:#475569">
      <div>{t['page_info'].format(page=page, pages=total_pages, total=total_logs)}</div>
      <div style="display:flex;gap:8px">{prev_btn} {next_btn}</div>
    </div>"""

    rows_html = ""
    for l in logs:
        badge_color = {
            "SENT": "#10b981",
            "SPLIT_SENT": "#3b82f6",
            "COMPRESSED_SENT": "#8b5cf6",
            "QUARANTINE": "#ef4444",
            "IGNORED": "#6b7280",
        }.get(l["status"], "#6b7280")
        actions = ""
        if l["quarantine_id"] and os.path.exists(os.path.join(QUARANTINE_DIR, l["quarantine_id"], "original.eml")):
            actions += (
                f'<a href="/retry/{l["id"]}" class="btn-sm btn-blue">{t["btn_retry"]}</a> '
                f'<a href="/download/{l["quarantine_id"]}" class="btn-sm btn-gray">{t["btn_eml"]}</a> '
            )
        if l["status"] == "QUARANTINE":
            actions += f'<a href="/delete_log/{l["id"]}" class="btn-sm" style="background:#ef4444">{t["btn_delete"]}</a>'
        rows_html += f"""
        <tr>
          <td>{l['ts']}</td>
          <td><b>{l['recipient']}</b><br><small style="color:#64748b">{l['sender']}</small></td>
          <td>{l['subject']}</td>
          <td>{l['size_mb']} {t['mb_unit']} ({l['att_count']} {t['files_unit']})</td>
          <td><span class="badge" style="background:{badge_color}">{l['status']}</span><br><small>{l['details'] or ''}</small></td>
          <td>{actions}</td>
        </tr>"""

    routes_html = ""
    for r in routes:
        mode_info = f"IMAP (UID: {r['last_uid']})" if r["mode"] == "imap" else f"SMTP (:{SMTP_LISTEN_PORT})"
        err_html = f'<br><small style="color:#ef4444">{r["last_error"]}</small>' if r["last_error"] else ""
        routes_html += f"""
        <tr>
          <td><b>{r['source_email']}</b></td>
          <td><code>{r['target_email']}</code></td>
          <td>{mode_info}{err_html}</td>
          <td>{r['label']}</td>
          <td>{t['status_active'] if r['enabled'] else t['status_off']}</td>
          <td><a href="/toggle_route/{r['source_email']}" class="btn-sm btn-gray">{t['btn_toggle']}</a></td>
        </tr>"""

    smtp_configured = f"{t['smtp_ok']} ({st['smtp_host']})" if st["smtp_host"] else t["smtp_missing"]

    totp_on = st.get("totp_enabled", "0") == "1"
    if totp_on:
        tfa_block = f"""
        <hr style="border-color:#e2e8f0;margin:24px 0">
        <h3>{t['tfa_title']}</h3>
        <p style="color:#10b981;font-weight:600">{t['tfa_active']}</p>
        <form method="post" action="/disable_2fa"><button type="submit" style="background:#ef4444">{t['tfa_btn_disable']}</button></form>
        """
    else:
        qr_svg = generate_totp_svg(st["totp_secret"])
        tfa_block = f"""
        <hr style="border-color:#e2e8f0;margin:24px 0">
        <h3>{t['tfa_title']}</h3>
        <p>{t['tfa_setup_hint']}</p>
        <div style="display:flex;gap:24px;align-items:center;flex-wrap:wrap">
          <div style="background:#fff;padding:12px;border-radius:8px;border:1px solid #cbd5e1;display:inline-block">{qr_svg}</div>
          <div style="max-width:340px">
            <div style="margin-bottom:12px;font-size:13px;color:#475569">{t['tfa_secret_lbl']} <code style="color:#0f172a;background:#e2e8f0;padding:2px 6px;border-radius:4px">{st['totp_secret']}</code></div>
            <form method="post" action="/enable_2fa">
              <label>{t['login_otp']}</label>
              <input type="text" name="otp_code" inputmode="numeric" pattern="[0-9]*" maxlength="6" required>
              <button type="submit">{t['tfa_btn_enable']}</button>
            </form>
          </div>
        </div>
        """

    lang_switcher = (
        f'<div class="lang-switch">'
        f'<a href="/set_lang/de?tab={tab}" class="lang-btn {"active" if cur_lang=="de" else ""}">DE</a>'
        f'<a href="/set_lang/en?tab={tab}" class="lang-btn {"active" if cur_lang=="en" else ""}">EN</a>'
        f'<a href="/set_lang/ru?tab={tab}" class="lang-btn {"active" if cur_lang=="ru" else ""}">RU</a>'
        f'<a href="/logout" class="lang-btn" style="margin-left:8px;border-color:#ef4444;color:#dc2626">{t["logout"]}</a>'
        f'</div>'
    )
    logo_html = '<div class="logo-bottom"><img src="/logo.png" alt="Logo"></div>' if os.path.exists(LOGO_PATH) else ""

    return f"""<!DOCTYPE html>
<html lang="{cur_lang}">
<head>
<meta charset="utf-8">
<title>{APP_TITLE}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #f8fafc; color: #0f172a; margin: 0; padding: 24px; min-height: 100vh; display: flex; flex-direction: column; box-sizing: border-box; }}
  .container {{ max-width: 1240px; width: 100%; margin: 0 auto; flex: 1; }}
  .logo-bottom {{ text-align: center; padding: 28px 0 8px; }}
  .logo-bottom img {{ max-width: 340px; width: 65vw; height: auto; mix-blend-mode: multiply; opacity: 0.90; }}
  .topbar {{ display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 16px; }}
  h1 {{ margin: 0 0 8px; font-size: 24px; color: #0f172a; }}
  .sub {{ color: #475569; font-size: 14px; }}
  .lang-switch {{ display: flex; gap: 6px; }}
  .lang-btn {{ padding: 6px 12px; border-radius: 6px; text-decoration: none; font-size: 12px; font-weight: 700; color: #334155; background: #ffffff; border: 1px solid #cbd5e1; }}
  .lang-btn.active {{ background: #16a34a; color: #fff; border-color: #16a34a; }}
  .cards {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; margin-bottom: 24px; }}
  .card {{ background: #ffffff; padding: 16px; border-radius: 10px; border: 1px solid #cbd5e1; box-shadow: 0 2px 8px rgba(15,23,42,0.04); }}
  .card .val {{ font-size: 28px; font-weight: 700; margin-top: 6px; }}
  .tabs {{ display: flex; gap: 10px; margin-bottom: 16px; }}
  .tab {{ padding: 10px 18px; border-radius: 8px; text-decoration: none; color: #334155; background: #ffffff; border: 1px solid #cbd5e1; font-weight: 500; }}
  .tab.active {{ background: #16a34a; color: #fff; border-color: #16a34a; }}
  .panel {{ background: #ffffff; border-radius: 10px; border: 1px solid #cbd5e1; padding: 20px; overflow-x: auto; box-shadow: 0 4px 16px rgba(15,23,42,0.05); }}
  table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
  th, td {{ text-align: left; padding: 12px 10px; border-bottom: 1px solid #e2e8f0; }}
  th {{ color: #475569; font-weight: 600; }}
  .badge {{ padding: 3px 8px; border-radius: 6px; font-size: 11px; font-weight: 700; color: #fff; display: inline-block; }}
  .btn-sm {{ padding: 4px 8px; border-radius: 5px; font-size: 12px; text-decoration: none; color: #fff; display: inline-block; }}
  .btn-blue {{ background: #2563eb; }}
  .btn-gray {{ background: #64748b; }}
  input, select {{ background: #ffffff; border: 1px solid #cbd5e1; color: #0f172a; padding: 8px 12px; border-radius: 6px; width: 100%; box-sizing: border-box; margin-top: 4px; margin-bottom: 12px; }}
  button {{ background: #16a34a; color: #fff; border: none; padding: 10px 18px; border-radius: 6px; cursor: pointer; font-weight: 600; }}
  button:hover {{ background: #15803d; }}
  .grid2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }}
  label {{ font-size: 13px; font-weight: 600; color: #334155; }}
  .footer {{ text-align: center; padding: 20px 10px 4px; font-size: 11px; color: #64748b; }}
</style>
</head>
<body>
<div class="container">
  <div class="topbar">
    <div>
      <h1>📨 {APP_TITLE}</h1>
      <div class="sub">{t['subtitle']} <b>{smtp_configured}</b></div>
    </div>
    {lang_switcher}
  </div>

  <div class="cards">
    <div class="card">
      <div>{t['card_sent']}</div>
      <div class="val" style="color:#10b981;font-size:24px">{stats_total} / {stats_month} / {stats_today}</div>
      <div style="font-size:11px;color:#64748b;margin-top:4px">{t['card_sent_sub']}</div>
    </div>
    <div class="card"><div>{t['card_split']}</div><div class="val" style="color:#3b82f6">{stats_split}</div></div>
    <div class="card"><div>{t['card_quar']}</div><div class="val" style="color:#ef4444">{stats_quar}</div></div>
    <div class="card"><div>{t['card_routes']}</div><div class="val">{len([r for r in routes if r['enabled']])} / {len(routes)}</div></div>
  </div>

  <div class="tabs">
    <a href="/?tab=logs" class="tab {'active' if tab=='logs' else ''}">{t['tab_logs']}</a>
    <a href="/?tab=stats" class="tab {'active' if tab=='stats' else ''}">{t['tab_stats']}</a>
    <a href="/?tab=routes" class="tab {'active' if tab=='routes' else ''}">{t['tab_routes']} ({len(routes)})</a>
    <a href="/?tab=settings" class="tab {'active' if tab=='settings' else ''}">{t['tab_settings']}</a>
  </div>

  <div class="panel">
    {f'''
    <table>
      <thead><tr><th>{t['th_time']}</th><th>{t['th_sender_rcpt']}</th><th>{t['th_subject']}</th><th>{t['th_size']}</th><th>{t['th_status']}</th><th>{t['th_actions']}</th></tr></thead>
      <tbody>{rows_html or f'<tr><td colspan="6" style="text-align:center;color:#64748b">{t["no_logs"]}</td></tr>'}</tbody>
    </table>
    {pager_html}
    ''' if tab == 'logs' else ''}

    {f'''
    <h3 style="margin-top:0">{t['stats_title']}</h3>
    <table>
      <thead><tr><th>{t['th_mailbox']}</th><th>{t['th_day']}</th><th>{t['th_week']}</th><th>{t['th_month']}</th><th>{t['th_all']}</th></tr></thead>
      <tbody>{mailbox_stats_html}</tbody>
    </table>
    ''' if tab == 'stats' else ''}

    {f'''
    <table>
      <thead><tr><th>{t['th_in_addr']}</th><th>{t['th_out_addr']}</th><th>{t['th_mode']}</th><th>{t['th_branch']}</th><th>{t['th_status']}</th><th></th></tr></thead>
      <tbody>{routes_html}</tbody>
    </table>
    <hr style="border-color:#e2e8f0;margin:20px 0">
    <h3>{t['add_route_title']}</h3>
    <form method="post" action="/add_route" class="grid2">
      <div><label>{t['lbl_in_email']}</label><input name="source_email" placeholder="invoices@example.com" required></div>
      <div><label>{t['lbl_out_email']}</label><input name="target_email" placeholder="uuid@uploadmail.datev.de" required></div>
      <div><label>{t['lbl_mode']}</label>
        <select name="mode">
          <option value="imap">IMAP Polling</option>
          <option value="smtp">SMTP (:{SMTP_LISTEN_PORT})</option>
        </select>
      </div>
      <div><label>{t['lbl_imap_host']}</label><input name="imap_host" value="imap.gmail.com"></div>
      <div><label>{t['lbl_app_pass']}</label><input type="password" name="app_pass" placeholder="16-char App Password"></div>
      <div><label>{t['lbl_desc']}</label><input name="label" placeholder="{t['ph_branch']}"></div>
      <div style="display:flex;align-items:flex-end;padding-bottom:12px"><button type="submit">{t['btn_save_route']}</button></div>
    </form>
    ''' if tab == 'routes' else ''}

    {f'''
    <form method="post" action="/save_settings">
      <div class="grid2">
        <div><label>{t['lbl_smtp_host']}</label><input name="smtp_host" value="{st['smtp_host']}" required></div>
        <div><label>{t['lbl_smtp_port']}</label><input name="smtp_port" value="{st['smtp_port']}" required></div>
        <div><label>{t['lbl_smtp_tls']}</label>
          <select name="smtp_tls">
            <option value="ssl" {'selected' if st['smtp_tls']=='ssl' else ''}>{t['opt_ssl']}</option>
            <option value="starttls" {'selected' if st['smtp_tls']=='starttls' else ''}>{t['opt_starttls']}</option>
          </select>
        </div>
        <div><label>{t['lbl_smtp_from']}</label><input name="smtp_from" value="{st['smtp_from']}"></div>
        <div><label>{t['lbl_smtp_user']}</label><input name="smtp_user" value="{st['smtp_user']}"></div>
        <div><label>{t['lbl_smtp_pass']}</label><input type="password" name="smtp_pass" value="{st['smtp_pass']}"></div>
        <div><label>{t['lbl_max_mb']}</label><input name="max_size_mb" value="{st['max_size_mb']}"></div>
        <div><label>{t['lbl_poll_sec']}</label><input name="poll_interval_sec" value="{st['poll_interval_sec']}"></div>
        <div><label>{t['lbl_alert_email']}</label><input name="alert_email" value="{st['alert_email']}"></div>
        <div><label>{t['lbl_tg_token']}</label><input name="tg_bot_token" value="{st['tg_bot_token']}"></div>
        <div><label>{t['lbl_tg_chat']}</label><input name="tg_chat_id" value="{st['tg_chat_id']}"></div>
      </div>
      <button type="submit">{t['btn_save_settings']}</button>
      <a href="/test_alerts" class="btn-sm btn-blue" style="padding:10px 16px;margin-left:10px">{t['btn_test_alerts']}</a>
    </form>
    {tfa_block}
    ''' if tab == 'settings' else ''}
  </div>
</div>
{logo_html}
<div class="footer">{t['footer']}</div>
</body>
</html>"""


@app.post("/save_settings")
def save_settings(
    request: Request,
    smtp_host: str = Form(""),
    smtp_port: str = Form("465"),
    smtp_tls: str = Form("ssl"),
    smtp_from: str = Form(""),
    smtp_user: str = Form(""),
    smtp_pass: str = Form(""),
    max_size_mb: str = Form("18"),
    poll_interval_sec: str = Form("60"),
    alert_email: str = Form(""),
    tg_bot_token: str = Form(""),
    tg_chat_id: str = Form(""),
):
    if not is_authenticated(request):
        return RedirectResponse("/login", status_code=303)
    conn = get_db()
    updates = {
        "smtp_host": smtp_host.strip(),
        "smtp_port": smtp_port.strip(),
        "smtp_tls": smtp_tls.strip(),
        "smtp_from": smtp_from.strip(),
        "smtp_user": smtp_user.strip(),
        "smtp_pass": smtp_pass,
        "max_size_mb": max_size_mb.strip(),
        "poll_interval_sec": poll_interval_sec.strip(),
        "alert_email": alert_email.strip(),
        "tg_bot_token": tg_bot_token.strip(),
        "tg_chat_id": tg_chat_id.strip(),
    }
    for k, v in updates.items():
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (k, v))
    conn.commit()
    conn.close()
    return RedirectResponse("/?tab=settings", status_code=303)


@app.post("/add_route")
def add_route(
    request: Request,
    source_email: str = Form(...),
    target_email: str = Form(...),
    mode: str = Form("imap"),
    imap_host: str = Form("imap.gmail.com"),
    app_pass: str = Form(""),
    label: str = Form(""),
):
    if not is_authenticated(request):
        return RedirectResponse("/login", status_code=303)
    conn = get_db()
    clean_pw = app_pass.replace(" ", "").strip()
    conn.execute(
        """INSERT INTO routes (source_email, target_email, label, enabled, mode, imap_host, app_pass)
           VALUES (?, ?, ?, 1, ?, ?, ?)
           ON CONFLICT(source_email) DO UPDATE SET
             target_email=excluded.target_email,
             label=excluded.label,
             mode=excluded.mode,
             imap_host=excluded.imap_host,
             app_pass=CASE WHEN excluded.app_pass != '' THEN excluded.app_pass ELSE routes.app_pass END""",
        (source_email.strip().lower(), target_email.strip().lower(), label.strip(), mode.strip(), imap_host.strip(), clean_pw),
    )
    conn.commit()
    conn.close()
    return RedirectResponse("/?tab=routes", status_code=303)


@app.get("/toggle_route/{source_email}")
def toggle_route(request: Request, source_email: str):
    if not is_authenticated(request):
        return RedirectResponse("/login", status_code=303)
    conn = get_db()
    conn.execute("UPDATE routes SET enabled = 1 - enabled WHERE source_email = ?", (source_email,))
    conn.commit()
    conn.close()
    return RedirectResponse("/?tab=routes", status_code=303)


@app.get("/download/{q_id}")
def download_eml(request: Request, q_id: str):
    if not is_authenticated(request):
        return RedirectResponse("/login", status_code=303)
    path = os.path.join(QUARANTINE_DIR, q_id, "original.eml")
    if not os.path.exists(path):
        raise HTTPException(404, "File not found")
    return FileResponse(path, filename=f"{q_id}.eml")


@app.get("/delete_log/{log_id}")
def delete_log(request: Request, log_id: int):
    if not is_authenticated(request):
        return RedirectResponse("/login", status_code=303)
    conn = get_db()
    row = conn.execute("SELECT quarantine_id FROM logs WHERE id = ?", (log_id,)).fetchone()
    if row and row["quarantine_id"]:
        q_dir = os.path.join(QUARANTINE_DIR, row["quarantine_id"])
        if os.path.exists(q_dir):
            shutil.rmtree(q_dir, ignore_errors=True)
    conn.execute("DELETE FROM logs WHERE id = ?", (log_id,))
    conn.commit()
    conn.close()
    return RedirectResponse("/?tab=logs", status_code=303)


@app.get("/retry/{log_id}")
def retry_send(request: Request, log_id: int):
    if not is_authenticated(request):
        return RedirectResponse("/login", status_code=303)
    conn = get_db()
    row = conn.execute("SELECT * FROM logs WHERE id = ?", (log_id,)).fetchone()
    conn.close()
    if not row or not row["quarantine_id"]:
        return RedirectResponse("/?tab=logs", status_code=303)
    q_dir = os.path.join(QUARANTINE_DIR, row["quarantine_id"])
    eml_path = os.path.join(q_dir, "original.eml")
    if os.path.exists(eml_path):
        with open(eml_path, "rb") as f:
            raw = f.read()
        process_email(raw, row["sender"], [row["recipient"]], via_imap=False)
    return RedirectResponse("/?tab=logs", status_code=303)


@app.post("/enable_2fa")
def enable_2fa(request: Request, otp_code: str = Form(...)):
    if not is_authenticated(request):
        return RedirectResponse("/login", status_code=303)
    st = get_settings()
    if pyotp.TOTP(st["totp_secret"]).verify(otp_code.strip(), valid_window=1):
        conn = get_db()
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('totp_enabled', '1')")
        conn.commit()
        conn.close()
    return RedirectResponse("/?tab=settings", status_code=303)


@app.post("/disable_2fa")
def disable_2fa(request: Request):
    if not is_authenticated(request):
        return RedirectResponse("/login", status_code=303)
    conn = get_db()
    conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('totp_enabled', '0')")
    conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('totp_secret', ?)", (pyotp.random_base32(),))
    conn.commit()
    conn.close()
    return RedirectResponse("/?tab=settings", status_code=303)


@app.get("/test_alerts")
def test_alerts(request: Request):
    if not is_authenticated(request):
        return RedirectResponse("/login", status_code=303)
    notify_problem(
        "test@supplier.example",
        "invoices@example.com",
        "Test Alert DATEV Gateway",
        0.5,
        "Notification system test (Telegram + Email).",
        "If you see this message, alerts are working properly!",
        "TEST",
    )
    return RedirectResponse("/?tab=settings", status_code=303)


def start_smtp():
    controller = Controller(
        GatewayHandler(),
        hostname="0.0.0.0",
        port=SMTP_LISTEN_PORT,
        data_size_limit=104857600,
    )
    controller.start()
    print(f"SMTP Gateway listening on 0.0.0.0:{SMTP_LISTEN_PORT} (limit 100 MB)")


if __name__ == "__main__":
    init_db()
    if ENABLE_SMTP_SERVER:
        start_smtp()
    t = threading.Thread(target=imap_poller_loop, daemon=True)
    t.start()
    uvicorn.run(app, host="0.0.0.0", port=WEB_PORT)
