"""Live-Abstimmung: Backend.

REST-API für Abstimmungen, Live-Updates per Server-Sent Events und QR-Codes.
Alle Daten liegen in Redis. Über Redis Pub/Sub erfahren alle Instanzen des
Backends von jeder neuen Stimme, deshalb lässt sich das Backend skalieren.

Konfiguration über Umgebungsvariablen (siehe README.md):
  REDIS_URL            Adresse von Redis, z. B. redis://localhost:6379/0
  ADMIN_PASSWORD_FILE  Datei mit dem Admin-Passwort
  ADMIN_PASSWORD       alternativ das Passwort selbst (nur zum Testen)
  PUBLIC_URL           Adresse, unter der Smartphones die Anwendung erreichen
  PORT                 Port des Backends (Standard: 8000)
"""

import hmac
import io
import json
import os
import secrets
import socket
import sys
import time

import qrcode
import qrcode.image.svg
import redis.asyncio as redis
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

INSTANCE = socket.gethostname()
REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
PUBLIC_URL = os.environ.get("PUBLIC_URL", "").rstrip("/")
PORT = int(os.environ.get("PORT", "8000"))


def read_admin_password() -> str:
    """Liest das Admin-Passwort aus einer Datei oder einer Umgebungsvariable."""
    path = os.environ.get("ADMIN_PASSWORD_FILE")
    if path:
        try:
            with open(path, encoding="utf-8") as f:
                password = f.read().strip()
        except OSError as e:
            sys.exit(f"FEHLER: Admin-Passwort nicht lesbar ({path}): {e}")
    else:
        password = os.environ.get("ADMIN_PASSWORD", "").strip()
    if not password:
        sys.exit("FEHLER: Kein Admin-Passwort gesetzt "
                 "(ADMIN_PASSWORD_FILE oder ADMIN_PASSWORD).")
    return password


ADMIN_PASSWORD = read_admin_password()
db = redis.from_url(REDIS_URL, decode_responses=True)
app = FastAPI(title="Live-Abstimmung")


@app.middleware("http")
async def add_instance_header(request: Request, call_next):
    # Zeigt bei jeder Antwort, welche Instanz sie erzeugt hat
    response = await call_next(request)
    response.headers["X-Instance"] = INSTANCE
    return response


class NewPoll(BaseModel):
    question: str = Field(min_length=1, max_length=200)
    options: list[str] = Field(min_length=2, max_length=8)
    password: str


class Vote(BaseModel):
    option: int
    voter: str = Field(min_length=8, max_length=64)


async def load_poll(poll_id: str) -> dict:
    data = await db.hgetall(f"poll:{poll_id}")
    if not data:
        raise HTTPException(404, "Abstimmung nicht gefunden")
    options = json.loads(data["options"])
    counts = await db.hgetall(f"poll:{poll_id}:votes")
    votes = [int(counts.get(str(i), 0)) for i in range(len(options))]
    return {
        "id": poll_id,
        "question": data["question"],
        "options": options,
        "votes": votes,
        "total": sum(votes),
        "created": float(data["created"]),
    }


def public_base(request: Request) -> str:
    """Adresse für Links und QR-Codes: PUBLIC_URL oder die aufgerufene Adresse."""
    if PUBLIC_URL:
        return PUBLIC_URL
    host = request.headers.get("x-forwarded-host") or request.headers.get("host", "localhost")
    return f"http://{host}"


@app.get("/api/health")
async def health():
    try:
        await db.ping()
    except Exception as e:
        raise HTTPException(503, f"Redis nicht erreichbar: {e}")
    return {"status": "ok", "instance": INSTANCE}


@app.get("/api/info")
async def info(request: Request):
    base = public_base(request)
    return {
        "instance": INSTANCE,
        "public_url": base,
        "public_url_configured": bool(PUBLIC_URL),
    }


@app.get("/api/polls")
async def list_polls():
    ids = await db.zrevrange("polls", 0, 19)
    return [await load_poll(i) for i in ids]


@app.post("/api/polls", status_code=201)
async def create_poll(poll: NewPoll):
    if not hmac.compare_digest(poll.password, ADMIN_PASSWORD):
        raise HTTPException(403, "Falsches Admin-Passwort")
    options = [o.strip() for o in poll.options if o.strip()]
    if len(options) < 2:
        raise HTTPException(400, "Mindestens zwei Antworten angeben")
    poll_id = secrets.token_hex(3)
    now = time.time()
    await db.hset(f"poll:{poll_id}", mapping={
        "question": poll.question.strip(),
        "options": json.dumps(options),
        "created": now,
    })
    await db.zadd("polls", {poll_id: now})
    return {"id": poll_id}


@app.get("/api/polls/{poll_id}")
async def get_poll(poll_id: str):
    return await load_poll(poll_id)


@app.post("/api/polls/{poll_id}/vote")
async def vote(poll_id: str, v: Vote):
    poll = await load_poll(poll_id)
    if not 0 <= v.option < len(poll["options"]):
        raise HTTPException(400, "Ungültige Antwort")
    # Pro Gerät nur eine Stimme
    if not await db.sadd(f"poll:{poll_id}:voters", v.voter):
        raise HTTPException(409, "Von diesem Gerät wurde bereits abgestimmt")
    await db.hincrby(f"poll:{poll_id}:votes", str(v.option), 1)
    poll = await load_poll(poll_id)
    # Alle Instanzen informieren
    await db.publish(f"poll:{poll_id}", json.dumps(poll))
    return {"ok": True, "instance": INSTANCE}


@app.get("/api/polls/{poll_id}/events")
async def events(poll_id: str, request: Request):
    """Server-Sent Events: sendet den aktuellen Stand bei jeder neuen Stimme."""
    poll = await load_poll(poll_id)

    async def stream():
        pubsub = db.pubsub()
        await pubsub.subscribe(f"poll:{poll_id}")
        try:
            yield f"event: instance\ndata: {json.dumps(INSTANCE)}\n\n"
            yield f"data: {json.dumps(poll)}\n\n"
            last = time.monotonic()
            while not await request.is_disconnected():
                msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if msg:
                    yield f"data: {msg['data']}\n\n"
                    last = time.monotonic()
                elif time.monotonic() - last > 15:
                    yield ": keepalive\n\n"
                    last = time.monotonic()
        finally:
            await pubsub.unsubscribe()
            await pubsub.aclose()

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})


@app.get("/api/polls/{poll_id}/qr.svg")
async def qr(poll_id: str, request: Request):
    await load_poll(poll_id)
    url = f"{public_base(request)}/vote.html?id={poll_id}"
    img = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage, box_size=20)
    buf = io.BytesIO()
    img.save(buf)
    return Response(buf.getvalue(), media_type="image/svg+xml")


if __name__ == "__main__":
    print(f"Live-Abstimmung startet auf Port {PORT} (Instanz {INSTANCE}, Redis {REDIS_URL})",
          flush=True)
    # Offene Live-Verbindungen beim Beenden nach kurzer Zeit schließen
    uvicorn.run(app, host="0.0.0.0", port=PORT, timeout_graceful_shutdown=2)
