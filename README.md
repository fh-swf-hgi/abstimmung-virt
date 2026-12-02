# Live-Abstimmung

Eine kleine Webanwendung für Abstimmungen in Lehrveranstaltungen: Eine Person legt eine Frage mit Antworten an, die Anwendung zeigt einen QR-Code, alle anderen stimmen mit dem Smartphone ab. Das Ergebnis aktualisiert sich live auf allen Geräten.

Dieses Repository enthält nur den Anwendungscode. Die Container-Konfiguration ist Teil der Aufgabe im Modul Virtualisierung.

## Komponenten

| Komponente | Inhalt | Technik |
|---|---|---|
| `frontend/` | Webseiten und Konfiguration des Webservers | HTML, CSS, JavaScript, nginx |
| `backend/` | REST-API, Live-Updates, QR-Codes | Python, FastAPI |
| Datenspeicher | Abstimmungen und Stimmen | Redis |

```
Browser ──> nginx (Webseiten, /api/ weiterleiten) ──> Backend ──> Redis
```

### Frontend

Der Webserver ist nginx. Er liefert die Webseiten aus und leitet Anfragen an das Backend weiter.

| Angabe | Wert |
|---|---|
| Basis-Image | `docker.io/library/nginx:alpine` |
| Webseiten | `index.html`, `vote.html`, `result.html`, `app.js`, `style.css` gehören nach `/usr/share/nginx/html/` |
| Konfiguration | `nginx.conf` ersetzt die Standardkonfiguration `/etc/nginx/conf.d/default.conf` |
| Port | `8080` |

Die `nginx.conf`

- leitet alle Anfragen an `/api/` an **`http://backend:8000`** weiter, das Backend muss also unter dem Namen `backend` erreichbar sein,
- enthält die Einstellungen, die die Live-Updates (Server-Sent Events) benötigen.
- funktioniert unverändert auch mit dem Image `docker.io/nginxinc/nginx-unprivileged:alpine`. Es betreibt nginx ohne root-Rechte und verwendet dieselben Pfade.

nginx löst den Namen `backend` beim Start auf und beendet sich, wenn das nicht gelingt.

### Backend

Das Backend ist eine Python-Anwendung.

| Angabe | Wert |
|---|---|
| Basis-Image | `docker.io/library/python:3.13-slim` |
| Abhängigkeiten | in `requirements.txt`, Installation mit `pip install --no-cache-dir -r requirements.txt` |
| Programm | `app.py` |
| Start | `python app.py` (lauscht auf allen Schnittstellen) |
| Port | `8000` |

Konfiguration über Umgebungsvariablen:

| Variable | Bedeutung | Standard |
|---|---|---|
| `REDIS_URL` | Adresse von Redis | `redis://localhost:6379/0` |
| `ADMIN_PASSWORD_FILE` | Datei, die das Admin-Passwort enthält | – |
| `ADMIN_PASSWORD` | alternativ das Passwort selbst (nur zum Testen) | – |
| `PUBLIC_URL` | Adresse, unter der andere Geräte die Anwendung erreichen, z. B. `http://<IP-Adresse>:8080`. Sie erscheint im QR-Code. Ohne Angabe verwendet das Backend die im Browser aufgerufene Adresse. | – |
| `PORT` | Port des Backends | `8000` |

Ohne Admin-Passwort beendet sich das Backend beim Start mit einer Fehlermeldung. Das Passwort wird zum Anlegen von Abstimmungen benötigt.

Jede Antwort des Backends enthält im Header `X-Instance` den Hostnamen der Instanz, die sie erzeugt hat. Die Webseiten zeigen ihn unten an.
### Redis

Das Backend speichert alle Daten in Redis und verteilt neue Stimmen über Redis Pub/Sub an alle laufenden Backend-Instanzen. Das Backend selbst speichert keine Daten.

## API

| Methode | Pfad | Beschreibung |
|---|---|---|
| `GET` | `/api/health` | Zustand des Backends; prüft die Verbindung zu Redis (`200` oder `503`) |
| `GET` | `/api/info` | Instanz und öffentliche Adresse |
| `GET` | `/api/polls` | die letzten 20 Abstimmungen |
| `POST` | `/api/polls` | Abstimmung anlegen: `{"question": "...", "options": ["...", "..."], "password": "..."}` |
| `GET` | `/api/polls/{id}` | Abstimmung mit aktuellem Ergebnis |
| `POST` | `/api/polls/{id}/vote` | Stimme abgeben: `{"option": 0, "voter": "<Kennung des Geräts>"}` |
| `GET` | `/api/polls/{id}/events` | Live-Updates als Server-Sent Events |
| `GET` | `/api/polls/{id}/qr.svg` | QR-Code zur Abstimmungsseite |
