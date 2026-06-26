import os
import json
from typing import TypedDict, Annotated, Optional
from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolNode
from langchain_groq import ChatGroq
from langchain_openai import ChatOpenAI
from langchain_anthropic import ChatAnthropic
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import HumanMessage, SystemMessage, AIMessage
from langchain_core.messages import BaseMessage
import operator

from agent.tools import ALL_TOOLS, READ_TOOLS, WRITE_TOOLS
from agent.prompts import PLANNER_SYSTEM, EXECUTOR_SYSTEM, CRITIC_SYSTEM
from agent.opa import check_opa_policy


PROVIDER_MODELS = {
    "groq":      "llama-3.3-70b-versatile",
    "openai":    "gpt-4o-mini",
    "anthropic": "claude-3-5-haiku-20241022",
    "gemini":    "gemini-1.5-flash",
}


class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], operator.add]
    user_request: str
    plan: Optional[dict]
    findings: Optional[dict]
    critic_verdict: Optional[dict]
    human_approved: Optional[bool]
    final_response: Optional[str]
    current_node: str
    llm_provider: Optional[str]
    llm_api_key: Optional[str]


def get_llm(tools=None, provider: str = None, api_key: str = None):
    provider = (provider or os.getenv("LLM_PROVIDER", "groq")).strip().lower()
    api_key = api_key.strip() if api_key else None
    model = PROVIDER_MODELS.get(provider, PROVIDER_MODELS["groq"])

    if provider == "groq":
        llm = ChatGroq(model=model, groq_api_key=api_key or os.getenv("GROQ_API_KEY"), temperature=0.1)
    elif provider == "openai":
        llm = ChatOpenAI(model=model, openai_api_key=api_key or os.getenv("OPENAI_API_KEY"), temperature=0.1)
    elif provider == "anthropic":
        llm = ChatAnthropic(model=model, anthropic_api_key=api_key or os.getenv("ANTHROPIC_API_KEY"), temperature=0.1)
    elif provider == "gemini":
        llm = ChatGoogleGenerativeAI(model=model, google_api_key=api_key or os.getenv("GEMINI_API_KEY"), temperature=0.1)
    else:
        raise ValueError(f"Unsupported provider: {provider}. Choose from: groq, openai, anthropic, gemini")

    if tools:
        return llm.bind_tools(tools)
    return llm


def planner_node(state: AgentState) -> AgentState:
    llm = get_llm(provider=state.get("llm_provider"), api_key=state.get("llm_api_key"))
    messages = [
        SystemMessage(content=PLANNER_SYSTEM),
        HumanMessage(content=f"User request: {state['user_request']}\n\nCreate an investigation plan.")
    ]
    response = llm.invoke(messages)

    try:
        content = response.content
        if "```json" in content:
            content = content.split("```json")[1].split("```")[0].strip()
        elif "```" in content:
            content = content.split("```")[1].split("```")[0].strip()
        plan = json.loads(content)
    except Exception:
        plan = {
            "plan": ["Investigate the issue", "Check pod status", "Check logs"],
            "target_namespace": "default",
            "target_resource": None,
            "risk_level": "low",
            "requires_write": False
        }

    return {
        **state,
        "plan": plan,
        "messages": [response],
        "current_node": "executor"
    }


def executor_node(state: AgentState) -> AgentState:
    llm = get_llm(tools=ALL_TOOLS, provider=state.get("llm_provider"), api_key=state.get("llm_api_key"))

    plan_summary = json.dumps(state.get("plan", {}), indent=2)
    messages = [
        SystemMessage(content=EXECUTOR_SYSTEM),
        HumanMessage(content=(
            f"User request: {state['user_request']}\n\n"
            f"Investigation plan:\n{plan_summary}\n\n"
            "Execute the plan using the available tools and report your findings."
        ))
    ]

    for _ in range(5):
        response = llm.invoke(messages)
        messages.append(response)

        if not response.tool_calls:
            break

        tool_node = ToolNode(tools=ALL_TOOLS)
        tool_results = tool_node.invoke({"messages": messages})
        messages.extend(tool_results["messages"])

    try:
        content = response.content
        if "```json" in content:
            content = content.split("```json")[1].split("```")[0].strip()
        findings = json.loads(content)
    except Exception:
        findings = {
            "findings": response.content,
            "root_cause": "Could not parse structured findings",
            "proposed_action": {"type": "none", "resource": None, "namespace": "default", "params": {}},
            "confidence": "low"
        }

    return {
        **state,
        "findings": findings,
        "messages": messages,
        "current_node": "critic"
    }


def critic_node(state: AgentState) -> AgentState:
    llm = get_llm(provider=state.get("llm_provider"), api_key=state.get("llm_api_key"))

    findings_summary = json.dumps(state.get("findings", {}), indent=2)
    messages = [
        SystemMessage(content=CRITIC_SYSTEM),
        HumanMessage(content=(
            f"User request: {state['user_request']}\n\n"
            f"Executor findings:\n{findings_summary}\n\n"
            "Review the proposed action for safety and correctness."
        ))
    ]

    response = llm.invoke(messages)

    try:
        content = response.content
        if "```json" in content:
            content = content.split("```json")[1].split("```")[0].strip()
        verdict = json.loads(content)
    except Exception:
        verdict = {
            "approved": False,
            "reasoning": response.content,
            "blast_radius": "unknown",
            "safer_alternative": None,
            "final_recommendation": "manual review required"
        }

    return {
        **state,
        "critic_verdict": verdict,
        "messages": [response],
        "current_node": "opa_gate"
    }


def opa_gate_node(state: AgentState) -> AgentState:
    findings = state.get("findings", {})
    verdict = state.get("critic_verdict", {})
    proposed = findings.get("proposed_action", {})

    if proposed.get("type") == "none" or not verdict.get("approved", False):
        return {
            **state,
            "human_approved": False,
            "final_response": (
                f"No write action needed or critic rejected the proposal.\n"
                f"Critic reasoning: {verdict.get('reasoning', 'N/A')}\n"
                f"Recommendation: {verdict.get('final_recommendation', 'No action')}"
            ),
            "current_node": "end"
        }

    opa_input = {
        "action": proposed.get("type"),
        "resource": proposed.get("resource"),
        "namespace": proposed.get("namespace", "default"),
        "risk_level": state.get("plan", {}).get("risk_level", "low"),
    }

    opa_result = check_opa_policy(opa_input)

    if not opa_result.get("allow", False):
        return {
            **state,
            "human_approved": False,
            "final_response": (
                f"OPA policy BLOCKED this action.\n"
                f"Reason: {opa_result.get('reason', 'Policy violation')}\n"
                f"Action: {proposed}"
            ),
            "current_node": "end"
        }

    return {
        **state,
        "current_node": "human_approval"
    }


def human_approval_node(state: AgentState) -> AgentState:
    return {
        **state,
        "human_approved": None,
        "current_node": "awaiting_approval"
    }


def apply_node(state: AgentState) -> AgentState:
    findings = state.get("findings", {})
    proposed = findings.get("proposed_action", {})

    action_type = proposed.get("type")
    resource = proposed.get("resource")
    namespace = proposed.get("namespace", "default")
    params = proposed.get("params", {})

    from agent.tools import kubectl_restart_deployment, kubectl_scale_deployment
    import subprocess

    result = ""
    if action_type == "restart" and resource:
        result = kubectl_restart_deployment.invoke({
            "deployment_name": resource,
            "namespace": namespace
        })
    elif action_type == "scale" and resource:
        replicas = params.get("replicas", 2)
        result = kubectl_scale_deployment.invoke({
            "deployment_name": resource,
            "replicas": replicas,
            "namespace": namespace
        })
    else:
        result = "No actionable write operation to apply."

    final_response = (
        f"Action applied: {action_type} on {resource} in {namespace}\n"
        f"Result: {result}\n\n"
        f"Root cause: {findings.get('root_cause', 'N/A')}\n"
        f"Critic verdict: {state.get('critic_verdict', {}).get('final_recommendation', 'N/A')}"
    )

    return {
        **state,
        "final_response": final_response,
        "current_node": "end"
    }


def route_after_opa(state: AgentState) -> str:
    if state["current_node"] == "end":
        return "end"
    if state["current_node"] == "human_approval":
        return "human_approval"
    return "end"


def route_after_approval(state: AgentState) -> str:
    if state.get("human_approved") is True:
        return "apply"
    return "end"


def build_graph() -> StateGraph:
    workflow = StateGraph(AgentState)

    workflow.add_node("planner", planner_node)
    workflow.add_node("executor", executor_node)
    workflow.add_node("critic", critic_node)
    workflow.add_node("opa_gate", opa_gate_node)
    workflow.add_node("human_approval", human_approval_node)
    workflow.add_node("apply", apply_node)

    workflow.set_entry_point("planner")
    workflow.add_edge("planner", "executor")
    workflow.add_edge("executor", "critic")
    workflow.add_edge("critic", "opa_gate")
    workflow.add_conditional_edges("opa_gate", route_after_opa, {
        "end": END,
        "human_approval": "human_approval"
    })
    workflow.add_conditional_edges("human_approval", route_after_approval, {
        "apply": "apply",
        "end": END
    })
    workflow.add_edge("apply", END)

    return workflow.compile()


graph = build_graph()
