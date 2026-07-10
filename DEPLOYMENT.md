# Ishanya Connect — Deployment Runbook

## Architecture Overview

```
                          ┌─────────────┐
                          │   Internet  │
                          └──────┬──────┘
                                 │ :80
                    ┌────────────▼────────────┐
                    │   NGINX (Load Balancer)  │
                    │  • least_conn to backend │
                    │  • rate limiting         │
                    └──┬──────────────────┬───┘
                       │ /api/*           │ /*
              ┌────────▼────────┐  ┌──────▼──────┐
              │ backend-svc     │  │ frontend-svc │
              │ (ClusterIP)     │  │ (ClusterIP)  │
              └────────┬────────┘  └─────────────┘
             ┌─────────┼──────────┐
             │         │          │
        ┌────▼──┐  ┌───▼───┐  ┌──▼────┐
        │ Flask │  │ Flask │  │ Flask │  3 Gunicorn replicas
        │ :5000 │  │ :5000 │  │ :5000 │  (auto-scales 2-10 via HPA)
        └───┬───┘  └───┬───┘  └───┬───┘
            └──────────┼──────────┘
                       │
          ┌────────────┼────────────┐
          │                         │
   ┌──────▼──────┐   ┌──────────────▼───────────────┐
   │  PostgreSQL │   │     Redis Cluster (6 nodes)   │
   │  (16-alpine)│   │ M0:7000  M1:7001  M2:7002     │  3 masters (shards)
   │  StatefulSet│   │ R0:7003  R1:7004  R2:7005     │  3 replicas (HA)
   └─────────────┘   └──────────────────────────────┘
```

**Redis Sharding**: 16,384 hash slots split across 3 masters (~5,461 slots each). Each master has a replica for HA failover.

---

## Local Development (Docker Compose)

### Prerequisites
- Docker Desktop >= 4.20 with Docker Compose v2
- 8 GB RAM recommended (Redis cluster needs ~6 containers)

### Quick Start

```bash
# 1. Clone and enter repo
git clone <repo-url>
cd Ishanya-Deployed

# 2. Create .env from template
cp .env.example .env
# Edit .env — fill in GENAI_API_KEY and any custom passwords

# 3. Start everything (first run ~5-10 min for image builds)
docker compose up --build

# 4. Scale backend to 3 replicas
docker compose up --scale backend=3
```

**Services after startup:**

| Service | URL |
|---|---|
| App (via NGINX) | http://localhost |
| API direct | http://localhost:5000 (dev override only) |
| Frontend direct | http://localhost:3000 (dev override only) |
| PostgreSQL | localhost:5432 |
| Redis nodes | localhost:7000-7005 |

### Hot Reload Development

The `docker-compose.override.yml` auto-activates in dev:
- Backend: `flask run --reload` with source mounted
- Frontend: `npm run dev` with HMR

```bash
docker compose up           # picks up override.yml automatically
```

### Verify Redis Cluster Health

```bash
docker exec -it redis-node-0 redis-cli \
  -p 7000 -a redis_cluster_pass --no-auth-warning \
  cluster info | grep cluster_state
# Expected: cluster_state:ok

docker exec -it redis-node-0 redis-cli \
  -p 7000 -a redis_cluster_pass --no-auth-warning \
  cluster nodes
# Shows 6 nodes: 3 masters (M), 3 replicas (S)
```

### Verify Backend Cache

```bash
# First request — DB hit
curl http://localhost/api/admins/stats

# Check Redis for cached key
docker exec -it redis-node-0 redis-cli \
  -p 7000 -a redis_cluster_pass --no-auth-warning \
  keys "ishanya:*"
```

### Useful Commands

```bash
# View logs
docker compose logs -f backend
docker compose logs -f nginx

# Restart only backend
docker compose restart backend

# Tear down (keeps volumes)
docker compose down

# Full reset (destroys data volumes)
docker compose down -v
```

---

## Production Kubernetes Deployment

### Prerequisites
- `kubectl` configured against your cluster (minikube, k3s, EKS, GKE, AKS)
- NGINX Ingress Controller installed
- Container registry (Docker Hub, ECR, GCR, etc.)
- `metrics-server` installed for HPA to work

### Install NGINX Ingress Controller

```bash
kubectl apply -f https://raw.githubusercontent.com/kubernetes/ingress-nginx/controller-v1.10.0/deploy/static/provider/cloud/deploy.yaml
```

### Install Metrics Server (for HPA)

```bash
kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/latest/download/components.yaml
```

### Configure Secrets

> [!CAUTION]
> Never commit real secrets to Git. Use one of:
> - **Sealed Secrets** (`kubeseal`)
> - **External Secrets Operator** (AWS Secrets Manager / Vault)
> - Manual `kubectl create secret` and exclude `k8s/secrets.yaml` from git

```bash
# Option: create secret imperatively (recommended for CI)
kubectl create namespace ishanya
kubectl create secret generic ishanya-secrets \
  --namespace ishanya \
  --from-literal=SECRET_KEY="your-secret" \
  --from-literal=JWT_SECRET_KEY="your-jwt-secret" \
  --from-literal=POSTGRES_USER="ishanya" \
  --from-literal=POSTGRES_PASSWORD="your-pg-password" \
  --from-literal=POSTGRES_DB="ishanya_db" \
  --from-literal=REDIS_PASSWORD="your-redis-password" \
  --from-literal=GENAI_API_KEY="your-gemini-key"
```

### Build & Push Images

```bash
export REGISTRY="your-dockerhub-username"
export BACKEND_TAG="v1.0.0"
export FRONTEND_TAG="v1.0.0"

docker build -t ${REGISTRY}/ishanya-backend:${BACKEND_TAG} ./backend
docker push ${REGISTRY}/ishanya-backend:${BACKEND_TAG}

docker build -t ${REGISTRY}/ishanya-frontend:${FRONTEND_TAG} ./frontend
docker push ${REGISTRY}/ishanya-frontend:${FRONTEND_TAG}
```

Update image references in:
- `k8s/backend/deployment.yaml` -> `image: your-registry/ishanya-backend:v1.0.0`
- `k8s/frontend/deployment.yaml` -> `image: your-registry/ishanya-frontend:v1.0.0`

### Deploy

```bash
# One-command deploy (applies all manifests in correct order with wait conditions)
./k8s/deploy.sh

# Or: build + push + deploy
REGISTRY=yourorg BACKEND_TAG=v1.0.0 ./k8s/deploy.sh --build
```

### Verify Deployment

```bash
# All pods running
kubectl get pods -n ishanya
kubectl get svc -n ishanya
kubectl get ingress -n ishanya
kubectl get hpa -n ishanya

# Health probes
curl http://<INGRESS_IP>/
curl http://<INGRESS_IP>/api/health
curl http://<INGRESS_IP>/api/ready
```

### Rolling Updates (Zero Downtime)

```bash
# Update backend image
kubectl set image deployment/backend backend=yourorg/ishanya-backend:v1.1.0 -n ishanya

# Watch rollout
kubectl rollout status deployment/backend -n ishanya

# Rollback if needed
kubectl rollout undo deployment/backend -n ishanya
```

---

## Redis Cluster Operations

### Check Cluster Status

```bash
# In K8s
kubectl exec -n ishanya redis-cluster-0 -- \
  redis-cli -p 7000 -a "${REDIS_PASSWORD}" --no-auth-warning cluster info

# Slot distribution
kubectl exec -n ishanya redis-cluster-0 -- \
  redis-cli -p 7000 -a "${REDIS_PASSWORD}" --no-auth-warning cluster slots
```

### Manual Failover Test

```bash
# Simulate master failure
kubectl delete pod redis-cluster-0 -n ishanya
# Watch replica promote to master
kubectl exec -n ishanya redis-cluster-1 -- \
  redis-cli -p 7000 -a "${REDIS_PASSWORD}" --no-auth-warning cluster nodes
```

---

## Database Operations

### Connect to PostgreSQL

```bash
# Docker Compose
docker exec -it ishanya-deployed-postgres-1 \
  psql -U ishanya -d ishanya_db

# Kubernetes
kubectl exec -it postgres-0 -n ishanya -- \
  psql -U ishanya -d ishanya_db
```

### Backup

```bash
# Docker Compose
docker exec ishanya-deployed-postgres-1 \
  pg_dump -U ishanya ishanya_db > backup_$(date +%Y%m%d).sql

# Kubernetes
kubectl exec postgres-0 -n ishanya -- \
  pg_dump -U ishanya ishanya_db > backup_$(date +%Y%m%d).sql
```

---

## Configuration Reference

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | `postgresql://...` | Full PostgreSQL connection string |
| `REDIS_CLUSTER_NODES` | `localhost:7000,...` | Comma-separated cluster bootstrap nodes |
| `REDIS_PASSWORD` | `redis_cluster_pass` | Auth password (all nodes) |
| `SECRET_KEY` | *(required)* | Flask session signing key |
| `JWT_SECRET_KEY` | *(required)* | JWT signing key |
| `JWT_EXPIRES_SECONDS` | `86400` | Token TTL (24 hours) |
| `GUNICORN_WORKERS` | `4` | Gunicorn worker count |
| `GUNICORN_THREADS` | `2` | Threads per worker |
| `CACHE_DEFAULT_TIMEOUT` | `300` | Cache TTL in seconds |
| `RATELIMIT_DEFAULT` | `200 per minute` | Global API rate limit |
| `GENAI_API_KEY` | *(required)* | Google Gemini API key |

---

## Teardown

```bash
# Docker Compose
docker compose down -v           # removes containers + data volumes

# Kubernetes
./k8s/deploy.sh --teardown       # deletes entire ishanya namespace
```
