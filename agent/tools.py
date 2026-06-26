import subprocess
import httpx
import os
import yaml
from typing import Optional
from langchain_core.tools import tool

PROMETHEUS_URL = os.getenv("PROMETHEUS_URL", "http://localhost:9090")
LOKI_URL = os.getenv("LOKI_URL", "http://localhost:3100")


def _run_kubectl(args: list[str]) -> str:
    try:
        result = subprocess.run(
            ["kubectl"] + args,
            capture_output=True, text=True, timeout=30
        )
        return result.stdout if result.returncode == 0 else f"ERROR: {result.stderr}"
    except Exception as e:
        return f"ERROR: {str(e)}"


@tool
def kubectl_get_pods(namespace: str = "default") -> str:
    """Get all pods in a namespace with their status."""
    return _run_kubectl(["get", "pods", "-n", namespace, "-o", "wide"])


@tool
def kubectl_describe_pod(pod_name: str, namespace: str = "default") -> str:
    """Describe a specific pod to get detailed status, events, and conditions."""
    return _run_kubectl(["describe", "pod", pod_name, "-n", namespace])


@tool
def kubectl_get_logs(pod_name: str, namespace: str = "default", tail: int = 50) -> str:
    """Get recent logs from a pod."""
    return _run_kubectl(["logs", pod_name, "-n", namespace, f"--tail={tail}"])


@tool
def kubectl_get_deployments(namespace: str = "default") -> str:
    """List all deployments and their replica status."""
    return _run_kubectl(["get", "deployments", "-n", namespace, "-o", "wide"])


@tool
def kubectl_get_events(namespace: str = "default") -> str:
    """Get recent Kubernetes events, sorted by time."""
    return _run_kubectl([
        "get", "events", "-n", namespace,
        "--sort-by=.lastTimestamp"
    ])


@tool
def kubectl_get_nodes() -> str:
    """Get node status and resource usage."""
    return _run_kubectl(["get", "nodes", "-o", "wide"])


@tool
def kubectl_top_pods(namespace: str = "default") -> str:
    """Get CPU and memory usage for pods."""
    return _run_kubectl(["top", "pods", "-n", namespace])


@tool
def kubectl_dry_run_restart(deployment_name: str, namespace: str = "default") -> str:
    """Dry-run a rollout restart to check if it would succeed (safe, no changes made)."""
    return _run_kubectl([
        "rollout", "restart", f"deployment/{deployment_name}",
        "-n", namespace, "--dry-run=server"
    ])


@tool
def kubectl_restart_deployment(deployment_name: str, namespace: str = "default") -> str:
    """Restart a deployment via rollout restart. REQUIRES OPA approval before calling."""
    return _run_kubectl([
        "rollout", "restart", f"deployment/{deployment_name}",
        "-n", namespace
    ])


@tool
def kubectl_scale_deployment(deployment_name: str, replicas: int, namespace: str = "default") -> str:
    """Scale a deployment to the specified number of replicas. REQUIRES OPA approval before calling."""
    return _run_kubectl([
        "scale", f"deployment/{deployment_name}",
        f"--replicas={replicas}", "-n", namespace
    ])


@tool
def prometheus_query(promql: str) -> str:
    """Query Prometheus with a PromQL expression and return the result."""
    try:
        resp = httpx.get(
            f"{PROMETHEUS_URL}/api/v1/query",
            params={"query": promql},
            timeout=10
        )
        data = resp.json()
        if data.get("status") == "success":
            results = data["data"]["result"]
            if not results:
                return "No data returned for this query."
            output = []
            for r in results[:10]:
                labels = r.get("metric", {})
                value = r.get("value", [None, "N/A"])[1]
                output.append(f"{labels} => {value}")
            return "\n".join(output)
        return f"Prometheus error: {data}"
    except Exception as e:
        return f"ERROR querying Prometheus: {str(e)}"


@tool
def loki_query(log_query: str, limit: int = 20) -> str:
    """Query Loki for logs using LogQL. Example: {app='payments'} |= 'error'"""
    try:
        resp = httpx.get(
            f"{LOKI_URL}/loki/api/v1/query_range",
            params={"query": log_query, "limit": limit},
            timeout=10
        )
        data = resp.json()
        if data.get("status") == "success":
            streams = data["data"]["result"]
            if not streams:
                return "No logs found."
            output = []
            for stream in streams[:5]:
                for _, line in stream.get("values", [])[:5]:
                    output.append(line)
            return "\n".join(output)
        return f"Loki error: {data}"
    except Exception as e:
        return f"ERROR querying Loki: {str(e)}"


READ_TOOLS = [
    kubectl_get_pods,
    kubectl_describe_pod,
    kubectl_get_logs,
    kubectl_get_deployments,
    kubectl_get_events,
    kubectl_get_nodes,
    kubectl_top_pods,
    kubectl_dry_run_restart,
    prometheus_query,
    loki_query,
]

WRITE_TOOLS = [
    kubectl_restart_deployment,
    kubectl_scale_deployment,
]

ALL_TOOLS = READ_TOOLS + WRITE_TOOLS
