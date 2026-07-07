# 📇 Contacts on Kubernetes — a hands-on Docker + k8s tutorial

A tiny **phone-book manager** built as **4 polyglot microservices**, designed to
teach Docker and Kubernetes from scratch on your local machine (WSL2 + kind).

You will build 4 container images, spin up a local Kubernetes cluster, deploy the
whole app, and practice the `kubectl` skills interviewers ask about:
**Deployments, Services, service discovery, Ingress, StatefulSets, ConfigMaps,
Secrets, health probes, scaling, rolling updates, and self-healing.**

> You run every command yourself in your terminal. Copy-paste, then watch what
> happens — the learning is in observing the cluster react.

---

## Contents
0. [Docker 101 — image vs container](#0-docker-101--image-vs-container)
1. [Kubernetes 101 — the vocabulary](#1-kubernetes-101--the-vocabulary)
2. [Prerequisites](#2-prerequisites)
3. [Tour of the app](#3-tour-of-the-app)
4. [Step 1 — Build the 4 images](#4-step-1--build-the-4-images)
5. [Step 2 — Create the cluster + Ingress](#5-step-2--create-the-cluster--ingress)
6. [Step 3 — Load images into the cluster](#6-step-3--load-images-into-the-cluster)
7. [Step 4 — Deploy the app](#7-step-4--deploy-the-app)
8. [Step 5 — Access it](#8-step-5--access-it)
9. [Step 6 — kubectl practice drills](#9-step-6--kubectl-practice-drills)
10. [Troubleshooting](#10-troubleshooting)
11. [Teardown](#11-teardown)
12. [Interview cheat-sheet](#12-interview-cheat-sheet)

---

## 0. Docker 101 — image vs container

This is the single most important distinction, so let's nail it:

| | **Image** | **Container** |
|---|---|---|
| What | A frozen, read-only **template** — a filesystem snapshot + the command to run | A running **instance** of an image |
| Analogy | A class, or a `.iso` file | An object created from the class; a booted VM from the iso |
| State | Inert, on disk, shareable | Alive, has a process (PID 1), has a writable layer |
| Count | One image… | …can start many containers |

**A `Dockerfile` is the recipe that bakes an image.** When you run
`docker build`, Docker executes each line and stacks the results into **layers**.
Layers are cached: if a line's inputs didn't change, Docker reuses the cached
layer instead of redoing the work. That's why every Dockerfile here copies
dependency files *before* source code — so editing code doesn't bust the
(slow) dependency-install layer.

**The lifecycle:**
```
Dockerfile  --docker build-->  Image  --docker run-->  Container
```

Useful commands (try them after Step 1):
```bash
docker images        # list images you've built/pulled  (the templates)
docker ps            # list RUNNING containers            (the instances)
docker ps -a         # include stopped containers
```

**Where does Kubernetes fit?** k8s doesn't run images directly. It wraps a
container in a **Pod**, and keeps N identical Pods alive with a **Deployment**.
So the full ladder is:

```
image → container → Pod → Deployment
```

---

## 1. Kubernetes 101 — the vocabulary

You only need these seven words to follow this tutorial:

| Term | One-liner |
|---|---|
| **Cluster** | A set of machines ("nodes") k8s manages. `kind` fakes one inside Docker. |
| **Pod** | The smallest deployable unit — usually one container. Pods are disposable. |
| **Deployment** | Keeps a desired number of identical Pods running; recreates them if they die (self-healing) and does rolling updates. |
| **Service** | A stable name + virtual IP for a set of Pods. Pods come and go; the Service name doesn't. This is how services find each other (**cluster DNS / service discovery**). |
| **Ingress** | HTTP router at the edge of the cluster: maps `host/path` → Service. |
| **ConfigMap / Secret** | Config (non-secret) and credentials (secret), injected into Pods as env vars — keeps config *out* of images. |
| **StatefulSet + PVC** | Like a Deployment but for stateful things (databases): stable identity + durable storage (PersistentVolumeClaim). |

---

## 2. Prerequisites

You should already have these (this tutorial's environment does):

```bash
docker ps          # Docker daemon reachable (you're in the 'docker' group)
kind version       # e.g. kind v0.32.0
kubectl version --client   # e.g. v1.36.x
```

If `docker ps` says *permission denied*, run `newgrp docker` (or open a fresh
terminal) so your shell picks up the `docker` group.

Everything else (the cluster, the images) this tutorial creates from scratch.

---

## 3. Tour of the app

```
 Browser ──► Ingress (phonebook.local)
                 │  /     ─────────────► ui              (nginx + vanilla JS)
                 │  /api  ─────────────► gateway         (Node/Express :3000)
                                            │ http://contacts-service:8000
                                            │ http://search-service:8080
                        ┌───────────────────┴───────────────────┐
                        ▼                                        ▼
              contacts-service (Python/FastAPI :8000)   search-service (Go :8080)
                        │  owns the schema + CRUD               │ calls contacts-service,
                        ▼                                        │ filters by ?q=
                   postgres (StatefulSet + PVC, :5432) ◄─────────┘
```

| Service | Language | Job |
|---|---|---|
| **ui** | static HTML/JS + nginx | The web page. Calls `/api/*` only. |
| **gateway** | Node.js / Express | API front door. Fans out to the two services below. |
| **contacts-service** | Python / FastAPI | CRUD contacts. The **only** service that touches Postgres. |
| **search-service** | Go (stdlib only) | Filters contacts. Calls contacts-service over HTTP — no DB. |
| **postgres** | PostgreSQL 16 | Durable storage (StatefulSet + PVC). |

Every arrow between services is a **k8s DNS lookup** — the gateway literally
opens `http://contacts-service:8000` and the cluster resolves that name. That's
service discovery, and it's the heart of what this project demonstrates.

---

## 4. Step 1 — Build the 4 images

Run these from the repo root. Each `docker build` turns a folder + its
`Dockerfile` into an image tagged `name:local`.

```bash
docker build -t contacts-service:local services/contacts
docker build -t search-service:local   services/search
docker build -t gateway:local          services/gateway
docker build -t ui:local               ui
```

Now compare their sizes — this is the **multi-stage build payoff**:

```bash
docker images | grep -E 'contacts-service|search-service|gateway|ui'
```

You'll see something like:

```
contacts-service   local   ~150MB   # Python interpreter + deps (single stage)
gateway            local   ~140MB   # Node runtime + node_modules
ui                 local   ~50MB    # nginx + one HTML file
search-service     local   ~10MB    # just a static Go binary on distroless!
```

> **Why is Go so tiny?** `services/search/Dockerfile` is *multi-stage*: it
> compiles with the full 800 MB Go toolchain in stage 1, then copies **only the
> compiled binary** onto a near-empty `distroless` base in stage 2. The
> toolchain never ships. This "build heavy, ship light" pattern is a favorite
> interview topic.

---

## 5. Step 2 — Create the cluster + Ingress

Create a single-node cluster. The config file maps host ports 80/443 into the
cluster so the Ingress is reachable from your browser:

```bash
kind create cluster --name contacts --config k8s/kind-config.yaml
```

Point `kubectl` at it and confirm (kind sets your context automatically):

```bash
kubectl cluster-info --context kind-contacts
kubectl get nodes
```

Install the **ingress-nginx** controller (the thing that turns our Ingress
object into actual HTTP routing). This is the one image pulled from the internet:

```bash
kubectl apply -f https://raw.githubusercontent.com/kubernetes/ingress-nginx/controller-v1.11.3/deploy/static/provider/kind/deploy.yaml
```

Wait for it to be ready before continuing (otherwise the Ingress won't route):

```bash
kubectl wait --namespace ingress-nginx \
  --for=condition=ready pod \
  --selector=app.kubernetes.io/component=controller \
  --timeout=120s
```

---

## 6. Step 3 — Load images into the cluster

**Critical step — the #1 beginner gotcha.** Your images live in your host's
Docker, but the kind cluster is a *separate* Docker environment. It cannot see
them, and since they aren't in any registry, k8s can't pull them either. You
must explicitly load each image into the cluster:

```bash
kind load docker-image contacts-service:local --name contacts
kind load docker-image search-service:local   --name contacts
kind load docker-image gateway:local          --name contacts
kind load docker-image ui:local               --name contacts
```

> Forget this and your pods get stuck in **`ImagePullBackOff`**. (Our manifests
> also set `imagePullPolicy: IfNotPresent` so k8s uses the loaded copy instead
> of trying to pull.)

---

## 7. Step 4 — Deploy the app

Apply the manifests **in order**. First the namespace:

```bash
kubectl apply -f k8s/00-namespace.yaml
```

Create the **Secret** with the Postgres password (imperatively — so no real
secret is ever committed to git). Pick any password you like:

```bash
kubectl create secret generic contacts-secret \
  --namespace contacts \
  --from-literal=PGPASSWORD='supersecret123'
```

Now the config and the workloads:

```bash
kubectl apply -f k8s/10-configmap.yaml
kubectl apply -f k8s/20-postgres.yaml
kubectl apply -f k8s/30-contacts.yaml
kubectl apply -f k8s/40-search.yaml
kubectl apply -f k8s/50-gateway.yaml
kubectl apply -f k8s/60-ui.yaml
kubectl apply -f k8s/70-ingress.yaml
```

> ⚠️ Do **not** run `kubectl apply -f k8s/` (the whole folder): it would also
> try to apply `kind-config.yaml` (not a k8s object) and
> `15-secret.example.yaml` (a placeholder that would clobber your real secret).

Watch everything come up (Ctrl-C when all show `Running` / `READY 1/1`):

```bash
kubectl get pods -n contacts -w
```

Expected end state:
```
NAME                                READY   STATUS    RESTARTS   AGE
contacts-service-xxxxxxxxx-xxxxx     1/1     Running   0          40s
gateway-xxxxxxxxx-xxxxx              1/1     Running   0          40s
postgres-0                           1/1     Running   0          60s
search-service-xxxxxxxxx-xxxxx       1/1     Running   0          40s
ui-xxxxxxxxx-xxxxx                   1/1     Running   0          40s
```

> `postgres-0` (not a random suffix) — that stable name is the StatefulSet at
> work. `contacts-service` may show a few seconds in `Init:0/1` while its
> **initContainer** waits for Postgres. That's expected.

---

## 8. Step 5 — Access it

### The easy path — `port-forward` + curl (no hosts file needed)

Forward the gateway's port to your machine and hit the API directly:

```bash
kubectl port-forward -n contacts svc/gateway 3000:3000
```

In another terminal:
```bash
curl localhost:3000/api/health
# {"status":"ok","service":"gateway","pod":"gateway-..."}

curl -X POST localhost:3000/api/contacts \
  -H 'content-type: application/json' \
  -d '{"name":"Alice","phone":"+34600111222"}'

curl localhost:3000/api/contacts
# [{"id":1,"name":"Alice","phone":"+34600111222"}]

curl 'localhost:3000/api/search?q=ali'
# [{"id":1,"name":"Alice","phone":"+34600111222"}]   ← proves gateway→search→contacts
```

### The full path — the UI in your browser (via Ingress)

The Ingress serves the app at `http://phonebook.local`. You need that hostname
to resolve to `127.0.0.1`.

**WSL2 gotcha:** your browser runs on **Windows**, not inside WSL — so edit the
**Windows** hosts file, not WSL's `/etc/hosts`. Open an *Administrator* Notepad
and add this line to `C:\Windows\System32\drivers\etc\hosts`:

```
127.0.0.1 phonebook.local
```

(WSL2 forwards `localhost`/`127.0.0.1` from Windows into WSL, and kind mapped
port 80 there, so this reaches the Ingress.)

Then open **http://phonebook.local** in your browser. Add contacts, search,
delete — the UI drives the whole microservice chain.

> Prefer to test from inside WSL without touching Windows? Use:
> ```bash
> curl -H 'Host: phonebook.local' http://localhost/api/contacts
> ```

---

## 9. Step 6 — kubectl practice drills

These are the muscle-memory exercises. Do them all — they're exactly what gets
asked in interviews.

**Inspect:**
```bash
kubectl get all -n contacts                 # everything at a glance
kubectl describe pod -n contacts -l app=contacts-service   # events, why a pod is unhappy
kubectl logs -n contacts -l app=contacts-service           # app stdout
kubectl exec -it -n contacts deploy/contacts-service -- sh # shell INSIDE a container
kubectl get events -n contacts --sort-by=.lastTimestamp
```

**Self-healing** — delete a pod and watch the Deployment recreate it. Your data
survives because it's on the Postgres PVC:
```bash
kubectl delete pod -n contacts -l app=contacts-service
kubectl get pods -n contacts -w        # a new pod appears within seconds
```

**Scaling + load-balancing** — scale the gateway and watch requests bounce
across pods (the `pod` field changes):
```bash
kubectl scale deploy/gateway -n contacts --replicas=3
kubectl get pods -n contacts -l app=gateway
# hammer the health endpoint (keep the port-forward running):
for i in $(seq 6); do curl -s localhost:3000/api/health | grep -o '"pod":"[^"]*"'; done
```

**Rolling update + rollback:**
```bash
kubectl rollout restart deploy/gateway -n contacts       # rolling restart
kubectl rollout status  deploy/gateway -n contacts
kubectl rollout history deploy/gateway -n contacts
kubectl rollout undo    deploy/gateway -n contacts       # roll back one revision
```

**Prove Postgres persistence survives a DB pod restart:**
```bash
kubectl delete pod postgres-0 -n contacts
kubectl get pods -n contacts -w          # postgres-0 comes back...
curl localhost:3000/api/contacts         # ...and Alice is still there
```

---

## 10. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| Pod stuck `ImagePullBackOff` / `ErrImageNeverPull` | Image not loaded into kind | Re-run `kind load docker-image <name>:local --name contacts` |
| Pod `CrashLoopBackOff` | App erroring on startup | `kubectl logs -n contacts <pod>` — read the actual error |
| `contacts-service` stuck in `Init:0/1` for long | Postgres not ready / wrong Service name | `kubectl logs -n contacts <pod> -c wait-for-postgres`; check `kubectl get pods -n contacts` |
| Pod `Pending` | PVC unbound or not enough resources | `kubectl describe pod -n contacts <pod>` → look at Events |
| `502` from `/api/...` | gateway can't reach a downstream service | check that service's pod is `Running`; verify names in `k8s/10-configmap.yaml` |
| Browser can't open `phonebook.local` | hosts entry missing / ingress not ready | add the Windows hosts line; `kubectl get pods -n ingress-nginx` |
| `psql: password authentication failed` in contacts logs | Secret password mismatch | you changed the Secret after Postgres initialized its data — `kubectl delete pvc data-postgres-0 -n contacts` then redeploy Postgres |

General rule: **`kubectl describe` shows you *why* (Events); `kubectl logs`
shows you *what the app said*.** Those two commands solve 90% of problems.

---

## 11. Teardown

Delete just the app (keep the cluster):
```bash
kubectl delete namespace contacts
```

Delete the whole cluster:
```bash
kind delete cluster --name contacts
```

Remove the built images from your host Docker (optional):
```bash
docker rmi contacts-service:local search-service:local gateway:local ui:local
```

---

## 12. Interview cheat-sheet

Things you can now say you've done hands-on:

- **"I containerized a polyglot app"** — Python, Node, and Go services, each with
  its own Dockerfile, including a **multi-stage Go build** producing a ~10 MB
  distroless image vs a ~150 MB Python one.
- **"Image vs container"** — an image is the read-only template; a container is a
  running instance. Pods wrap containers; Deployments keep N Pods alive.
- **"Service discovery"** — services call each other by **Service name** via
  cluster DNS (`http://contacts-service:8000`), never hard-coded IPs.
- **"Stateful vs stateless"** — Postgres runs as a **StatefulSet** with a **PVC**
  for durable storage and a stable identity (`postgres-0`); the app tiers are
  stateless **Deployments** I can scale freely.
- **"Config vs secrets"** — non-secret config in a **ConfigMap**, the DB password
  in a **Secret**, both injected as env vars so images stay environment-agnostic.
- **"Ingress"** — one host routes `/` to the UI and `/api` to the gateway,
  same-origin so there's no CORS.
- **"Probes + self-healing"** — liveness/readiness probes on `/health`; deleting a
  pod triggers the Deployment to recreate it; an **initContainer** gates the app
  on Postgres readiness.
- **"Rollouts"** — `kubectl rollout restart` / `undo` for zero-downtime updates
  and rollbacks.

**Stretch goals (good "what would you add next?" answers):**
- Horizontal Pod Autoscaler (`kubectl autoscale`, needs metrics-server)
- NetworkPolicies to restrict which services can talk to Postgres
- Helm chart or Kustomize overlays instead of raw YAML
- A real image registry + `imagePullPolicy: Always` instead of `kind load`
- Sealed-secrets / external secret manager instead of a plain Secret
```
