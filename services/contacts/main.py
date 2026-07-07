"""contacts-service — the ONLY service that owns the database.

A tiny FastAPI CRUD API for phone-book contacts, backed by PostgreSQL.
It creates its own table on startup (CREATE TABLE IF NOT EXISTS), so there is
no separate migration step to run — keeping this learning project minimal.

Env vars (injected by Kubernetes from a ConfigMap + Secret):
  PGHOST      hostname of the Postgres Service        (e.g. "postgres")
  PGPORT      Postgres port                            (default 5432)
  PGDATABASE  database name                            (e.g. "contacts")
  PGUSER      database user                            (e.g. "contacts")
  PGPASSWORD  database password                        (from the Secret)
"""

import os

import psycopg2
import psycopg2.extras
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="contacts-service")


def connect():
    """Open a fresh connection using the standard PG* env vars.

    psycopg2 reads PGHOST/PGPORT/PGDATABASE/PGUSER/PGPASSWORD from the
    environment automatically, which is exactly how Kubernetes will hand us
    the config (ConfigMap) and password (Secret).
    """
    return psycopg2.connect(
        host=os.getenv("PGHOST", "localhost"),
        port=os.getenv("PGPORT", "5432"),
        dbname=os.getenv("PGDATABASE", "contacts"),
        user=os.getenv("PGUSER", "contacts"),
        password=os.getenv("PGPASSWORD", ""),
    )


@app.on_event("startup")
def init_db():
    """Create the contacts table once, when the pod starts."""
    conn = connect()
    with conn, conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS contacts (
                id    SERIAL PRIMARY KEY,
                name  TEXT NOT NULL,
                phone TEXT NOT NULL
            )
            """
        )
    conn.close()


class ContactIn(BaseModel):
    name: str
    phone: str


@app.get("/health")
def health():
    """Readiness/liveness probe target. Confirms the DB is reachable too."""
    try:
        conn = connect()
        conn.close()
    except Exception as exc:  # noqa: BLE001 — surface any DB failure to k8s
        raise HTTPException(status_code=503, detail=f"db unreachable: {exc}")
    return {"status": "ok", "service": "contacts-service"}


@app.get("/contacts")
def list_contacts():
    conn = connect()
    with conn, conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute("SELECT id, name, phone FROM contacts ORDER BY id")
        rows = cur.fetchall()
    conn.close()
    return rows


@app.post("/contacts", status_code=201)
def add_contact(contact: ContactIn):
    conn = connect()
    with conn, conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(
            "INSERT INTO contacts (name, phone) VALUES (%s, %s) RETURNING id, name, phone",
            (contact.name, contact.phone),
        )
        row = cur.fetchone()
    conn.close()
    return row


@app.delete("/contacts/{contact_id}", status_code=204)
def delete_contact(contact_id: int):
    conn = connect()
    with conn, conn.cursor() as cur:
        cur.execute("DELETE FROM contacts WHERE id = %s", (contact_id,))
        deleted = cur.rowcount
    conn.close()
    if deleted == 0:
        raise HTTPException(status_code=404, detail="contact not found")
