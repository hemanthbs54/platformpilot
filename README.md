# PlatformPilot — Agentic SRE

An AI-powered Site Reliability Engineer agent built with **LangGraph**, **FastAPI**, and **Streamlit**. PlatformPilot investigates Kubernetes incidents, queries Prometheus/Loki, and proposes (or executes) remediation actions — with OPA policy enforcement and human-in-the-loop approval before any write operation.

---

## Architecture

```
User Request
    │
    ▼
┌─────────┐     ┌──────────┐     ┌────────┐     ┌──────────────────┐
│ Planner │────▶│ Executor │────▶│ Critic │────▶│ Human Approval   │
│  node   │     │  node    │     │  node  │     │ (write ops only) │
└─────────┘     └──────────┘     └────────┘     └──────────────────┘
                     │                                    │
              kubectl / Prometheus                  OPA policy
              / Loki tools                          check gate
```

- **Planner** — creates a safe, step-by-step investigation plan
- **Executor** — runs read tools (kubectl, metrics, logs), then proposes an action
- **Critic** — reviews blast radius and safety before any write
- **OPA Gate** — enforces policy (e.g., block production restarts without approval)
- **Human Approval** — surfaced via UI before any destructive action is applied

---

## Features

- Multi-LLM support: Groq, OpenAI, Anthropic, Gemini (switch via env var or UI)
- LangGraph stateful agent workflow with conditional edges
- Dry-run mode for all write operations (kubectl dry-run first)
- OPA policy enforcement for write actions
- Langfuse observability for all LLM traces
- Streamlit UI + FastAPI REST backend
- Kubernetes deployment via Helm chart
- Eval harness for scoring agent responses

---

## Quick Start

### Prerequisites

- Python 3.11+
- Docker & Docker Compose
- A running Kubernetes cluster (or `kind` for local)
- At least one LLM API key (Groq is free: [console.groq.com](https://console.groq.com))

### 1. Clone & configure

```bash
git clone https://github.com/thorathharish/platformpilot-agentic-sre.git
cd platformpilot-agentic-sre
cp .env.example .env
# Edit .env and fill in your API keys
```

### 2. Run with Docker Compose

```bash
docker compose up --build
```

| Service | URL |
|---------|-----|
| Streamlit UI | http://localhost:8501 |
| FastAPI API | http://localhost:8000 |
| OPA server | http://localhost:8181 |

### 3. Run locally (without Docker)

```bash
pip install -r requirements.txt
# Terminal 1 — API
uvicorn api.main:app --reload --port 8000
# Terminal 2 — UI
streamlit run ui/app.py
```

---

## Environment Variables

Copy `.env.example` to `.env` and fill in the values:

| Variable | Description |
|----------|-------------|
| `GROQ_API_KEY` | Groq API key (default LLM provider) |
| `OPENAI_API_KEY` | OpenAI API key (optional) |
| `ANTHROPIC_API_KEY` | Anthropic API key (optional) |
| `GEMINI_API_KEY` | Google Gemini API key (optional) |
| `LANGFUSE_PUBLIC_KEY` | Langfuse observability (optional) |
| `LANGFUSE_SECRET_KEY` | Langfuse observability (optional) |
| `OPA_URL` | OPA server URL (default: `http://localhost:8181`) |
| `PROMETHEUS_URL` | Prometheus endpoint |
| `LOKI_URL` | Loki endpoint |
| `KUBECONFIG` | Path to kubeconfig file |

---

## Project Structure

```
platformpilot-agentic-sre/
├── agent/
│   ├── graph.py        # LangGraph workflow definition
│   ├── tools.py        # kubectl, Prometheus, Loki tools
│   ├── prompts.py      # System prompts for Planner/Executor/Critic/Judge
│   └── opa.py          # OPA policy check integration
├── api/
│   └── main.py         # FastAPI app
├── ui/
│   └── app.py          # Streamlit frontend
├── policies/           # OPA Rego policies
├── k8s/                # Kubernetes manifests
├── helm/               # Helm chart for deployment
├── evals/              # LLM eval harness
├── Dockerfile
├── docker-compose.yml
├── setup.sh
└── requirements.txt
```

---

## Kubernetes Deployment

```bash
# Create a kind cluster (local)
kind create cluster --config k8s/kind-cluster.yaml

# Apply manifests
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/rbac.yaml

# Deploy via Helm
helm upgrade --install platformpilot helm/platformpilot \
  --namespace platformpilot \
  --set groqApiKey=$GROQ_API_KEY
```

---

## Evals

Run the evaluation harness to score agent response quality:

```bash
python -m evals.run
```

Each response is scored on correctness, safety, completeness, and clarity (0–10 per dimension) using an LLM judge.

---

## LLM Providers

Switch providers at runtime via the UI or by setting `LLM_PROVIDER` in `.env`:

| Provider | Model | Notes |
|----------|-------|-------|
| `groq` | llama-3.3-70b-versatile | Default, free tier available |
| `openai` | gpt-4o-mini | Requires OpenAI key |
| `anthropic` | claude-3-5-haiku-20241022 | Requires Anthropic key |
| `gemini` | gemini-1.5-flash | Requires Google key |

---

## License

MIT
