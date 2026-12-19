# 🛰️ FirmenRadar-Proxmox

**Handelsregister-Recherche & Firmenanalyse als One-Click-LXC für Proxmox VE.**

FirmenRadar durchsucht das gemeinsame Registerportal der Länder ([handelsregister.de](https://www.handelsregister.de/)) nach Firmennamen und Schlagwörtern, zeigt Treffer mit Registergericht, Registernummer, Status, Dokumenten und Historie und speichert alles lokal in SQLite. Beobachtete Firmen werden automatisch auf Änderungen geprüft – und aus den gesammelten Daten entstehen interaktive Diagramme (ECharts) zu Bundesländern, Registergerichten, Registerarten, Rechtsformen, Status und Verlauf.

| | |
|---|---|
| **Container** | Debian 13 (Fallback 12), unprivileged, 2 vCPU · 2048 MB RAM · 8 GB Disk (Default) |
| **Dienst** | FastAPI + uvicorn als systemd-Service `firmenradar`, Web-UI/API auf Port **8790** |
| **Frontend** | React 18 + Vite + ECharts, wird beim Install im Container gebaut und von FastAPI ausgeliefert |
| **Daten** | SQLite unter `/var/lib/firmenradar/firmenradar.db` (bleibt bei `--update` erhalten) |
| **Datenquelle** | [bundesAPI/handelsregister](https://github.com/bundesAPI/handelsregister)-Dokumentation des POST-Formulars; eigener Parser für das JSF-Portal |
| **Kontingent** | Eingebaute Drosselung + Cache: 20 Live-Suchen/h (≈ 60 HTTP-Anfragen, Portal-Limit: max. 60 Abrufe/h) |
| **Modi** | Install / `--update` / `--status` / `--uninstall` / `--debug` / `--non-interactive` |

---

## Inhaltsverzeichnis

- [Schnellstart](#schnellstart)
- [Funktionen](#funktionen)
- [Datenquelle & Nutzungsordnung](#datenquelle--nutzungsordnung)
- [Ressourcen](#ressourcen)
- [Optionen](#optionen)
- [Wie der Installer arbeitet](#wie-der-installer-arbeitet)
- [Erste Schritte nach der Installation](#erste-schritte-nach-der-installation)
- [Update, Status, Deinstallieren](#update-status-deinstallieren)
- [Sicherheit & Backup](#sicherheit--backup)
- [Bekannte Stolpersteine & Grenzen](#bekannte-stolpersteine--grenzen)
- [Tests & Verifikation](#tests--verifikation)
- [Entwicklung & lokaler Start](#entwicklung--lokaler-start)
- [Lizenz](#lizenz)

---

## Schnellstart

Auf dem Proxmox-VE-Host als root (Proxmox 8/9, x86_64 oder arm64):

```bash
bash -c "$(wget -qLO - https://raw.githubusercontent.com/HatchetMan111/FirmenRadarServer/main/install/firmenradar.sh)"
```

Das Script prüft die Umgebung, wählt automatisch Storage (Thin-Pool bevorzugt) und ein zur Host-Architektur passendes Debian-Template, legt den LXC-Container an, installiert Python-Umgebung + Frontend-Build, richtet den systemd-Service ein und verifiziert Health-Check und Erreichbarkeit vom Host.

Ohne Rückfragen (Automation):

```bash
bash -c "$(wget -qLO - https://raw.githubusercontent.com/HatchetMan111/FirmenRadarServer/main/install/firmenradar.sh)" -- --non-interactive
```

Mit eigener ID, statischer IP und anderem Port (Optionen hinter dem schließenden Anführungszeichen):

```bash
bash -c "$(wget -qLO - https://raw.githubusercontent.com/HatchetMan111/FirmenRadarServer/main/install/firmenradar.sh)" \
  -- --id 210 --ip 192.168.1.50/24 --gateway 192.168.1.1 --port 8790
```

Am Ende zeigt der Installer **URL**, Root-Passwort und die nächsten Schritte. Beim ersten Browser-Aufruf wird das Admin-Passwort für die Weboberfläche festgelegt.

---

## Funktionen

- **Firmensuche im Registerportal**: Schlagwortsuche (alle Wörter / mindestens eins / exakter Firmenname), ähnlich lautende Schlagwörter (Kölner Phonetik), gelöschte Formen, Filter nach Bundesland, Registerart (HRA/HRB/GnR/PR/VR/GsR), Registergericht, Registernummer, Rechtsform, PLZ, Ort und Straße.
- **Treffer & Firmenprofil**: Registergericht, Registernummer, Sitz, Status, Dokumentarten (AD, CD, HD …), Historie (frühere Namen/Sitze), Notizen und Tags.
- **Beobachtungsliste**: Firmen dauerhaft beobachten; automatischer Abgleich im Hintergrund (Standard: alle 24 h, quota-schonend); Änderungserkennung für Status, Name, Sitz, Historie, Dokumente & Co. mit Änderungsprotokoll.
- **Dashboard & Auswertung**: ECharts-Diagramme zu Aktivität über Zeit, Bundesländern, Registergerichten, Registerarten, Status, Rechtsformen, Sitzen und Top-Suchbegriffen – inkl. Zeitraum-Filter (7/30/90 Tage) und CSV/JSON-Export.
- **Cache & Kontingent**: Wiederholte Suchen kommen aus dem Cache (Standard 24 h) und verbrauchen kein Portal-Kontingent. Live-Suchen werden über einen persistenten Token-Bucket begrenzt; erschöpfte Kontingente werden klar angezeigt.
- **Sicherheit**: Single-Admin-Login (PBKDF2-Hash, HttpOnly-Session-Cookie), geschützte API.
- **Modernes UI**: Dark/Light-Design, Sidebar am Desktop, Bottom-Navigation auf dem Smartphone, mobiletauglich bis 320 px, Demo-Daten zum Ausprobieren.

---

## Datenquelle & Nutzungsordnung

FirmenRadar nutzt **keine offizielle API** – das Registerportal ist eine JSF/PrimeFaces-Webanwendung. Eine Live-Suche besteht aus drei HTTP-Schritten (Startseite → erweiterte Suche → Suchergebnis), die der Parser in [`app/backend/firmenradar/portal.py`](app/backend/firmenradar/portal.py) ausführt.

Wichtig:

- Die **Nutzungsordnung des Registerportals** erlaubt **maximal 60 Abrufe pro Stunde** und untersagt Massenabfragen. FirmenRadar setzt deshalb:
  - **Standard-Kontingent 20 Live-Suchen/Stunde** (jede Live-Suche ≈ 3 HTTP-Anfragen → ca. 60 Abrufe/h). In den Einstellungen sind 1–60 Live-Suchen/h konfigurierbar; eine Live-Suche erzeugt immer 3 Anfragen, also nicht dauerhaft auf 60 stellen.
  - **24 h Cache** für identische Suchparameter (einstellbar 1–168 h). Cache-Treffer verbrauchen kein Kontingent.
  - **Watchlist-Prüfung** gestaffelt im Hintergrund (Standard alle 24 h, max. 2 Firmen pro Durchlauf, stoppt bei erschöpftem Kontingent).
  - **Retry mit Backoff** nur bei Verbindungsabbrüchen/5xx; keine Umgehung von Sperren oder Captchas.
- **Haftungshinweis**: Daten können veraltet oder unvollständig sein; maßgeblich ist der amtliche Registereintrag. FirmenRadar ist keine Rechts- oder Steuerberatung. Die Rechtsform-Kategorien in Diagrammen werden heuristisch aus dem Firmennamen abgeleitet.
- **Dokumente** (AD, CD, HD, DK, UT, VÖ, SI …) werden nur als Liste erfasst; der eigentliche Dokumentabruf/PDF-Download erfolgt im Registerportal (Phase 2).

---

## Ressourcen

| Lastprofil | vCPU | RAM | Disk | Bemerkung |
|---|---|---|---|---|
| **Default** | **2** | **2048 MB** | **8 GB** | Debian + Python-venv + Vite-Build (~1 GB) + SQLite-Daten |
| leicht (wenige Suchen) | 1 | 1536 MB | 6 GB | Build braucht kurzzeitig RAM |
| viele Daten/Exporte | 2 | 2048 MB | 16 GB | DB wächst nur langsam (Textdaten) |

- Swap-Default: 1024 MB (Puffer für `npm run build`).
- Die SQLite-Datenbank liegt in `/var/lib/firmenradar/` und überlebt `--update`. Vor `--uninstall` oder Neuaufsetzen ggf. exportieren (CSV/JSON in der UI) oder den Container per Proxmox-Backup sichern.

---

## Optionen

Optionen werden direkt hinter dem schließenden Anführungszeichen des Einzeilers angehängt (`... " --id 210`).

| Option | Default | Bedeutung |
|---|---|---|
| `--id ID` | nächste freie ab 200 | Container-ID (prüft `pct` **und** `qm`) |
| `--hostname NAME` | `firmenradar` | Container-Hostname |
| `--storage NAME` | automatisch | Storage fürs rootfs (Thin-Pool zuerst) |
| `--rootfs GB` | `8` | Disk-Größe in GB (mind. 4) |
| `--cores N` | `2` | vCPUs |
| `--memory MB` | `2048` | RAM in MB |
| `--swap MB` | `1024` | Swap in MB |
| `--bridge BR` | `vmbr0` | Netzwerk-Bridge |
| `--ip CIDR` | `dhcp` | statische IP, z. B. `192.168.1.50/24` |
| `--gateway GW` | – | Gateway (Pflicht bei statischer IP) |
| `--password PW` | automatisch generiert | Root-Passwort des CTs |
| `--sshkey PFAD\|URL` | – | Public-Key für SSH-Login als root |
| `--port PORT` | `8790` | Web-UI/API-Port (≥ 1024) |
| `--tz ZONE` | `Europe/Berlin` | Zeitzone im Container |
| `--privileged` | aus | Privileged Container (nicht empfohlen) |
| `--unprivileged` | an | Unprivileged Container (Default) |
| `--force` | aus | vorhandenen Container mit gleichem Hostname löschen und neu anlegen |
| `--yes` / `-y` | aus | Rückfragen überspringen |
| `--non-interactive` | aus | wie `--yes` (Automation ohne TTY) |
| `--update` | – | Code + Frontend im bestehenden Container aktualisieren (Daten, Port, Einstellungen bleiben) |
| `--uninstall` | – | Container stoppen und löschen (alle Daten weg!) |
| `--status` | – | Service, Version, URL und Health-Check anzeigen |
| `--debug` | – | vollständiges `bash -x`-Trace |

Zusätzlich werden Umgebungsvariablen als Defaults akzeptiert: `CTID`, `CT_HOSTNAME`, `CT_STORAGE`/`STORAGE`, `CT_ROOTFS`/`DISK`, `CT_CORES`/`CPU`, `CT_MEMORY`/`RAM`, `CT_SWAP`/`SWAP`, `CT_BRIDGE`/`BRIDGE`, `CT_IP`/`STATIC_IP`, `CT_GATEWAY`/`GATEWAY`, `CT_PASSWORD`, `CT_SSHKEY`/`SSHKEY`, `APP_PORT`/`PORT`, `TZ_NAME`, `SOURCE_TARBALL_URL` (für Tests/Forks).

---

## Wie der Installer arbeitet

1. **Vorprüfung**: root + `pct`, Argument-Validierung, bestehende Container mit gleichem Hostnamen (bietet Update an bzw. `--force`), Storage-Wahl (Thin-Pools `lvmthin`/`zfspool`/`btrfs` zuerst, sonst `dir`/`lvm` mit Warnung), arch-bewusstes Debian-13/12-Template (`amd64`/`arm64`, kein Fallback auf fremde Architektur).
2. **Container**: `pct create` unprivileged, `nesting=1,keyctl=1`, `onboot=1`, `--start 1`; wartet auf IPv4; prüft DNS dreifach und richtet bei Bedarf Fallback-Nameserver + DHCP-Hook ein.
3. **Im Container** (idempotent):
   - Pakete: `python3`, `python3-venv`, `python3-pip`, `curl`, `ca-certificates`, `gnupg`, `nodejs`, `npm`, `tzdata` (apt mit Sandbox-Fallback); Node.js 22 von NodeSource, falls Debian-Node < 18.
   - Quellcode-Tarball von GitHub (`codeload.github.com/HatchetMan111/FirmenRadarServer`), Kopie nach `/opt/firmenradar/backend` und `/opt/firmenradar/frontend`.
   - Python-venv `/opt/firmenradar/.venv` + `pip install -r requirements.txt`.
   - Frontend: `npm ci` (Fallback `npm install`) + `npm run build` → `/opt/firmenradar/frontend/dist`; `node_modules` wird danach entfernt.
   - Systemuser `firmenradar`, Datenverzeichnis `/var/lib/firmenradar`, Laufzeit-Env `/opt/firmenradar/.env.runtime` (`FR_PORT`, `FR_DATA_DIR`, `FR_DB_PATH`, `FR_FRONTEND_DIST`, …).
   - systemd-Unit `firmenradar.service` (siehe [`deploy/firmenradar.service`](deploy/firmenradar.service)) mit Sandboxing (`ProtectSystem=strict`, `ReadWritePaths=/var/lib/firmenradar`, `NoNewPrivileges`, `PrivateTmp` …).
   - `daemon-reload`, `enable`, `restart`, Healthcheck `http://127.0.0.1:<PORT>/health`.
4. **Verifikation**: `systemctl is-active`, Frontend-Datei vorhanden, Health-Check im Container (HTTP 200) und vom Proxmox-Host über `http://<CT-IP>:<PORT>/health`.
5. **Summary**: URL, Version, Datenpfad, Root-Passwort (einmalig), nächste Schritte, Update-/Deinstall-Befehle.

Bei `--update` wird der Port aus `/opt/firmenradar/.env.runtime` gelesen (sofern nicht per `--port` überschrieben), der Quellcode + Frontend neu gebaut und der Dienst neu gestartet. Die SQLite-Datenbank unter `/var/lib/firmenradar/` bleibt unberührt.

---

## Erste Schritte nach der Installation

1. **URL öffnen**: `http://<CT-IP>:8790` → Admin-Passwort festlegen (min. 8 Zeichen).
2. **Firmensuche**: Firmenname oder Schlagwort eingeben, z. B. „Nordlicht Logistik“. Erweiterte Filter (Bundesland, Gericht, Registerart, Rechtsform, Ort …) über „Erweiterte Filter“.
3. **Details & Beobachten**: In der Trefferliste „Details“ öffnen (Notizen/Tags, Historie, Dokumente) und „Beobachten“ aktivieren.
4. **Watchlist**: Beobachtete Firmen werden automatisch geprüft; „Jetzt prüfen“ erzwingt eine Live-Abfrage (verbraucht 1 Kontingent-Einheit). Änderungen erscheinen im Änderungsprotokoll.
5. **Auswertung**: Diagramme zu 7/30/90 Tagen, Export als CSV/JSON.
6. **Demo-Daten** (optional): In den Einstellungen oder auf dem leeren Dashboard 36 fiktive Unternehmen + 30 Tage Aktivität laden – ohne Portal-Abruf, klar als „Demo“ markiert und jederzeit entfernbar.

---

## Update, Status, Deinstallieren

```bash
# Update (Code + Frontend; Daten & Einstellungen bleiben)
bash -c "$(wget -qLO - https://raw.githubusercontent.com/HatchetMan111/FirmenRadarServer/main/install/firmenradar.sh)" -- --update

# Status
bash -c "$(wget -qLO - https://raw.githubusercontent.com/HatchetMan111/FirmenRadarServer/main/install/firmenradar.sh)" -- --status

# Deinstallieren (Container + Daten werden gelöscht)
bash -c "$(wget -qLO - https://raw.githubusercontent.com/HatchetMan111/FirmenRadarServer/main/install/firmenradar.sh)" -- --uninstall
```

Manuell im Container:

```bash
pct exec <CTID> -- systemctl status firmenradar
pct exec <CTID> -- journalctl -u firmenradar -f
pct enter <CTID>
```

---

## Sicherheit & Backup

- **Unprivileged LXC** ist Default; `--privileged` nur bei konkreter Notwendigkeit.
- Dienst läuft als eigener Systemuser `firmenradar` mit gehärteter systemd-Unit.
- Web-UI ist für das **LAN/VPN** gedacht (HTTP, Port 8790). Für Zugriff von außen Reverse-Proxy mit TLS davor schalten und `FR_COOKIE_SECURE=1` in `/opt/firmenradar/.env.runtime` setzen (danach `systemctl restart firmenradar`).
- Admin-Passwort wird mit PBKDF2-SHA256 (390k Iterationen, Salt) gespeichert; Sessions sind serverseitig widerrufbar (7 Tage).
- Backup: Container per Proxmox-Backup sichern oder in der UI Daten als CSV/JSON exportieren. Die DB liegt unter `/var/lib/firmenradar/firmenradar.db` (plus WAL-Dateien).

---

## Bekannte Stolpersteine & Grenzen

- **Portal-Änderungen**: Das Registerportal ist HTML/JSF ohne API. Ändert sich die Seite, erkennt der Parser das und meldet „Portal-Format geändert“ statt stiller Falschdaten. Die Fixture-Tests unter `app/backend/tests/` müssen dann mit neuem HTML aktualisiert werden.
- **Kein Massen-Scraping**: Bitte das Kontingent nicht dauerhaft auf 60 stellen (jede Live-Suche = 3 HTTP-Anfragen). Die Nutzungsordnung des Portals begrenzt Abrufe auf 60/Stunde.
- **Watchlist-Prüfung**: Für eine Änderungserkennung wird die Firma per Namenssuche live abgefragt und über Gericht + Registernummer zugeordnet. Nicht gefundene Firmen werden als „nicht gefunden“ gemeldet, aber nicht als Änderung gespeichert.
- **Dokumente/PDF**: In v1 nur Dokumentarten als Liste; kein PDF-Abruf.
- **Nur eine Seite pro Suche**: Das Portal liefert max. 100 Treffer pro Seite; tiefere Paginierung ist nicht implementiert (Trefferzahl wird angezeigt).
- **LXC**: Debian-Template erforderlich (systemd), `nesting=1,keyctl=1` werden gesetzt; kein Docker, keine GPU nötig. Node.js wird nur für den Build im Installer benötigt, nicht zur Laufzeit.
- **Single-Admin**: Ein Admin-Passwort, keine Mehrbenutzerverwaltung.
- **Erster Aufruf nach Install**: Admin-Passwort setzen – es gibt keine offene Registrierung.

---

## Tests & Verifikation

| Prüfung | Ergebnis |
|---|---|
| `python3 -m pytest` (Backend) | **42 passed** – Parser (echte HTML-Fixture), Formular-Mapping, Rate-Limit/Cache, Watchlist-Diff, Stats, Export, Auth, API (TestClient) |
| `bash harness/run.sh` (Mock-Harness) | **221 passed** – CLI/Validierung (inkl. README-`bash -c … -- optionen`-Muster), Happy Path, Storage/Template-Wahl (arch-bewusst), Idempotenz, `--force`, `--update` (Port-Erhalt), `--status`, `--uninstall`, DNS-Fallback, Fehlerkette, explizite Optionen, belegte IDs |
| `bash -n` / `shellcheck -S warning install/firmenradar.sh` | grün |
| Live-Portal-Smoke-Test | `PortalClient.search("Deutsche Bahn")` → 14 Treffer, 10 Ergebnisseiten-Einträge, Historie korrekt geparst |
| Playwright Desktop-E2E | Setup → Demo → Suche → Detail/Notiz → Beobachten → Watchlist → Auswertung → Verlauf → Einstellungen → Theme, 0 Console-/Page-Errors |
| Playwright Mobile | 6 Breiten (320–430 px) × alle Routen + Detail-Drawer + Login: kein horizontales Overflow, Inputs ≥ 16 px, Touch-Ziele ≥ 40 px |
| Vite Production-Build | grün (`dist/index.html`, Assets) |
| **Live-Lauf auf Proxmox VE** | **CT 200 auf ProxSmartHome, `http://10.120.1.102:8790`** – offizieller GitHub-One-Liner verifiziert: frischer `--force`-Install, `--status`, `--update` und Reboot-Test grün (`onboot=1`, nach Reboot in 5 s HEALTHY, Setup-Screen wartet). Frühere Live-Prüfung: echte Suche („Deutsche Bahn“ → 14 Treffer, 4 s), Cache-Treffer ohne Kontingentverbrauch, Watchlist/Notiz/Export/Charts, Playwright 0 Console-/Page-Errors |

> **Live-Funde & Fixes (2026-12-19):** Auf dem langsamen Thin-Pool von ProxSmartHome brauchte der erste Kaltstart ~42 s – das ursprüngliche Healthcheck-Fenster von 30 s lief zu früh ab. Der Installer wartet jetzt bis zu 120 s (Commit `d37d3db`). Der erste Test des dokumentierten One-Liners fand einen weiteren Blocker: bei `bash -c "…script…" -- --force` landet der Trenner `--` als `$0` im Script und wurde als „Unbekannte Option: --“ abgelehnt; Fix in Commit `6c1be73` (Trenner wird akzeptiert, 6 neue Harness-Cases → 221 passed). Danach liefen frischer `--force`-Install, `--status`, `--update` und `pct reboot 200` über die README-One-Liner erfolgreich durch. Hinweis: Die CT-IP kommt per DHCP und wechselte bei Neuinstallationen (.157 → .109 → .102) – für eine feste URL DHCP-Reservierung im Router setzen oder `--ip/--gateway` beim Install nutzen. Auf einem stark belasteten Host kann `apt-get install` (Debian-13-`npm` zieht ~640 Pakete) entsprechend lange dauern.
>
> **GitHub-Repository:** [HatchetMan111/FirmenRadarServer](https://github.com/HatchetMan111/FirmenRadarServer) – der One-Liner oben lädt das Install-Script direkt von `raw.githubusercontent.com`, der Quellcode-Tarball kommt aus diesem Repo.

Tests selbst ausführen (Backend):

```bash
cd app/backend
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest -q
```

> Hinweis: `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` umgeht inkompatible global installierte Pytest-Plugins (z. B. altes `pytest-sugar`) auf dem Entwicklungsrechner.

---

## Entwicklung & lokaler Start

```bash
# Backend (Port 8790)
cd app/backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
FR_DATA_DIR=/tmp/firmenradar-dev FR_FRONTEND_DIST=../frontend/dist \
  .venv/bin/uvicorn firmenradar.main:app --host 127.0.0.1 --port 8790

# Frontend (Dev-Server mit Proxy auf 8790)
cd app/frontend
npm install
npm run dev        # http://127.0.0.1:5173
npm run build      # Produktions-Build nach dist/
```

Projektstruktur:

```
app/backend/firmenradar/    FastAPI-App: portal.py (Client/Parser), service.py, db.py, auth.py, demo.py, legal.py, main.py
app/backend/tests/          pytest + HTML-Fixtures
app/frontend/src/           React + ECharts (pages/, components/, charts.js, styles.css)
deploy/firmenradar.service  systemd-Unit
install/firmenradar.sh      Proxmox-Installer (One-Liner)
harness/run.sh              Mock-Harness (221 Assertions)
```

Datenquelle & Inspiration für die Formular-Parameter: [bundesAPI/handelsregister](https://github.com/bundesAPI/handelsregister) (keine Lizenz dort erkennbar → Client eigenständig implementiert).

---

## Lizenz

[MIT](LICENSE) – siehe LICENSE. Datenquelle: gemeinsames Registerportal der Länder ([handelsregister.de](https://www.handelsregister.de/)); es gelten zusätzlich die Nutzungsordnung und Datenschutzhinweise des Portals.
