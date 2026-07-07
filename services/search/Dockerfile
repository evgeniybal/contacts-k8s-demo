# search-service — Go, MULTI-STAGE build.
#
# This is the headline Docker lesson of the project: a multi-stage build.
#   Stage 1 ("build") uses the full Go toolchain (~800 MB) to COMPILE the code.
#   Stage 2 copies ONLY the resulting binary onto a near-empty base image.
# The toolchain never ships — the final image is just a static binary on
# `distroless/static` (~2 MB base). Compare its size to the Python image!

# ── Stage 1: compile a static binary ─────────────────────────────────────────
FROM golang:1.23-alpine AS build
WORKDIR /src

# Copy the module file first so `go mod download` is cached until it changes.
COPY go.mod .
RUN go mod download

COPY main.go .

# CGO_ENABLED=0 → a fully static binary (no libc dependency), which is what lets
# us run on an (almost) empty base image in stage 2.
RUN CGO_ENABLED=0 GOOS=linux go build -o /search .

# ── Stage 2: ship ONLY the binary ────────────────────────────────────────────
# distroless/static has no shell, no package manager — just enough to run a
# static Go binary. Tiny attack surface, tiny size.
FROM gcr.io/distroless/static:nonroot
COPY --from=build /search /search
EXPOSE 8080
# Exec form (no shell — distroless has none). This binary is PID 1.
ENTRYPOINT ["/search"]
