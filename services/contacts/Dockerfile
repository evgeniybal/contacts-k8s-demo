# contacts-service — Python / FastAPI
#
# A SINGLE-STAGE build. Python is interpreted, so the runtime image needs the
# interpreter + our dependencies. We use the "slim" base (Debian minimal) to
# keep it reasonably small (~150 MB) without the pain of Alpine + C extensions
# (psycopg2 wheels install cleanly on slim).

FROM python:3.12-slim

WORKDIR /app

# Install dependencies FIRST, in their own layer. Docker caches layers: as long
# as requirements.txt is unchanged, a code-only edit reuses this cached layer
# and skips re-installing everything. Order matters for build speed.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# App code changes on almost every commit, so it goes in a LATER layer than the
# deps above — otherwise every code edit would bust the deps cache.
COPY main.py .

# Documents the port the app listens on (informational; does not publish it).
EXPOSE 8000

# The process this container runs. When k8s starts a container from this image,
# THIS is what runs as PID 1 inside it.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
