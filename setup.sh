#!/bin/bash
set -e

echo "=== PlatformPilot Setup ==="

echo "[1/6] Creating kind cluster..."
kind create cluster --config k8s/kind-cluster.yaml --name platformpilot 2>/dev/null || echo "Cluster already exists"
kubectl cluster-info --context kind-platformpilot

echo "[2/6] Applying Kubernetes manifests..."
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/rbac.yaml
kubectl apply -f k8s/demo-app.yaml
kubectl wait --for=condition=available deployment/payments-service --timeout=60s -n default
kubectl wait --for=condition=available deployment/api-gateway --timeout=60s -n default

echo "[3/6] Setting up Python virtualenv..."
python3 -m venv venv
source venv/bin/activate
pip install --quiet -r requirements.txt

echo "[4/6] Setting up .env..."
if [ ! -f .env ]; then
  cp .env.example .env
  echo "IMPORTANT: Edit .env and add your GEMINI_API_KEY"
fi

echo "[5/6] Starting OPA server..."
docker run -d --name opa \
  -p 8181:8181 \
  -v $(pwd)/policies:/policies:ro \
  openpolicyagent/opa:0.68.0 \
  run --server --addr=0.0.0.0:8181 /policies 2>/dev/null || echo "OPA already running"

echo "[6/6] Starting PlatformPilot API..."
source venv/bin/activate
nohup uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload > /tmp/platformpilot-api.log 2>&1 &
echo "API started (PID $!)"

nohup streamlit run ui/app.py --server.port 8501 --server.address 0.0.0.0 > /tmp/platformpilot-ui.log 2>&1 &
echo "UI started (PID $!)"

echo ""
echo "=== PlatformPilot Ready ==="
echo "API:  http://$(curl -s ifconfig.me 2>/dev/null || echo 'localhost'):8000"
echo "UI:   http://$(curl -s ifconfig.me 2>/dev/null || echo 'localhost'):8501"
echo "OPA:  http://localhost:8181"
echo ""
echo "Next: Edit .env with your GEMINI_API_KEY, then refresh the UI"
