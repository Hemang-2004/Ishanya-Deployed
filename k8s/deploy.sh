#!/usr/bin/env bash
###############################################################################
# deploy.sh — One-command Kubernetes deployment for Ishanya Connect
#
# Usage:
#   ./k8s/deploy.sh                      # apply all manifests
#   ./k8s/deploy.sh --build              # build & push images first
#   ./k8s/deploy.sh --teardown           # delete all K8s resources
###############################################################################
set -euo pipefail

NAMESPACE="ishanya"
REGISTRY="${REGISTRY:-docker.io/yourorg}"   # override with your registry
BACKEND_TAG="${BACKEND_TAG:-latest}"
FRONTEND_TAG="${FRONTEND_TAG:-latest}"

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
info()    { echo -e "${GREEN}[INFO]${NC}  $*"; }
warn()    { echo -e "${YELLOW}[WARN]${NC}  $*"; }
err()     { echo -e "${RED}[ERROR]${NC} $*"; exit 1; }

# ── Prerequisites ─────────────────────────────────────────────────────────────
command -v kubectl >/dev/null 2>&1 || err "kubectl not found"

# ── Flags ─────────────────────────────────────────────────────────────────────
BUILD=false
TEARDOWN=false

for arg in "$@"; do
  case $arg in
    --build)    BUILD=true ;;
    --teardown) TEARDOWN=true ;;
  esac
done

# ── Teardown ──────────────────────────────────────────────────────────────────
if [[ "$TEARDOWN" == "true" ]]; then
  warn "Deleting all Ishanya resources in namespace '${NAMESPACE}'..."
  kubectl delete namespace "$NAMESPACE" --ignore-not-found
  info "Teardown complete."
  exit 0
fi

# ── Build & Push ──────────────────────────────────────────────────────────────
if [[ "$BUILD" == "true" ]]; then
  info "Building backend image..."
  docker build -t "${REGISTRY}/ishanya-backend:${BACKEND_TAG}" ./backend
  docker push "${REGISTRY}/ishanya-backend:${BACKEND_TAG}"

  info "Building frontend image..."
  docker build -t "${REGISTRY}/ishanya-frontend:${FRONTEND_TAG}" ./frontend
  docker push "${REGISTRY}/ishanya-frontend:${FRONTEND_TAG}"
fi

# ── Apply Manifests ───────────────────────────────────────────────────────────
info "Creating namespace..."
kubectl apply -f k8s/namespace.yaml

info "Applying secrets & config..."
kubectl apply -f k8s/secrets.yaml
kubectl apply -f k8s/configmap.yaml

info "Deploying PostgreSQL..."
kubectl apply -f k8s/postgres/statefulset.yaml
kubectl apply -f k8s/postgres/service.yaml
kubectl wait --for=condition=ready pod -l app=postgres -n "$NAMESPACE" --timeout=120s

info "Deploying Redis Cluster..."
kubectl apply -f k8s/redis/configmap.yaml
kubectl apply -f k8s/redis/statefulset.yaml
kubectl apply -f k8s/redis/service.yaml

info "Waiting for Redis pods to be ready..."
kubectl wait --for=condition=ready pod -l app=redis-cluster -n "$NAMESPACE" --timeout=180s

info "Running Redis Cluster init job..."
kubectl delete job redis-cluster-init -n "$NAMESPACE" --ignore-not-found
kubectl apply -f k8s/redis/cluster-init-job.yaml
kubectl wait --for=condition=complete job/redis-cluster-init -n "$NAMESPACE" --timeout=120s

info "Deploying Backend..."
kubectl apply -f k8s/backend/deployment.yaml
kubectl apply -f k8s/backend/service.yaml
kubectl apply -f k8s/backend/hpa.yaml

info "Waiting for backend pods..."
kubectl wait --for=condition=ready pod -l app=backend -n "$NAMESPACE" --timeout=180s

info "Deploying Frontend..."
kubectl apply -f k8s/frontend/deployment.yaml
kubectl apply -f k8s/frontend/service.yaml

info "Applying Ingress..."
kubectl apply -f k8s/ingress.yaml

# ── Status ────────────────────────────────────────────────────────────────────
echo ""
info "=== Deployment complete ==="
kubectl get pods    -n "$NAMESPACE"
kubectl get svc     -n "$NAMESPACE"
kubectl get ingress -n "$NAMESPACE"
kubectl get hpa     -n "$NAMESPACE"
