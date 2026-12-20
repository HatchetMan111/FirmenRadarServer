# 🛰️ FirmenRadar-Proxmox

**Handelsregister-Recherche & Firmenanalyse als One-Click-LXC für Proxmox VE.**

FirmenRadar durchsucht das gemeinsame Registerportal der Länder ([handelsregister.de](https://www.handelsregister.de/)) nach Firmennamen und Schlagwörtern und baut daraus ein vollständiges Firmen-Cockpit im Stil moderner Unternehmensdatenbanken: Firmenprofil mit Historie und Chronik, Finanzen mit Kennzahlen und Quadranten-Matrix, Deep-Dive-Analyse (regelbasiert + optional KI), Netzwerk mit Beteiligungen, Schlüsselpersonen und Verbindungspfaden, Insight Agent für automatisches Monitoring, Publikationen/News sowie Smart- und Lookalike-Suche. Alles läuft lokal in einem unprivilegierten LXC mit SQLite; die Daten bleiben bei Updates erhalten.

| | |
|---|---|
| **Container** | Debian 13 (Fallback 12), unprivileged, 2 vCPU · 2048 MB RAM · 8 GB Disk (Default) |
| **Dienst** | FastAPI + uvicorn als systemd-Service `firmenradar`, Web-UI/API auf Port **8790** |
| **Frontend** | React 18 + Vite + ECharts, wird beim Install im Container gebaut und von FastAPI ausgeliefert |
| **App-Version** | **2.0.0** – Firmenprofil, Finanzen, Deep Dive, Netzwerk, Insight Agent, Publikationen/News, Smart-Suche |
| **Daten** | SQLite unter `/var/lib/firmenradar/firmenradar.db` (bleibt bei `--update` erhalten) |
| **Datenquelle** | [bundesAPI/handelsregister](https://github.com/bundesAPI/handelsregister)-Dokumentation des POST-Formulars; eigener Parser für das JSF-Portal; Finanz-/Netzwerk-/Publikationsdaten lokal gepflegt |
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
- **Smart-Suche (natürliche Sprache)**: Deutsche Freitextbeschreibungen wie „Logistikfirmen in Bayern mit HRB“ werden regelbasiert in Suchbegriff + Filter übersetzt (Bundesland, Registerart, Rechtsform, Ort, Modus) – mit nachvollziehbarer Erklärung der erkannten Filter.
- **Lookalike-Suche**: Ähnliche Unternehmen aus dem lokalen Bestand nach Namensbestandteilen, Rechtsform, Registerart und Region; direkt als vorbelegte Portalsuche startbar.
- **Firmenprofil**: Vollständige Profilseite pro Firma mit Stammdaten, Registerhistorie, Dokumentarten, Notizen/Tags, Lookalikes, Änderungen, Verlinkung zu Handelsregister/Bundesanzeiger/Unternehmensregister und einer zusammengeführten **Firmenchronik** (Historie, Änderungen, Finanzjahre, Publikationen, Personen, Beziehungen).
- **Finanzen & Bilanzen**: Jahresabschlüsse manuell oder per CSV/JSON-Import erfassen (Umsatz, EBIT, Jahresüberschuss, Eigenkapital, Bilanzsumme, Umlaufvermögen, kurzfristige Verbindlichkeiten, Kasse, Mitarbeiter …). Automatische Berechnung von Eigenkapitalquote, Verschuldung, EBIT-/Netto-Marge, Current Ratio, ROE, Wachstum und Umsatz je Mitarbeiter; **Quadranten-Matrix** (Eigenkapitalquote × Marge), **Risiko-Flags/Score** (negative Eigenkapital, Verluste, Liquidität, Umsatzrückgang) sowie Portfolio-Ansicht über alle Firmen.
- **Deep Dive**: Strukturierte Unternehmensanalyse (Kurzprofil, Geschäftsmodell, Marktumfeld, Positionierung, Kundenstruktur, Stärken, Risiken/Datenlücken, Chancen, offene Fragen, Datenqualität) – deterministisch aus lokalen Fakten oder optional **KI-gestützt** über einen konfigurierbaren OpenAI-kompatiblen Endpunkt (z. B. Ollama, OpenRouter, OpenAI), mit automatischem Fallback auf die Regelanalyse.
- **Netzwerk & Verbindungspfade**: Beteiligungen/Holdings, Kunden, Lieferanten, Mitbewerber, Partner und Schlüsselpersonen (Geschäftsführung, Vorstand, Aufsichtsrat, Prokurist, Gesellschafter) pflegen; interaktive Netzwerk-Grafik; kürzester Verbindungspfad zwischen zwei Unternehmen inkl. **Warm-Intro** über gemeinsame Personen.
- **Insight Agent**: Hintergrund-Worker + Regel-Engine; klassifiziert Änderungen (Status, Management/Personalie, Kapitalmaßnahme, Struktur, Publikation), prüft Finanzkennzahlen auf Risikosignale und stellt alles als priorisierten Hinweis-Feed mit „gelesen“-Markierung und Firmenprofil-Sprung bereit.
- **Publikationen & News**: Jahresabschlüsse, Bekanntmachungen, Kapital-/Management-Ereignisse und News pro Firma; optionale News-Anreicherung über die öffentliche Google-News-RSS-Suche (auf Klick, kein API-Key) sowie Mitarbeiter-Insights aus den Finanzjahren.
- **Beobachtungsliste & Veränderungen**: Firmen dauerhaft beobachten; automatischer Abgleich im Hintergrund (Standard: alle 24 h, quota-schonend); Änderungserkennung für Status, Name, Sitz, Historie, Dokumente & Co. mit kategorisiertem Änderungsprotokoll.
- **Dashboard & Auswertung**: ECharts-Diagramme zu Aktivität über Zeit, Bundesländern, Registergerichten, Registerarten, Status, Rechtsformen, Sitzen und Top-Suchbegriffen – inkl. Zeitraum-Filter (7/30/90 Tage) und CSV/JSON-Export.
- **Cache & Kontingent**: Wiederholte Suchen kommen aus dem Cache (Standard 24 h) und verbrauchen kein Portal-Kontingent. Live-Suchen werden über einen persistenten Token-Bucket begrenzt; erschöpfte Kontingente werden klar angezeigt.
- **Sicherheit**: Single-Admin-Login (PBKDF2-Hash, HttpOnly-Session-Cookie), geschützte API; optionale LLM-Zugangsdaten werden nur maskiert ausgegeben.
- **Modernes UI**: Dark/Light-Design, Sidebar am Desktop, scrollbare Bottom-Navigation auf dem Smartphone, mobiletauglich bis 320 px, Demo-Daten (36 fiktive Firmen inkl. Bilanzen, Netzwerk, Publikationen und Insight-Hinweisen) zum Ausprobieren.

---

## Datenquelle & Nutzungsordnung

FirmenRadar nutzt **keine offizielle API** – das Registerportal ist eine JSF/PrimeFaces-Webanwendung. Eine Live-Suche besteht aus drei HTTP-Schritten (Startseite → erweiterte Suche → Suchergebnis), die der Parser in [`app/backend/firmenradar/portal.py`](app/backend/firmenradar/portal.py) ausführt.

Wichtig:

- Die **Nutzungsordnung des Registerportals** erlaubt **maximal 60 Abrufe pro Stunde** und untersagt Massenabfragen. FirmenRadar setzt deshalb:
  - **Standard-Kontingent 20 Live-Suchen/Stunde** (jede Live-Suche ≈ 3 HTTP-Anfragen → ca. 60 Abrufe/h). In den Einstellungen sind 1–60 Live-Suchen/h konfigurierbar; eine Live-Suche erzeugt immer 3 Anfragen, also nicht dauerhaft auf 60 stellen.
  - **24 h Cache** für identische Suchparameter (einstellbar 1–168 h). Cache-Treffer verbrauchen kein Kontingent.
  - **Watchlist-Prüfung** gestaffelt im Hintergrund (Standard alle 24 h, max. 2 Firmen pro Durchlauf, stoppt bei erschöpftem Kontingent).
  - **Retry mit Backoff** nur bei Verbindungsabbrüchen/5xx; keine Umgehung von Sperren oder Captchas.
- **Haftungshinweis**: Daten können veraltet oder unvollständig sein; maßgeblich ist der amtliche Registereintrag. FirmenRadar ist keine Rechts-, Steuer- oder Anlageberatung und keine Bonitätsauskunft. Die Rechtsform-Kategorien in Diagrammen werden heuristisch aus dem Firmennamen abgeleitet.
- **Dokumente** (AD, CD, HD, DK, UT, VÖ, SI …) werden nur als Liste erfasst; der eigentliche Dokumentabruf/PDF-Download erfolgt im Registerportal (Phase 2).
- **Bilanzen & Finanzdaten**: Das Registerportal liefert **keine** Jahresabschlüsse. Finanzdaten werden in FirmenRadar manuell, per CSV/JSON-Import oder über Demo-Daten gepflegt und ausschließlich daraus berechnet (fehlende Werte bleiben leer, keine Schätzung). Für die amtlichen Abschlüsse verlinkt das Profil auf den Bundesanzeiger/das Unternehmensregister.
- **Netzwerkdaten**: Die Suchtreffer des Handelsregisters enthalten keine Gesellschafter- oder Managementlisten. Beteiligungen, Kunden/Lieferanten und Schlüsselpersonen werden lokal gepflegt (z. B. aus Registerdokumenten oder eigenen Recherchen); Demo-Daten liefern ein Beispielnetzwerk.
- **Deep Dive & KI**: Die regelbasierte Analyse nutzt ausschließlich lokale Fakten und markiert Datenlücken. Ein optionaler KI-Assistent (OpenAI-kompatibler Chat-Endpunkt, in Einstellungen oder per `FR_LLM_BASE_URL`/`FR_LLM_MODEL`/`FR_LLM_API_KEY`) formuliert daraus den Deep Dive; bei Fehlern fällt FirmenRadar automatisch auf die Regelanalyse zurück. Externe Marktdaten sind nicht enthalten.
- **News**: „News aktualisieren“ ist optional und ruft die öffentliche Google-News-RSS-Suche auf; Verfügbarkeit und Ergebnisse hängen von Google ab. Manuelle Publikationen und Registerdokumente funktionieren unabhängig davon.
- **Weitere öffentliche Quellen**: Bundesanzeiger, Unternehmensregister und NorthData werden – anders als bei einem kommerziellen Datenanbieter – nicht automatisiert gescrapt; FirmenRadar verlinkt auf die amtlichen Portale und konzentriert sich auf Registerdaten plus eigene, nachvollziehbare Datenpflege.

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
2. **Firmensuche**: Firmenname oder Schlagwort eingeben, z. B. „Nordlicht Logistik“. Erweiterte Filter (Bundesland, Gericht, Registerart, Rechtsform, Ort …) über „Erweiterte Filter“; natürliche Sprache über „Smart-Suche“.
3. **Firmenprofil öffnen**: In der Trefferliste „Profil“ oder im Detail-Drawer „Profil & Analyse“ klicken. Dort warten sechs Bereiche: Übersicht (Stammdaten, Notizen/Tags, Lookalikes, Änderungen), Finanzen, Deep Dive, Netzwerk, Publikationen und Chronik.
4. **Finanzen pflegen**: Unter „Finanzen“ Jahresabschlüsse manuell erfassen oder CSV/JSON importieren (Vorlage herunterladbar) → Kennzahlen, Quadranten-Matrix und Risiko-Flags erscheinen sofort; Portfolio-Übersicht unter „Finanzen“ in der Navigation.
5. **Deep Dive**: Regelbasierte Analyse ist sofort verfügbar; optional in den Einstellungen einen OpenAI-kompatiblen LLM-Endpunkt (z. B. Ollama) hinterlegen und „Deep Dive aktualisieren“ klicken.
6. **Netzwerk & Verbindungspfade**: Im Firmenprofil unter „Netzwerk“ Beteiligungen, Kunden/Lieferanten und Schlüsselpersonen anlegen; unter „Netzwerk“ in der Navigation zwei Firmen wählen und den kürzesten Pfad inkl. Warm-Intro berechnen.
7. **Insight Agent**: Beobachtete Firmen und Finanzrisiken werden automatisch ausgewertet; Hinweise im Bereich „Insight Agent“ lesen/abhaken. „Agent jetzt prüfen“ stößt die Regel-Engine manuell an (ohne Portal-Abruf).
8. **Publikationen & News**: Jahresabschlüsse, Bekanntmachungen und Kapital-/Management-Ereignisse manuell erfassen; „News aktualisieren“ lädt optional aktuelle Meldungen über Google News RSS.
9. **Watchlist**: Beobachtete Firmen werden automatisch geprüft; „Jetzt prüfen“ erzwingt eine Live-Abfrage (verbraucht 1 Kontingent-Einheit). Änderungen erscheinen kategorisiert im Änderungsprotokoll.
10. **Auswertung**: Diagramme zu 7/30/90 Tagen, Export als CSV/JSON.
11. **Demo-Daten** (optional): In den Einstellungen oder auf dem leeren Dashboard 36 fiktive Unternehmen, 28 Jahresabschlüsse, Netzwerk, Publikationen, 30 Tage Aktivität und Insight-Hinweise laden – ohne Portal-Abruf, klar als „Demo“ markiert und jederzeit entfernbar.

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
- **Dokumente/PDF**: In v2 werden Dokumentarten als Liste erfasst und im Profil angezeigt; der eigentliche PDF-Abruf erfolgt weiterhin im Registerportal.
- **Finanzielle Daten**: Finanzdaten sind lokal gepflegt/importiert; die Zahlen werden nicht automatisch aus Bundesanzeiger-XBRL übernommen. CSV-Import erkennt deutsche und englische Spaltennamen sowie Zahlenformate wie `1.234.567,89`.
- **Netzwerk**: Beziehungen und Schlüsselpersonen sind manuell zu pflegen; die Demo-Daten enthalten ein fiktives Beispielnetzwerk. Es werden keine Gesellschafterlisten oder Handelsregisterdokumente automatisch ausgewertet.
- **KI-Funktion**: Ohne konfiguriertes LLM arbeitet der Deep Dive deterministisch; mit LLM werden Unternehmensdaten an den konfigurierten Endpunkt gesendet (Datenschutz/Token-Kosten beachten). KI-Antworten sind nicht fehlerfrei und ersetzen keine Prüfung.
- **News**: Google-News-RSS kann je nach Netzwerk/Region nicht erreichbar sein; Fehler werden angezeigt, die App bleibt nutzbar. Kommerzielle Datenquellen (NorthData, Creditreform …) werden nicht eingebunden.
- **Nur eine Seite pro Suche**: Das Portal liefert max. 100 Treffer pro Seite; tiefere Paginierung ist nicht implementiert (Trefferzahl wird angezeigt).
- **LXC**: Debian-Template erforderlich (systemd), `nesting=1,keyctl=1` werden gesetzt; kein Docker, keine GPU nötig. Node.js wird nur für den Build im Installer benötigt, nicht zur Laufzeit.
- **Single-Admin**: Ein Admin-Passwort, keine Mehrbenutzerverwaltung.
- **Erster Aufruf nach Install**: Admin-Passwort setzen – es gibt keine offene Registrierung.

---

## Tests & Verifikation

| Prüfung | Ergebnis |
|---|---|
| `python3 -m pytest` (Backend) | **83 passed** – Parser (echte HTML-Fixture), Formular-Mapping, Rate-Limit/Cache, Watchlist-Diff, Stats, Export, Auth, API (TestClient) sowie Finanzkennzahlen/CSV-JSON-Import/Quadranten/Risiko, Netzwerk-Graph/Verbindungspfade, Deep Dive/LLM-Fallback, Insight-Engine, Publikationen/News, Lookalike/Smart-Suche |
| `bash harness/run.sh` (Mock-Harness) | **221 passed** – CLI/Validierung (inkl. README-`bash -c … -- optionen`-Muster), Happy Path, Storage/Template-Wahl (arch-bewusst), Idempotenz, `--force`, `--update` (Port-Erhalt), `--status`, `--uninstall`, DNS-Fallback, Fehlerkette, explizite Optionen, belegte IDs |
| `bash -n` / `shellcheck -S warning install/firmenradar.sh` | grün |
| Live-Portal-Smoke-Test | `PortalClient.search("Deutsche Bahn")` → 14 Treffer, 10 Ergebnisseiten-Einträge, Historie korrekt geparst |
| Playwright Desktop-E2E | Login → alle Seiten inkl. Insight Agent, Netzwerk-Pfad, Portfolio-Finanzen, Firmenprofil (Übersicht/Finanzen/Deep Dive/Netzwerk/Publikationen/Chronik), Smart-Suche, KI-Einstellungen; UI-Interaktionen für Bilanz anlegen/löschen, Publikation anlegen/löschen, Beziehung anlegen/löschen, LLM-Einstellungen speichern/leeren; 0 Console-/Page-Errors |
| Playwright Mobile | 390×844: alle 10 Routen + Profil-Tabs ohne horizontales Overflow, Touch-Ziele ≥ 40 px, Inputs ≥ 16 px, Bottom-Navigation scrollbar |
| Vite Production-Build | grün (`dist/index.html`, Assets) |
| **Live-Lauf auf Proxmox VE** | **CT 200 auf ProxSmartHome, `http://10.120.1.102:8790`** – offizieller GitHub-One-Liner: frischer `--force`-Install (v1.0.0), `--status`, `--update`, Reboot-Test; **Update auf v2.0.0** per One-Liner `--update` erfolgreich (Daten erhalten, 18 Tabellen inkl. 6 neuer Analyse-Tabellen migriert, Reboot nach 4 s HEALTHY, Frontend-Assets 200, Temp-DB-Smoke im Container: 36 Demo-Firmen, 28 Jahresabschlüsse, 19 Insights, Deep Dive). Frühere Live-Prüfung: echte Suche („Deutsche Bahn“ → 14 Treffer, 4 s), Cache-Treffer ohne Kontingentverbrauch, Watchlist/Notiz/Export/Charts, Playwright 0 Console-/Page-Errors |
>
> **Update v2.0.0 (2026-12-20):** Firmenprofil, Finanzen/Quadranten-Matrix, Deep Dive (regelbasiert + optional LLM), Netzwerk/Verbindungspfade, Insight Agent, Publikationen/News, Smart- & Lookalike-Suche sind live. Backend **83 pytest**, Harness **221/221**, Playwright Desktop (alle neuen Seiten + UI-Interaktionen) und Mobile (10 Routen, kein Overflow, Touch-Ziele ≥ 40 px) grün.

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

# Optionaler KI-Endpunkt (OpenAI-kompatibel, z. B. lokales Ollama)
# alternativ in der UI unter Einstellungen → KI-Assistent pflegen
FR_LLM_BASE_URL=http://127.0.0.1:11434/v1 FR_LLM_MODEL=qwen2.5:7b \
  .venv/bin/uvicorn firmenradar.main:app --host 127.0.0.1 --port 8790

# Frontend (Dev-Server mit Proxy auf 8790)
cd app/frontend
npm install
npm run dev        # http://127.0.0.1:5173
npm run build      # Produktions-Build nach dist/
```

Projektstruktur:

```
app/backend/firmenradar/    FastAPI-App: main.py, service.py, db.py, portal.py, finance.py,
                            intelligence.py, network.py, news.py, auth.py, demo.py, legal.py
app/backend/tests/          pytest + HTML-Fixtures
app/frontend/src/           React + ECharts (pages/: Dashboard, SearchPage, CompanyProfile,
                            FinancialsPage, NetworkPage, InsightsPage, Watchlist, …;
                            components/: FinancePanel, NetworkPanel, DeepDivePanel,
                            PublicationsPanel, CompanyDetail; charts.js, styles.css)
deploy/firmenradar.service  systemd-Unit
install/firmenradar.sh      Proxmox-Installer (One-Liner)
harness/run.sh              Mock-Harness (221 Assertions)
```

Datenquelle & Inspiration für die Formular-Parameter: [bundesAPI/handelsregister](https://github.com/bundesAPI/handelsregister) (keine Lizenz dort erkennbar → Client eigenständig implementiert).

---

## Lizenz

[MIT](LICENSE) – siehe LICENSE. Datenquelle: gemeinsames Registerportal der Länder ([handelsregister.de](https://www.handelsregister.de/)); es gelten zusätzlich die Nutzungsordnung und Datenschutzhinweise des Portals.
