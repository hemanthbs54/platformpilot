import streamlit as st
import httpx
import time

API_URL = "http://localhost:8000"

PROVIDERS = {
    "Groq (Llama 3.3 70B)": {
        "id": "groq",
        "placeholder": "gsk_...",
        "model": "llama-3.3-70b-versatile",
        "free": True,
        "link": "https://console.groq.com/keys",
    },
    "OpenAI (GPT-4o Mini)": {
        "id": "openai",
        "placeholder": "sk-...",
        "model": "gpt-4o-mini",
        "free": False,
        "link": "https://platform.openai.com/api-keys",
    },
    "Anthropic / Claude (Haiku 3.5)": {
        "id": "anthropic",
        "placeholder": "sk-ant-...",
        "model": "claude-3-5-haiku-20241022",
        "free": False,
        "link": "https://console.anthropic.com/settings/keys",
    },
    "Google Gemini (1.5 Flash)": {
        "id": "gemini",
        "placeholder": "AIza...",
        "model": "gemini-1.5-flash",
        "free": True,
        "link": "https://aistudio.google.com/app/apikey",
    },
}

st.set_page_config(
    page_title="PlatformPilot — Agentic SRE Copilot",
    page_icon="🤖",
    layout="wide"
)

st.title("PlatformPilot — Agentic SRE Copilot")
st.caption("Natural-language ops on Kubernetes · Guarded by OPA · Powered by your choice of LLM")

if "session_id" not in st.session_state:
    st.session_state.session_id = None
if "polling" not in st.session_state:
    st.session_state.polling = False
if "api_key_confirmed" not in st.session_state:
    st.session_state.api_key_confirmed = False
if "confirmed_api_key" not in st.session_state:
    st.session_state.confirmed_api_key = ""
if "confirmed_provider" not in st.session_state:
    st.session_state.confirmed_provider = ""
if "test_result" not in st.session_state:
    st.session_state.test_result = None

# ── Sidebar ──────────────────────────────────────────────
with st.sidebar:
    st.header("🔑 LLM Configuration")

    selected_provider_name = st.selectbox(
        "Choose your LLM provider",
        list(PROVIDERS.keys()),
        index=0
    )
    provider = PROVIDERS[selected_provider_name]

    st.caption(f"Model: `{provider['model']}`")
    if provider["free"]:
        st.success("Free tier available")
    else:
        st.info("Paid API required")

    api_key = st.text_input(
        "API Key",
        type="password",
        placeholder=provider["placeholder"],
        help=f"Get your key at: {provider['link']}"
    )

    col_set, col_test = st.columns(2)

    with col_set:
        if st.button("✅ Set API Key", type="primary", use_container_width=True, disabled=not api_key.strip()):
            st.session_state.confirmed_api_key = api_key.strip()
            st.session_state.confirmed_provider = provider["id"]
            st.session_state.api_key_confirmed = True
            st.session_state.session_id = None
            st.session_state.polling = False
            st.session_state.test_result = None

    with col_test:
        if st.button("🔌 Test Connection", use_container_width=True,
                     disabled=not (st.session_state.api_key_confirmed and
                                   st.session_state.confirmed_provider == provider["id"])):
            try:
                r = httpx.post(
                    f"{API_URL}/api/test-key",
                    json={
                        "request": "test",
                        "llm_provider": st.session_state.confirmed_provider,
                        "llm_api_key": st.session_state.confirmed_api_key,
                    },
                    timeout=15
                )
                st.session_state.test_result = r.json()
            except Exception as e:
                st.session_state.test_result = {"success": False, "error": str(e)}

    if st.session_state.get("test_result"):
        res = st.session_state.test_result
        if res.get("success"):
            st.success(f"✅ Connection OK — LLM replied: *{res.get('response', '')}*")
        else:
            st.error(f"❌ {res.get('error', 'Unknown error')}")
            st.caption(f"Key preview: `{res.get('key_preview', 'N/A')}`")

    if st.session_state.api_key_confirmed and st.session_state.confirmed_provider == provider["id"]:
        st.success(f"✅ API key set for **{selected_provider_name}**")
    else:
        if st.session_state.api_key_confirmed:
            st.warning("Provider changed — please set the API key again.")
            st.session_state.api_key_confirmed = False
        else:
            st.info(f"Paste your key above and click **Set API Key**")
            st.markdown(f"[Get a free key →]({provider['link']})")

    st.divider()
    st.header("⚙️ Cluster Settings")
    namespace = st.selectbox("Target Namespace", ["default", "staging", "dev", "platformpilot"])

    st.divider()
    st.markdown("**Agent Pipeline**")
    st.markdown("1. 🧠 Planner — creates ops plan")
    st.markdown("2. 🔍 Executor — kubectl / metrics / logs")
    st.markdown("3. 🔎 Critic — reviews safety")
    st.markdown("4. 🛡️ OPA Gate — policy enforcement")
    st.markdown("5. ✋ Human Approval — you decide")
    st.markdown("6. ⚡ Apply — executes action")

    st.divider()
    st.markdown("**OPA Allow-list**")
    st.markdown("- Actions: `restart`, `scale`")
    st.markdown("- Safe namespaces: `default`, `staging`, `dev`")
    st.markdown("- Blocked: `kube-system`, `argocd`, `monitoring`")

# ── Main area ────────────────────────────────────────────
col1, col2 = st.columns([2, 1])

with col1:
    st.subheader("💬 Ops Request")

    example_requests = [
        "The payments service is degraded, investigate and fix it",
        "Check why pods in the default namespace are OOMKilled",
        "Scale the api-gateway deployment to 3 replicas for increased load",
        "Investigate high CPU usage in the worker deployment",
        "Try to restart a deployment in kube-system namespace",
        "Get the status of all nodes and pods",
    ]

    selected_example = st.selectbox("Example requests", ["Custom..."] + example_requests)
    user_request = st.text_area(
        "Enter your ops request",
        value="" if selected_example == "Custom..." else selected_example,
        height=100,
        placeholder="e.g., The payments service is crashing, investigate and fix it"
    )

    can_run = (
        st.session_state.api_key_confirmed
        and st.session_state.confirmed_provider == provider["id"]
        and bool(user_request.strip())
        and not st.session_state.polling
    )

    if st.button("🚀 Run Agent", type="primary", disabled=not can_run):
        try:
            resp = httpx.post(
                f"{API_URL}/api/ops",
                json={
                    "request": user_request,
                    "namespace": namespace,
                    "llm_provider": st.session_state.confirmed_provider,
                    "llm_api_key": st.session_state.confirmed_api_key,
                },
                timeout=10
            )
            data = resp.json()
            st.session_state.session_id = data["session_id"]
            st.session_state.polling = True
            st.rerun()
        except Exception as e:
            st.error(f"Failed to connect to API: {e}")

    if not st.session_state.api_key_confirmed:
        st.info("Set your API key in the sidebar to enable the agent.")

with col2:
    st.subheader("📊 Status")

    if st.session_state.session_id:
        try:
            resp = httpx.get(f"{API_URL}/api/ops/{st.session_state.session_id}", timeout=5)
            data = resp.json()
            status = data["status"]

            color_map = {
                "running": "🔵",
                "awaiting_approval": "🟠",
                "completed": "🟢",
                "error": "🔴",
                "rejected": "🔴",
            }
            st.markdown(f"**Status:** {color_map.get(status, '⚪')} `{status.upper()}`")
            st.caption(f"Provider: `{provider['id']}` · Model: `{provider['model']}`")

            if status == "running" and st.session_state.polling:
                with st.spinner("Agent working..."):
                    time.sleep(2)
                st.rerun()

            if data.get("plan"):
                with st.expander("🧠 Planner Output", expanded=True):
                    plan = data["plan"]
                    risk = plan.get("risk_level", "N/A")
                    risk_color = {"low": "🟢", "medium": "🟡", "high": "🔴"}.get(risk, "⚪")
                    st.markdown(f"**Risk Level:** {risk_color} `{risk}`")
                    st.markdown(f"**Requires Write:** `{plan.get('requires_write', False)}`")
                    for i, step in enumerate(plan.get("plan", []), 1):
                        st.markdown(f"{i}. {step}")

            if data.get("findings"):
                with st.expander("🔍 Executor Findings", expanded=True):
                    findings = data["findings"]
                    st.markdown(f"**Root Cause:** {findings.get('root_cause', 'N/A')}")
                    conf = findings.get("confidence", "N/A")
                    conf_color = {"high": "🟢", "medium": "🟡", "low": "🔴"}.get(conf, "⚪")
                    st.markdown(f"**Confidence:** {conf_color} `{conf}`")
                    st.markdown(f"**Findings:** {findings.get('findings', 'N/A')}")
                    if findings.get("proposed_action"):
                        st.markdown("**Proposed Action:**")
                        st.json(findings["proposed_action"])

            if data.get("critic_verdict"):
                with st.expander("🔎 Critic Review", expanded=True):
                    verdict = data["critic_verdict"]
                    approved_icon = "✅" if verdict.get("approved") else "❌"
                    st.markdown(f"**Approved:** {approved_icon} `{verdict.get('approved')}`")
                    st.markdown(f"**Reasoning:** {verdict.get('reasoning', 'N/A')}")
                    st.markdown(f"**Blast Radius:** {verdict.get('blast_radius', 'N/A')}")
                    st.markdown(f"**Recommendation:** `{verdict.get('final_recommendation', 'N/A')}`")

            if status == "awaiting_approval":
                st.divider()
                st.warning("⚠️ OPA approved this action. Your approval required.")
                proposed = data.get("proposed_action", {})
                if proposed:
                    st.markdown(
                        f"**Action:** `{proposed.get('type')}` · "
                        f"**Resource:** `{proposed.get('resource')}` · "
                        f"**Namespace:** `{proposed.get('namespace')}`"
                    )
                col_a, col_b = st.columns(2)
                with col_a:
                    if st.button("✅ APPROVE", type="primary"):
                        httpx.post(f"{API_URL}/api/ops/approve",
                                   json={"session_id": st.session_state.session_id, "approved": True},
                                   timeout=10)
                        st.session_state.polling = False
                        st.rerun()
                with col_b:
                    if st.button("❌ REJECT"):
                        httpx.post(f"{API_URL}/api/ops/approve",
                                   json={"session_id": st.session_state.session_id, "approved": False},
                                   timeout=10)
                        st.session_state.polling = False
                        st.rerun()

            if data.get("final_response"):
                st.divider()
                st.subheader("✅ Final Result")
                st.code(data["final_response"], language="text")
                st.session_state.polling = False

            if data.get("error"):
                st.error(f"❌ Error: {data['error']}")
                st.session_state.polling = False

        except Exception as e:
            st.error(f"Could not fetch session: {e}")
    else:
        st.info("Submit an ops request to start the agent.")
        st.markdown("**Supported providers:**")
        for name, p in PROVIDERS.items():
            free_tag = " (Free)" if p["free"] else ""
            st.markdown(f"- {name}{free_tag}")
