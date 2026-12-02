// Live-Abstimmung: gemeinsame Funktionen für alle Seiten

async function api(path, options = {}) {
  const res = await fetch("/api" + path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const instance = res.headers.get("X-Instance");
  if (instance) showInstance(instance);
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.detail || `Fehler ${res.status}`);
  return body;
}

// Zufällige Kennung dieses Geräts, damit jedes Gerät nur einmal abstimmt.
// crypto.randomUUID steht ohne HTTPS nicht zur Verfügung, daher selbst erzeugen.
function voterId() {
  let id = localStorage.getItem("voter");
  if (!id) {
    const bytes = new Uint8Array(16);
    crypto.getRandomValues(bytes);
    id = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
    localStorage.setItem("voter", id);
  }
  return id;
}

function param(name) {
  return new URLSearchParams(location.search).get(name);
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}

// Ergebnis als Balkendiagramm darstellen
function renderBars(element, poll) {
  const max = Math.max(1, ...poll.votes);
  element.innerHTML = poll.options
    .map((option, i) => {
      const n = poll.votes[i];
      const percent = poll.total ? Math.round((100 * n) / poll.total) : 0;
      return `<div class="bar">
        <div class="bar-label"><span>${escapeHtml(option)}</span><span>${n} (${percent} %)</span></div>
        <div class="bar-track"><div class="bar-fill" style="width:${(100 * n) / max}%"></div></div>
      </div>`;
    })
    .join("");
  const total = document.getElementById("total");
  if (total) total.textContent = `${poll.total} Stimme${poll.total === 1 ? "" : "n"}`;
}

// Live-Updates über Server-Sent Events; der Browser verbindet sich bei Abbruch neu
function subscribe(pollId, onUpdate) {
  const source = new EventSource(`/api/polls/${pollId}/events`);
  const status = document.getElementById("live");
  source.addEventListener("instance", (e) => {
    if (status) status.textContent = `live über Instanz ${JSON.parse(e.data)}`;
  });
  source.onmessage = (e) => onUpdate(JSON.parse(e.data));
  source.onerror = () => {
    if (status) status.textContent = "Verbindung unterbrochen, verbinde neu …";
  };
  return source;
}

function showInstance(instance) {
  const el = document.getElementById("instance");
  if (el) el.textContent = `Antwort von Instanz ${instance}`;
}
