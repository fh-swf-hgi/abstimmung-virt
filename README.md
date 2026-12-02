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

- Statische Dateien: `index.html` (Abstimmung anlegen, Übersicht), `vote.html` (abstimmen), `result.html` (Ergebnis mit QR-Code), `app.js`, `style.css`.
- `nginx.conf` ist eine Konfiguration für einen `server`-Block. Sie
  - lauscht auf Port **8080**,
  - liefert die Dateien aus `/usr/share/nginx/html` aus,
  - leitet alle Anfragen an `/api/` an **`http://backend:8000`** weiter und
  - enthält die Einstellungen, die die Live-Updates (Server-Sent Events) benötigen.

### Backend

- `app.py` mit den Abhängigkeiten in `requirements.txt` (Python 3.13).
- Start: `python app.py`. Der Server lauscht auf allen Schnittstellen.
- Konfiguration über Umgebungsvariablen:

| Variable | Bedeutung | Standard |
|---|---|---|
| `REDIS_URL` | Adresse von Redis | `redis://localhost:6379/0` |
| `ADMIN_PASSWORD_FILE` | Datei, die das Admin-Passwort enthält | – |
| `ADMIN_PASSWORD` | alternativ das Passwort selbst (nur zum Testen) | – |
| `PUBLIC_URL` | Adresse, unter der andere Geräte die Anwendung erreichen, z. B. `http://192.168.178.20:8080`. Sie erscheint im QR-Code. Ohne Angabe verwendet das Backend die im Browser aufgerufene Adresse. | – |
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
