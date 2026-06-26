import os
import requests

OPA_URL = os.getenv("OPA_URL", "http://localhost:8181")

ALLOWED_ACTIONS = {"restart", "scale"}
ALLOWED_NAMESPACES = {"default", "staging", "dev", "platformpilot"}
BLOCKED_NAMESPACES = {"kube-system", "kube-public", "argocd", "monitoring"}


def check_opa_policy(input_data: dict) -> dict:
    """Send action to OPA for policy evaluation. Falls back to local rules if OPA unavailable."""
    try:
        resp = requests.post(
            f"{OPA_URL}/v1/data/platformpilot/ops/allow",
            json={"input": input_data},
            timeout=5
        )
        if resp.status_code == 200:
            result = resp.json()
            allowed = result.get("result", False)
            return {
                "allow": allowed,
                "reason": "OPA policy evaluated" if allowed else "OPA policy denied"
            }
    except Exception:
        pass

    return _local_policy_check(input_data)


def _local_policy_check(input_data: dict) -> dict:
    """Fallback local policy enforcement when OPA server is unavailable."""
    action = input_data.get("action", "")
    namespace = input_data.get("namespace", "default")
    risk_level = input_data.get("risk_level", "low")

    if action not in ALLOWED_ACTIONS:
        return {"allow": False, "reason": f"Action '{action}' is not in the allow-list"}

    if namespace in BLOCKED_NAMESPACES:
        return {"allow": False, "reason": f"Namespace '{namespace}' is protected — no writes allowed"}

    if namespace not in ALLOWED_NAMESPACES:
        return {"allow": False, "reason": f"Namespace '{namespace}' is not in the allow-list"}

    if risk_level == "high":
        return {"allow": False, "reason": "High-risk actions require manual escalation, not agent execution"}

    return {"allow": True, "reason": "Local policy check passed"}
