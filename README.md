<div align="center">

<img src="https://img.shields.io/badge/Ishanya_Connect-Special_Education_Platform-6366f1?style=for-the-badge&logo=graduation-cap&logoColor=white" alt="Ishanya Connect" />

<br/>
<br/>

[![Flask](https://img.shields.io/badge/Flask-3.0.3-000000?style=flat-square&logo=flask)](https://flask.palletsprojects.com/)
[![Next.js](https://img.shields.io/badge/Next.js-15.1-000000?style=flat-square&logo=next.js)](https://nextjs.org/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?style=flat-square&logo=postgresql&logoColor=white)](https://postgresql.org/)
[![Redis](https://img.shields.io/badge/Redis_Cluster-7.2-DC382D?style=flat-square&logo=redis&logoColor=white)](https://redis.io/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=flat-square&logo=docker&logoColor=white)](https://docs.docker.com/compose/)
[![Kubernetes](https://img.shields.io/badge/Kubernetes-Ready-326CE5?style=flat-square&logo=kubernetes&logoColor=white)](https://kubernetes.io/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=flat-square)](LICENSE)

<h1>Ishanya Connect</h1>
<p><strong>A full-stack special education management platform — AI-powered, containerised, and production-ready.</strong></p>

[Features](#-features) · [Architecture](#-architecture) · [Quick Start](#-quick-start) · [Kubernetes](#-kubernetes-deployment) · [API Docs](#-api-reference) · [Contributing](#-contributing)

</div>

---

## ✨ Features

### 👨‍💼 Administrators
- Real-time dashboard with analytics and KPIs
- Program creation, monitoring, and lifecycle management
- Student & educator registration approval workflows
- Bulk student import via Excel / CSV
- Performance reporting and resource allocation

### 👩‍🏫 Educators
- Per-student progress tracking across terms
- Feedback and structured assessment submission
- Parent–educator messaging
- Program-specific tools and analytics

### 👦 Students / Parents
- Personalised learning dashboard
- Term-wise feedback and performance insights
- Direct communication with educators
- Learning resource access

### 🤖 AI-Powered Features
- **OCR document processing** (Aadhaar cards, CVs, medical reports) via EasyOCR
- **Automated data extraction** from PDFs using PDFMiner & Gemini
- **AI-generated insights** on student performance (Google Gemini)
- **Personalised learning recommendations**

---

## 🏗️ Architecture

```
                          ┌───────────────────┐
                          │     Internet       │
                          └────────┬──────────┘
                                   │ :80
                     ┌─────────────▼────────────┐
                     │   NGINX  (Load Balancer)  │
                     │  • least_conn routing     │
                     │  • rate limiting (30 r/s) │
                     │  • gzip + keep-alive      │
                     └──┬───────────────────┬────┘
                        │ /api/*            │ /*
              ┌──────────▼──────┐  ┌────────▼──────────┐
              │  backend-svc    │  │   frontend-svc     │
              │  (ClusterIP)    │  │   (ClusterIP)      │
              └──────┬──────────┘  └────────────────────┘
          ┌──────────┼──────────────┐
          │          │              │
     ┌────▼───┐  ┌───▼────┐  ┌─────▼──┐
     │ Flask  │  │ Flask  │  │ Flask  │  ← 3 Gunicorn replicas
     │ :5000  │  │ :5000  │  │ :5000  │    HPA: auto-scales 2 → 10
     └────┬───┘  └───┬────┘  └─────┬──┘
          └──────────┼──────────────┘
                     │
       ┌─────────────┴──────────────────────┐
       │                                     │
┌──────▼──────┐      ┌──────────────────────▼──────────────────┐
│ PostgreSQL  │      │         Redis Cluster  (6 nodes)         │
│ 16-alpine   │      │  Master-0:7000   Master-1:7001  Master-2:7002  │
│ StatefulSet │      │  Replica-0:7003  Replica-1:7004 Replica-2:7005 │
│ 10Gi PVC    │      │  16,384 hash-slots  •  AOF persistence   │
└─────────────┘      └─────────────────────────────────────────┘
```

### Redis Cluster — Sharding Model

| Master Node | Hash Slots | Replica Node | Purpose |
|:-----------:|:----------:|:------------:|---------|
| `redis-0` (M) | 0 – 5460 | `redis-3` (R) | JWT blacklist, session keys |
| `redis-1` (M) | 5461 – 10922 | `redis-4` (R) | API response cache |
| `redis-2` (M) | 10923 – 16383 | `redis-5` (R) | Rate-limit counters |

Each master owns ~⅓ of the key-space. Replicas promote automatically on master failure (HA).

---

## 🛠️ Tech Stack

| Layer | Technology |
|---|---|
| **Web Frontend** | Next.js 15, React 19, TypeScript, Tailwind CSS, Shadcn UI, Recharts |
| **Mobile App** | React Native, Expo, React Navigation, AsyncStorage |
| **Backend API** | Python 3.12, Flask 3.0, Gunicorn, Flask-JWT-Extended |
| **ORM / DB** | SQLAlchemy 2.0, PostgreSQL 16 (connection pool: 10 + 20 overflow) |
| **Cache / Queue** | Redis 7.2 Cluster (3 master + 3 replica), Flask-Caching, Flask-Limiter |
| **AI / OCR** | Google Gemini, EasyOCR, PDFMiner.six, Pillow, PDF2Image |
| **Container** | Docker, Docker Compose v2, multi-stage Dockerfiles |
| **Orchestration** | Kubernetes (StatefulSets, Deployments, HPA, Ingress) |
| **Proxy / LB** | NGINX (least_conn, rate limiting, gzip, keep-alive) |
| **Auth** | JWT (access tokens) + Redis blacklist for token revocation |

---

## 🚀 Quick Start

### Prerequisites
- **Docker Desktop** ≥ 4.20 (with Compose v2)
- **8 GB RAM** (Redis cluster runs 6 containers)
- A [Google Gemini API key](https://aistudio.google.com/app/apikey)

### 1 · Clone & Configure

```bash
git clone https://github.com/Hemang-2004/Ishanya-Deployed.git
cd Ishanya-Deployed

# Create your local environment file
cp .env.example .env
```

Open `.env` and fill in at minimum:

```env
GENAI_API_KEY=your-google-ai-api-key-here
SECRET_KEY=any-long-random-string
JWT_SECRET_KEY=another-long-random-string
```

### 2 · Launch (first run ≈ 5–10 min)

```bash
docker compose up --build
```

This starts:
| Service | URL |
|---|---|
| 🌐 App | **http://localhost** |
| 🔌 API | http://localhost/api |
| 📊 API health | http://localhost/api/health |
| 🗄️ PostgreSQL | localhost:5432 |
| ⚡ Redis nodes | localhost:7000–7005 |

### 3 · Scale Backend

```bash
# Run 3 backend replicas (load-balanced by NGINX)
docker compose up --scale backend=3 -d
```

### 4 · Hot-Reload Development

`docker-compose.override.yml` activates automatically in dev:

```bash
docker compose up
# Backend: flask --reload (source mounted)
# Frontend: next dev (HMR active)
```

### Verify Everything Works

```bash
# Redis cluster health
docker exec redis-node-0 redis-cli -p 7000 \
  -a redis_cluster_pass --no-auth-warning cluster info | grep cluster_state
# → cluster_state:ok

# Backend readiness (checks DB + Redis)
curl http://localhost/api/ready
# → {"status":"ready","checks":{"database":"ok","redis":"ok"}}
```

---

## ☸️ Kubernetes Deployment

### Prerequisites
- `kubectl` configured to your cluster (minikube, k3s, EKS, GKE, AKS…)
- NGINX Ingress Controller
- Metrics Server (for HPA)

### Install Ingress Controller

```bash
kubectl apply -f https://raw.githubusercontent.com/kubernetes/ingress-nginx/controller-v1.10.0/deploy/static/provider/cloud/deploy.yaml
```

### Create Secrets

```bash
kubectl create namespace ishanya

kubectl create secret generic ishanya-secrets \
  --namespace ishanya \
  --from-literal=SECRET_KEY="your-secret-key" \
  --from-literal=JWT_SECRET_KEY="your-jwt-secret" \
  --from-literal=POSTGRES_USER="ishanya" \
  --from-literal=POSTGRES_PASSWORD="your-db-password" \
  --from-literal=POSTGRES_DB="ishanya_db" \
  --from-literal=REDIS_PASSWORD="your-redis-password" \
  --from-literal=GENAI_API_KEY="your-gemini-key"
```

### Build & Push Images

```bash
export REGISTRY="your-dockerhub-username"

docker build -t ${REGISTRY}/ishanya-backend:latest  ./backend
docker build -t ${REGISTRY}/ishanya-frontend:latest ./frontend

docker push ${REGISTRY}/ishanya-backend:latest
docker push ${REGISTRY}/ishanya-frontend:latest
```

Update `image:` in `k8s/backend/deployment.yaml` and `k8s/frontend/deployment.yaml`.

### One-Command Deploy

```bash
./k8s/deploy.sh
```

The script applies manifests in dependency order, waits for readiness, and prints a final status table.

```bash
# Watch everything come up
kubectl get pods -n ishanya -w

# Verify ingress
kubectl get ingress -n ishanya

# Check HPA
kubectl get hpa -n ishanya
```

### Zero-Downtime Rolling Update

```bash
kubectl set image deployment/backend \
  backend=yourorg/ishanya-backend:v2.0.0 -n ishanya

kubectl rollout status deployment/backend -n ishanya
# Deployment "backend" successfully rolled out

# Rollback if needed
kubectl rollout undo deployment/backend -n ishanya
```

---

## 📁 Project Structure

```
Ishanya-Deployed/
├── backend/                    # Flask API
│   ├── app.py                  # App factory + JWT blacklist + probes
│   ├── config.py               # All config (env-var driven)
│   ├── cache.py                # Redis Cluster client + helpers
│   ├── db.py                   # PostgreSQL pool + startup retry
│   ├── models.py               # SQLAlchemy models
│   ├── routes/                 # Blueprints: auth, educator, student, admin
│   ├── requirements.txt        # Pinned Python deps
│   └── Dockerfile              # Multi-stage (builder → runtime, non-root)
│
├── frontend/                   # Next.js 15 web app
│   ├── app/                    # App router pages
│   ├── components/             # Shadcn + custom components
│   ├── next.config.mjs         # standalone output for Docker
│   └── Dockerfile              # Multi-stage (deps → builder → runner)
│
├── nginx/                      # Reverse proxy
│   ├── nginx.conf              # least_conn LB, rate limiting, gzip
│   ├── proxy_params.conf       # Shared proxy headers
│   └── Dockerfile
│
├── k8s/                        # Kubernetes manifests
│   ├── namespace.yaml
│   ├── secrets.yaml            # (replace values before deploying)
│   ├── configmap.yaml
│   ├── ingress.yaml            # NGINX Ingress (path-based routing)
│   ├── deploy.sh               # One-command deploy script
│   ├── postgres/               # StatefulSet + Service
│   ├── redis/                  # Cluster StatefulSet + Services + Init Job
│   ├── backend/                # Deployment + Service + HPA
│   └── frontend/               # Deployment + Service
│
├── scripts/
│   └── postgres-init.sql       # Extensions (uuid-ossp, pg_stat_statements)
│
├── mobile app/                 # React Native / Expo app
│
├── docker-compose.yml          # Full stack orchestration
├── docker-compose.override.yml # Dev hot-reload overrides
├── .env.example                # Environment variable template
├── DEPLOYMENT.md               # Full operational runbook
└── README.md                   # This file
```

---

## 🌐 API Reference

All API endpoints are prefixed with `/api` when accessed through NGINX.

### Authentication — `/auth`
| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/auth/login` | Login (educator / student / admin) |
| `POST` | `/auth/logout` | Revoke JWT (added to Redis blacklist) |
| `POST` | `/auth/register` | Register new user |
| `GET`  | `/auth/me` | Get current user info |

### Admins — `/admins`
| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET`  | `/admins/stats` | Dashboard metrics |
| `GET`  | `/admins/students` | All students |
| `GET`  | `/admins/educators` | All educators |
| `POST` | `/admins/approve/:id` | Approve registration |
| `GET`  | `/admins/programs` | All programs |
| `POST` | `/admins/programs` | Create program |

### Educators — `/educators`
| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET`  | `/educators/:id` | Educator profile |
| `PUT`  | `/educators/:id` | Update profile |
| `GET`  | `/educators/:id/students` | Assigned students |
| `POST` | `/educators/feedback` | Submit student feedback |

### Students — `/students`
| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET`  | `/students/:id` | Student profile |
| `GET`  | `/students/:id/feedback` | All feedback |
| `GET`  | `/students/:id/assessments` | Assessments |

### Health Probes
| Endpoint | Purpose |
|----------|---------|
| `GET /health` | Kubernetes liveness probe — always 200 if app runs |
| `GET /ready` | Kubernetes readiness — checks DB + Redis connectivity |

---

## ⚙️ Environment Variables

| Variable | Default | Required | Description |
|---|---|:---:|---|
| `SECRET_KEY` | — | ✅ | Flask session signing key |
| `JWT_SECRET_KEY` | — | ✅ | JWT signing key |
| `GENAI_API_KEY` | — | ✅ | Google Gemini API key |
| `DATABASE_URL` | `postgresql://ishanya:ishanya_pass@postgres:5432/ishanya_db` | — | Full PostgreSQL URI |
| `REDIS_CLUSTER_NODES` | `localhost:7000,...7005` | — | Comma-separated bootstrap nodes |
| `REDIS_PASSWORD` | `redis_cluster_pass` | — | Redis auth password |
| `JWT_EXPIRES_SECONDS` | `86400` | — | Token TTL (24h) |
| `GUNICORN_WORKERS` | `4` | — | Worker processes |
| `GUNICORN_THREADS` | `2` | — | Threads per worker |
| `CACHE_DEFAULT_TIMEOUT` | `300` | — | Cache TTL in seconds |
| `RATELIMIT_DEFAULT` | `200 per minute` | — | Global rate limit |
| `CORS_ORIGINS` | `*` | — | Allowed CORS origins |

See [`.env.example`](.env.example) for the full list.

---

## 🔐 Security Features

| Feature | Implementation |
|---|---|
| **JWT Auth** | Short-lived access tokens (24h default) |
| **Token Revocation** | JTI blacklisted in Redis on logout, checked on every request |
| **Password Hashing** | Flask-Bcrypt (bcrypt rounds) |
| **Rate Limiting** | Flask-Limiter backed by Redis — 200 req/min globally, 5 req/min on auth |
| **CORS** | Configurable via `CORS_ORIGINS` env var |
| **Non-root containers** | All Docker images run as UID 1001 |
| **Secret injection** | K8s Secrets / env vars — no hardcoded credentials |
| **DB connection pool** | `pool_pre_ping=True` drops stale connections before use |

---

## 📈 Scaling & Performance

| Component | Default | Max (HPA) | Notes |
|---|:---:|:---:|---|
| Backend replicas | 3 | 10 | Scales on CPU >70% or Memory >80% |
| Gunicorn workers | 4 | — | 4 workers × 2 threads = 8 concurrent requests per pod |
| DB pool size | 10 | +20 overflow | Pre-pinged, recycled every 30 min |
| Redis nodes | 6 | — | 3 shards × replication factor 1 |
| NGINX workers | auto | — | One per CPU core |

---

## 🧪 Testing

```bash
# Backend unit tests (from backend/)
pip install pytest
pytest

# API smoke tests with curl
curl http://localhost/api/health
curl http://localhost/api/ready

# Load test (requires hey or wrk)
hey -n 1000 -c 50 http://localhost/api/health

# Redis cluster verification
docker exec redis-node-0 redis-cli -p 7000 \
  -a redis_cluster_pass --no-auth-warning \
  cluster info
```

---

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch: `git checkout -b feat/amazing-feature`
3. Commit your changes: `git commit -m 'feat: add amazing feature'`
4. Push to your branch: `git push origin feat/amazing-feature`
5. Open a Pull Request

Please follow [Conventional Commits](https://www.conventionalcommits.org/) for commit messages.

---

## 📄 License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.

---

## 🙏 Acknowledgements

- [Ishanya Foundation](https://ishanyaindia.org/) — the inspiration behind this platform
- [Google Gemini](https://deepmind.google/technologies/gemini/) for AI capabilities
- [Shadcn/ui](https://ui.shadcn.com/) for the beautiful component library
- [EasyOCR](https://github.com/JaidedAI/EasyOCR) for document processing

---

<div align="center">

**Made with ❤️ for special education**

⭐ Star this repo if you find it helpful!

</div>