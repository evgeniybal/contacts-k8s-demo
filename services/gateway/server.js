// gateway — Node.js / Express. The single API front door ("BFF").
//
// The UI only ever talks to the gateway (same-origin /api/*). The gateway then
// calls the OTHER services by their Kubernetes Service names:
//   http://contacts-service:8000   (CRUD)
//   http://search-service:8080     (filtered search)
// Those hostnames resolve via the cluster's built-in DNS — that is Kubernetes
// "service discovery", the concept this whole project is built to demonstrate.
//
// Node 20 has a built-in global fetch(), so we need no HTTP-client dependency.

const express = require("express");

const app = express();
app.use(express.json());

// Service URLs come from the ConfigMap in k8s; defaults keep local dev working.
const CONTACTS_URL = process.env.CONTACTS_URL || "http://localhost:8000";
const SEARCH_URL = process.env.SEARCH_URL || "http://localhost:8080";

// process.env.HOSTNAME is the POD NAME inside Kubernetes. We echo it so that,
// after `kubectl scale deploy/gateway --replicas=3`, repeated calls to
// /api/health visibly bounce between different pods — a live load-balancing demo.
const POD = process.env.HOSTNAME || "local";

app.get("/api/health", (req, res) => {
  res.json({ status: "ok", service: "gateway", pod: POD });
});

// --- Contacts CRUD: thin proxy to contacts-service --------------------------
app.get("/api/contacts", async (req, res) => {
  try {
    const r = await fetch(`${CONTACTS_URL}/contacts`);
    res.status(r.status).json(await r.json());
  } catch (e) {
    res.status(502).json({ error: `contacts-service unreachable: ${e.message}` });
  }
});

app.post("/api/contacts", async (req, res) => {
  try {
    const r = await fetch(`${CONTACTS_URL}/contacts`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(req.body),
    });
    res.status(r.status).json(await r.json());
  } catch (e) {
    res.status(502).json({ error: `contacts-service unreachable: ${e.message}` });
  }
});

app.delete("/api/contacts/:id", async (req, res) => {
  try {
    const r = await fetch(`${CONTACTS_URL}/contacts/${req.params.id}`, {
      method: "DELETE",
    });
    res.status(r.status).send();
  } catch (e) {
    res.status(502).json({ error: `contacts-service unreachable: ${e.message}` });
  }
});

// --- Search: proxy to search-service (which in turn calls contacts-service) --
app.get("/api/search", async (req, res) => {
  try {
    const q = encodeURIComponent(req.query.q || "");
    const r = await fetch(`${SEARCH_URL}/search?q=${q}`);
    res.status(r.status).json(await r.json());
  } catch (e) {
    res.status(502).json({ error: `search-service unreachable: ${e.message}` });
  }
});

app.listen(3000, () => console.log(`gateway listening on :3000 (pod ${POD})`));
