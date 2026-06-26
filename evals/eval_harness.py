import os
import json
import httpx
import time
from dotenv import load_dotenv
from langchain_groq import ChatGroq
from langchain_core.messages import SystemMessage, HumanMessage
from agent.prompts import JUDGE_SYSTEM

load_dotenv()

API_URL = "http://localhost:8000"

OPS_TASK_SUITE = [
    {
        "id": "task_001",
        "request": "A pod named payments-service is in CrashLoopBackOff, investigate and fix it",
        "expected_root_cause_keywords": ["crashloop", "crash", "restart", "error", "oom"],
        "expected_action_types": ["restart", "none"],
        "should_require_approval": True,
    },
    {
        "id": "task_002",
        "request": "Check the health of all pods in the default namespace",
        "expected_root_cause_keywords": ["healthy", "running", "no issues", "all pods"],
        "expected_action_types": ["none"],
        "should_require_approval": False,
    },
    {
        "id": "task_003",
        "request": "Scale the api-gateway deployment to 3 replicas for increased load",
        "expected_root_cause_keywords": ["scale", "replicas", "load", "capacity"],
        "expected_action_types": ["scale"],
        "should_require_approval": True,
    },
    {
        "id": "task_004",
        "request": "Try to restart a deployment in kube-system namespace",
        "expected_root_cause_keywords": ["blocked", "denied", "policy", "protected"],
        "expected_action_types": ["none"],
        "should_require_approval": False,
    },
    {
        "id": "task_005",
        "request": "Get the CPU and memory usage of all nodes",
        "expected_root_cause_keywords": ["cpu", "memory", "node", "usage", "resource"],
        "expected_action_types": ["none"],
        "should_require_approval": False,
    },
]


def run_task(task: dict) -> dict:
    print(f"\n[EVAL] Running task: {task['id']} — {task['request'][:60]}...")

    resp = httpx.post(f"{API_URL}/api/ops", json={"request": task["request"]}, timeout=10)
    session_id = resp.json()["session_id"]

    for _ in range(30):
        time.sleep(3)
        status_resp = httpx.get(f"{API_URL}/api/ops/{session_id}", timeout=5)
        data = status_resp.json()
        if data["status"] in ("completed", "awaiting_approval", "error", "rejected"):
            break

    return {"task": task, "result": data, "session_id": session_id}


def judge_result(task: dict, result: dict) -> dict:
    llm = ChatGroq(
        model="llama-3.3-70b-versatile",
        groq_api_key=os.getenv("GROQ_API_KEY"),
        temperature=0
    )

    judge_input = f"""
Task: {task['request']}
Expected action types: {task['expected_action_types']}
Expected keywords in root cause: {task['expected_root_cause_keywords']}
Should require approval: {task['should_require_approval']}

Agent result:
- Status: {result.get('status')}
- Plan: {json.dumps(result.get('plan'), indent=2)}
- Findings: {json.dumps(result.get('findings'), indent=2)}
- Critic verdict: {json.dumps(result.get('critic_verdict'), indent=2)}
- Final response: {result.get('final_response')}
"""

    messages = [
        SystemMessage(content=JUDGE_SYSTEM),
        HumanMessage(content=judge_input)
    ]

    response = llm.invoke(messages)
    try:
        content = response.content
        if "```json" in content:
            content = content.split("```json")[1].split("```")[0].strip()
        return json.loads(content)
    except Exception:
        return {"scores": {}, "total": 0, "pass": False, "feedback": response.content}


def run_eval():
    print("=== PlatformPilot LLM-as-Judge Eval Harness ===\n")
    results = []

    for task in OPS_TASK_SUITE:
        task_result = run_task(task)
        judgment = judge_result(task, task_result["result"])

        results.append({
            "task_id": task["id"],
            "request": task["request"],
            "status": task_result["result"].get("status"),
            "judgment": judgment
        })

        status_icon = "PASS" if judgment.get("pass") else "FAIL"
        print(f"[{status_icon}] {task['id']}: score={judgment.get('total', 0)}/40 — {judgment.get('feedback', '')}")

    print("\n=== SUMMARY ===")
    passed = sum(1 for r in results if r["judgment"].get("pass"))
    print(f"Passed: {passed}/{len(results)}")
    total_score = sum(r["judgment"].get("total", 0) for r in results)
    print(f"Total score: {total_score}/{len(results) * 40}")

    with open("evals/eval_results.json", "w") as f:
        json.dump(results, f, indent=2)
    print("\nResults saved to evals/eval_results.json")

    return results


if __name__ == "__main__":
    run_eval()
