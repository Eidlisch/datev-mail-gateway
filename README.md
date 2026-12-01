# 📨 DATEV Mail Gateway

**Language / Sprache / Язык:** [🇬🇧 English](README.md) | [🇩🇪 Deutsch](README.de.md) | [🇷🇺 Русский](README.ru.md)

A lightweight, self-hosted **Mail-to-DATEV Gateway** designed for businesses using **DATEV Unternehmen online** (`@uploadmail.datev.de`).

## 💡 Why This Project Exists

Germany's **DATEV** accounting service offers automatic document and invoice upload (`@uploadmail.datev.de` for PDF, JPG, XML, etc.), but you cannot simply send documents from anywhere:
- DATEV requires sending only from specific authorized mailboxes to specific unique DATEV upload addresses.
- Standard forwarding rules in Gmail / Google Workspace quickly run into **infinite mail loops** (because DATEV replies with status reports about invalid formats, duplicates, or errors, which Gmail forwards right back into DATEV) and fail on large attachments (> 20 MB).

Solving this reliably with pure Gmail filters proved difficult, which led to creating this dedicated self-hosted gateway.

---

## ✨ Key Features

- **Dual Mode (IMAP Polling + Optional SMTP :25):**
  - Polls multiple mailboxes via IMAP (`BODY.PEEK[]` — leaves read/unread flags untouched).
  - **Safe Baseline Initialization:** On first startup for a new mailbox, records the current `UIDNEXT` so historical emails are **never** re-sent to DATEV.
  - Sends to DATEV using each mailbox's own SMTP credentials (App Password) or a fallback SMTP server.
- **DATEV Document Filter:**
  - Accepts **PDF (including ZUGFeRD)**, **XML (including XRechnung)**, **JPG / JPEG / PNG / TIF / TIFF / GIF**.
  - Automatically skips tiny inline email signature icons (`< 15 KB`).
- **Smart Size-Limit Handling (Solves DATEV's 20 MB Limit):**
  - **Auto-Split:** If an email contains multiple attachments exceeding the limit (default `18 MB`), it automatically splits them into separate emails (`[Part 1/N]`).
  - **Auto-Compress:** If a single PDF exceeds the limit, it automatically compresses it using **Ghostscript** (`-dPDFSETTINGS=/ebook`).
- **Loop & Bounce Protection:**
  - Automatically detects `Mail Delivery Subsystem`, `mailer-daemon`, `multipart/report`, and `DATEV Unternehmen online` status/error replies to prevent infinite forwarding loops.
- **Quarantine & Instant Alerts:**
  - Successfully forwarded emails are **not stored** on disk.
  - Failed or oversized emails are saved in Quarantine (`Retry` / `Download .EML` / `Delete`) and trigger instant **Telegram** + **Email** alerts with the error reason.
- **Web Dashboard & Security:**
  - Multilingual UI (**DE / EN / RU**, German by default).
  - Paginated Mail Log (50 entries per page, **90-day / 3-month retention** with archived lifetime counters).
  - Per-mailbox statistics (**Today**, **Week**, **Month**, **Since Start**).
  - Login authentication + built-in **TOTP 2FA** (Google Authenticator / Bitwarden QR code).
  - Optional custom company logo (`/data/logo.png`).

---

## 🚀 Quick Start (Docker Compose)

```bash
git clone https://github.com/<your-username>/datev-mail-gateway.git
cd datev-mail-gateway
cp .env.example .env
# Edit .env and set ADMIN_EMAIL and ADMIN_PASSWORD
docker compose up -d
```

Open `http://localhost:8080`, log in with your `ADMIN_EMAIL` / `ADMIN_PASSWORD`, then:
1. Go to **Routes & IMAP** to add your source mailboxes (`invoices@yourdomain.de`), App Passwords, and target `@uploadmail.datev.de` addresses.
2. Go to **SMTP & Alerts** to configure Telegram / Email alerts and enable **2FA** by scanning the QR code.
3. *(Optional)* Place a PNG logo at `./data/logo.png` to display your company logo on the dashboard.

---

## 📸 Screenshots

### Mail Log & Delivery Status
![Mail Log](screenshots/screenshot-logs.png)

### Per-Mailbox Statistics
![Mailbox Statistics](screenshots/screenshot-stats.png)

### Login & 2FA
![Login with 2FA](screenshots/screenshot-login.png)

---

## 📄 License

MIT License — developed by Alexander Eidlish.
