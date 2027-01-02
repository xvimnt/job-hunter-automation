const DEFAULT_API = "https://french-startup-outreach-crm-api-500562201021.europe-west9.run.app";

const statusEl = document.getElementById("status");
const apiUrlEl = document.getElementById("apiUrl");
const tokenEl = document.getElementById("token");
const trackEl = document.getElementById("trackSelect");

async function loadCfg() {
  const cfg = await chrome.storage.local.get({ apiUrl: DEFAULT_API, token: "", track: "cdi" });
  apiUrlEl.value = cfg.apiUrl || DEFAULT_API;
  tokenEl.value = cfg.token || "";
  trackEl.value = cfg.track || "cdi";
  return cfg;
}

function authHeaders(token) {
  const h = { "Content-Type": "application/json" };
  if (token) h["Authorization"] = `Bearer ${token}`;
  return h;
}

loadCfg();

document.getElementById("saveBtn").addEventListener("click", async () => {
  await chrome.storage.local.set({
    apiUrl: (apiUrlEl.value || DEFAULT_API).trim().replace(/\/+$/, ""),
    token: (tokenEl.value || "").trim(),
    track: trackEl.value,
  });
  statusEl.textContent = "Configuración guardada en el navegador.";
});

document.getElementById("fillBtn").addEventListener("click", async () => {
  statusEl.textContent = "Rellenando...";
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab || !tab.id) {
      statusEl.textContent = "No se encontró pestaña activa.";
      return;
    }
    const results = await chrome.scripting.executeScript({
      target: { tabId: tab.id, allFrames: true },
      files: ["autofill.js"],
    });
    const total = results.reduce((sum, r) => sum + ((r.result && r.result.filled) || 0), 0);
    statusEl.textContent = total > 0
      ? `Listo: ${total} campos rellenados. Revisa y adjunta CV.`
      : "No se detectaron campos vacíos compatibles.";
  } catch (err) {
    statusEl.textContent = `Error: ${err.message || err}`;
  }
});

document.getElementById("appliedBtn").addEventListener("click", async () => {
  statusEl.textContent = "Sincronizando con Career Hub...";
  try {
    const cfg = await loadCfg();
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab || !tab.url) {
      statusEl.textContent = "No se encontró URL de pestaña activa.";
      return;
    }
    const parsed = new URL(tab.url);
    const id = `ext:${parsed.hostname}${parsed.pathname}`.slice(0, 180);
    const company = parsed.hostname.replace(/^www\./, "").split(".")[0];
    const resp = await fetch(`${cfg.apiUrl}/api/job-hunter/sync`, {
      method: "POST",
      headers: authHeaders(cfg.token),
      body: JSON.stringify({
        items: [{
          track: trackEl.value,
          id,
          platform: "extension",
          company,
          title: tab.title || "Application",
          url: tab.url,
          domain: parsed.hostname,
          status: "applied",
          blocker: "none",
          notes: "Marked applied from Career Hub browser extension",
        }],
      }),
    });
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    statusEl.textContent = `✓ Guardado como APPLIED (${trackEl.value.toUpperCase()}) en Supabase.`;
  } catch (err) {
    statusEl.textContent = `Error sync: ${err.message || err}`;
  }
});

document.getElementById("checkBtn").addEventListener("click", async () => {
  statusEl.textContent = "Consultando backend...";
  try {
    const cfg = await loadCfg();
    const resp = await fetch(`${cfg.apiUrl}/api/runner/config`, {
      headers: authHeaders(cfg.token),
    });
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const data = await resp.json();
    const cvs = Object.entries(data.active_cvs || {}).map(([t, c]) => `${t.toUpperCase()}: ${c.filename}`);
    statusEl.textContent = cvs.length ? `Conectado ✓ ${cvs.join(" · ")}` : "Conectado ✓ (sin CVs activos)";
  } catch (err) {
    statusEl.textContent = `Error backend: ${err.message || err}`;
  }
});
