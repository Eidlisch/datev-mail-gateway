# 📨 DATEV Mail Gateway

**Sprache / Language / Язык:** [🇬🇧 English](README.md) | [🇩🇪 Deutsch](README.de.md) | [🇷🇺 Русский](README.ru.md)

Ein schlankes, selbstgehostetes **E-Mail-zu-DATEV-Gateway** für Unternehmen, die **DATEV Unternehmen online** (`@uploadmail.datev.de`) nutzen.

## 💡 Warum dieses Projekt entstanden ist

Der deutsche Buchhaltungsdienst **DATEV** bietet einen automatischen Beleg- und Rechnungsupload per E-Mail (`@uploadmail.datev.de` für PDF, JPG, XML usw.), erlaubt jedoch keinen beliebigen Direktversand:
- Der Versand muss zwingend von bestimmten freigegebenen Absender-Postfächern an die jeweils von DATEV vergebenen Upload-Adressen erfolgen.
- Mit klassischen Weiterleitungsregeln in Gmail / Google Workspace entstehen dabei schnell **Endlosschleifen** (da DATEV Fehler-, Format- und Duplikatsberichte zurücksendet, die Gmail sofort wieder an DATEV weiterleitet) sowie Abbrüche bei zu großen Anhängen (> 20 MB).

Da sich dies mit reinen Gmail-Mitteln kaum sauber ohne Schleifen lösen ließ, ist dieses eigene Gateway-Projekt entstanden.

---

## ✨ Funktionen

- **Dual-Modus (IMAP-Abruf + optionaler SMTP-Empfang auf Port 25):**
  - Fragt beliebig viele Postfächer per IMAP ab (`BODY.PEEK[]` — der Gelesen/Ungelesen-Status bleibt unverändert).
  - **Sichere Erstinitialisierung:** Beim ersten Start eines neuen Postfachs wird die aktuelle `UIDNEXT` gespeichert, sodass **keine alten Bestands-E-Mails** versehentlich erneut an DATEV gesendet werden.
  - Der Versand an DATEV erfolgt direkt über die jeweiligen Zugangsdaten (App-Passwort) des Postfachs oder über einen Standard-SMTP-Server.
- **DATEV-Belegfilter:**
  - Akzeptiert **PDF (inkl. ZUGFeRD)**, **XML (inkl. XRechnung)**, **JPG / JPEG / PNG / TIF / TIFF / GIF**.
  - Ignoriert kleine Inline-Signaturbilder (`< 15 KB`).
- **Intelligente Größenoptimierung (löst das 20-MB-Limit von DATEV):**
  - **Automatisches Aufteilen:** Enthält eine E-Mail mehrere Anhänge über dem Limit (Standard `18 MB`), werden diese automatisch auf mehrere E-Mails aufgeteilt (`[Part 1/N]`).
  - **PDF-Komprimierung:** Überschreitet eine einzelne PDF-Datei das Limit, wird sie automatisch über **Ghostscript** (`-dPDFSETTINGS=/ebook`) komprimiert.
- **Schutz vor E-Mail-Schleifen (Loop-Schutz):**
  - Erkennt automatisch `Mail Delivery Subsystem`, `mailer-daemon`, `multipart/report` sowie Status-/Fehlermeldungen von `DATEV Unternehmen online`, um Endlosschleifen zuverlässig zu verhindern.
- **Quarantäne & Sofort-Alarme:**
  - Erfolgreich zugestellte E-Mails werden **nicht** auf der Festplatte gespeichert.
  - Fehlgeschlagene oder zu große E-Mails landen in der Quarantäne (**Wiederholen** / **.EML herunterladen** / **Löschen**) und lösen sofortige **Telegram-** und **E-Mail-Benachrichtigungen** aus.
- **Web-Dashboard & Sicherheit:**
  - Dreisprachige Oberfläche (**DE / EN / RU**, standardmäßig Deutsch).
  - Protokoll mit Seitenumbruch (50 Einträge pro Seite, **3 Monate / 90 Tage Aufbewahrung** bei dauerhaft archivierten Gesamtzählern).
  - Versandstatistik pro Postfach (**Heute**, **Woche**, **Dieser Monat**, **Seit Start**).
  - Login-Schutz + integrierte **TOTP-2FA** (Google Authenticator / Bitwarden QR-Code).
  - Optionales eigenes Firmenlogo unter `/data/logo.png`.

---

## 🚀 Schnellstart (Docker Compose)

```bash
git clone https://github.com/<your-username>/datev-mail-gateway.git
cd datev-mail-gateway
cp .env.example .env
# .env bearbeiten und ADMIN_EMAIL sowie ADMIN_PASSWORD festlegen
docker compose up -d
```

Öffnen Sie `http://localhost:8080`, melden Sie sich mit `ADMIN_EMAIL` / `ADMIN_PASSWORD` an und richten Sie alles im Browser ein:
1. Unter **Routen & IMAP** Ihre Quell-Postfächer, App-Passwörter und Zieladressen (`@uploadmail.datev.de`) hinterlegen.
2. Unter **SMTP & Benachrichtigungen** Telegram-/E-Mail-Alarme eintragen und **2FA** per QR-Code aktivieren.
3. *(Optional)* Eigenes Logo als `./data/logo.png` ablegen.

---

## 📸 Screenshots

### E-Mail-Protokoll & Versandstatus
![E-Mail-Protokoll](screenshots/screenshot-logs.png)

### Versandstatistik nach Postfach
![Statistik](screenshots/screenshot-stats.png)

### Anmeldung & 2FA
![Anmeldung mit 2FA](screenshots/screenshot-login.png)

---

## 📄 Lizenz

MIT License — entwickelt von Alexander Eidlish.
