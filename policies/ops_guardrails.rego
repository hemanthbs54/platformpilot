package platformpilot.ops

import future.keywords.if
import future.keywords.in

default allow = false

allowed_actions := {"restart", "scale"}
allowed_namespaces := {"default", "staging", "dev", "platformpilot"}
blocked_namespaces := {"kube-system", "kube-public", "argocd", "monitoring", "cert-manager"}

allow if {
    input.action in allowed_actions
    input.namespace in allowed_namespaces
    not input.namespace in blocked_namespaces
    not is_high_risk
}

is_high_risk if {
    input.risk_level == "high"
}

deny_reason := reason if {
    not input.action in allowed_actions
    reason := sprintf("Action '%v' is not in the allow-list: %v", [input.action, allowed_actions])
}

deny_reason := reason if {
    input.namespace in blocked_namespaces
    reason := sprintf("Namespace '%v' is protected", [input.namespace])
}

deny_reason := reason if {
    not input.namespace in allowed_namespaces
    reason := sprintf("Namespace '%v' is not in the allow-list", [input.namespace])
}

deny_reason := reason if {
    is_high_risk
    reason := "High-risk actions require manual escalation"
}
