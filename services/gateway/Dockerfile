# gateway — Node.js / Express, MULTI-STAGE build.
#
#   Stage 1 ("deps") runs `npm ci` to install node_modules from the lockfile.
#   Stage 2 copies node_modules + source onto a clean runtime image.
# Splitting install from runtime keeps the layer cache tidy and the final image
# free of npm's build caches.

# ── Stage 1: install dependencies ────────────────────────────────────────────
FROM node:20-alpine AS deps
WORKDIR /app
# Copy manifests first so the (slow) npm install layer is cached until deps change.
COPY package.json package-lock.json* ./
# `npm ci` needs a lockfile; if none exists yet, fall back to `npm install`
# (the README's build step generates the lockfile the first time).
RUN npm ci --omit=dev 2>/dev/null || npm install --omit=dev

# ── Stage 2: runtime ─────────────────────────────────────────────────────────
FROM node:20-alpine
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY server.js package.json ./
EXPOSE 3000
CMD ["node", "server.js"]
