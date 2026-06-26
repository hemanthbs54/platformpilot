import os
import uuid
from typing import Optional
from fastapi import FastAPI, HTTPException, BackgroundTasks
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(
    title="PlatformPilot API",
    description="Agentic SRE Copilot — natural language ops on Kubernetes",
    version="1.0.0"
)

sessions: dict = {}


class OpsRequest(BaseModel):
    request: str
    namespace: Optional[str] = "default"
    llm_provider: Optional[str] = "groq"
    llm_api_key: Optional[str] = None

    def clean_key(self) -> str | None:
        return self.llm_api_key.strip() if self.llm_api_key else None


class ApprovalRequest(BaseModel):
    session_id: str
    approved: bool


@app.get("/health")
def health():
    return {"status": "ok", "service": "platformpilot"}


@app.post("/api/test-key")
def test_key(req: OpsRequest):
    """Test an API key directly without running the full agent."""
    import traceback
    key = req.clean_key()
    provider = (req.llm_provider or "groq").strip().lower()
    try:
        from langchain_core.messages import HumanMessage
        from agent.graph import get_llm
        llm = get_llm(provider=provider, api_key=key)
        resp = llm.invoke([HumanMessage(content="say hi in one word")])
        return {
            "success": True,
            "provider": provider,
            "key_preview": f"{key[:8]}...{key[-4:]}" if key else "None",
            "response": resp.content
        }
    except Exception as e:
        return {
            "success": False,
            "provider": provider,
            "key_preview": f"{key[:8]}...{key[-4:]}" if key else "None",
            "error": str(e)
        }


@app.post("/api/ops")
async def handle_ops_request(req: OpsRequest, background_tasks: BackgroundTasks):
    from agent.graph import graph, AgentState

    session_id = str(uuid.uuid4())
    clean = req.clean_key()
    print(f"[DEBUG] provider={req.llm_provider} key_preview={clean[:8] + '...' + clean[-4:] if clean else 'None'}")
    initial_state: AgentState = {
        "messages": [],
        "user_request": req.request,
        "plan": None,
        "findings": None,
        "critic_verdict": None,
        "human_approved": None,
        "final_response": None,
        "current_node": "planner",
        "llm_provider": (req.llm_provider or "groq").strip().lower(),
        "llm_api_key": req.clean_key(),
    }

    sessions[session_id] = {"status": "running", "state": initial_state}

    def run_agent():
        try:
            result = graph.invoke(initial_state)
            sessions[session_id]["state"] = result
            if result.get("current_node") == "awaiting_approval":
                sessions[session_id]["status"] = "awaiting_approval"
            else:
                sessions[session_id]["status"] = "completed"
        except Exception as e:
            sessions[session_id]["status"] = "error"
            sessions[session_id]["error"] = str(e)

    background_tasks.add_task(run_agent)

    return {"session_id": session_id, "status": "running"}


@app.get("/api/ops/{session_id}")
def get_session(session_id: str):
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    session = sessions[session_id]
    state = session.get("state", {})

    return {
        "session_id": session_id,
        "status": session["status"],
        "plan": state.get("plan"),
        "findings": state.get("findings"),
        "critic_verdict": state.get("critic_verdict"),
        "awaiting_approval": session["status"] == "awaiting_approval",
        "proposed_action": state.get("findings", {}).get("proposed_action") if state.get("findings") else None,
        "final_response": state.get("final_response"),
        "error": session.get("error")
    }


@app.post("/api/ops/approve")
def approve_action(req: ApprovalRequest):
    if req.session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    session = sessions[req.session_id]
    if session["status"] != "awaiting_approval":
        raise HTTPException(status_code=400, detail="Session is not awaiting approval")

    state = session["state"]
    state["human_approved"] = req.approved

    from agent.graph import apply_node
    if req.approved:
        updated = apply_node(state)
        sessions[req.session_id]["state"] = updated
        sessions[req.session_id]["status"] = "completed"
        return {"approved": True, "result": updated.get("final_response")}
    else:
        sessions[req.session_id]["status"] = "rejected"
        return {"approved": False, "result": "Action rejected by user"}


@app.get("/api/sessions")
def list_sessions():
    return {
        sid: {"status": s["status"]}
        for sid, s in sessions.items()
    }
