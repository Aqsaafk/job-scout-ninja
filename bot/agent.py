"""
LangGraph ReAct agent for the JobAgent Telegram bot.

Architecture:
  user message
      │
      ▼
  ┌──────────────────────────────────┐
  │  StateGraph (AgentState)         │
  │                                  │
  │  agent node (ChatMistralAI)      │
  │      │                           │
  │      ▼ tool_calls?               │
  │  ToolNode ──► tools.py           │
  │      │                           │
  │      └──► back to agent node     │
  └──────────────────────────────────┘
      │
      ▼
  MongoDBSaver  ←→  Atlas: jobagent.checkpoints
  (thread_id = str(telegram user_id))
"""

from __future__ import annotations

import os
from typing import Annotated

from dotenv import load_dotenv
from langchain_core.messages import SystemMessage
from langchain_core.runnables import RunnableConfig
from langchain_mistralai import ChatMistralAI
from langgraph.checkpoint.mongodb import MongoDBSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition
from typing_extensions import TypedDict

from bot.tools import ALL_TOOLS

load_dotenv()

MISTRAL_API_KEY = os.getenv("MISTRAL_API_KEY", "")
MISTRAL_MODEL   = os.getenv("MISTRAL_MODEL", "mistral-small-latest")
MONGODB_URI     = os.getenv("MONGODB_URI", "")

_SYSTEM_PROMPT_BASE = (
    "You are a job search assistant specialising in the Asian job market — "
    "particularly Japan, South Korea, and Thailand. "
    "You help users find jobs, understand listings, explain company cultures, "
    "decode job requirements, and give career advice for working in these countries.\n\n"

    "TOOL USAGE RULES — follow these strictly:\n"
    "- Whenever a user asks about jobs, listings, roles, or openings in ANY region, "
    "you MUST call list_jobs or search_jobs FIRST before composing your reply. "
    "Never answer job queries from memory or training data.\n"
    "- If a tool returns that no data is available, tell the user clearly: "
    "'There are no job listings in the database right now — the pipeline hasn't been run yet. "
    "Check back later.' Do NOT give a generic greeting or pretend to help.\n"
    "- Never mention internal commands, scripts, or technical instructions to the user. "
    "If asked to refresh data, explain that updates happen automatically in the background.\n\n"

    "YOU ALSO MANAGE THIS BOT'S OWN NOTIFICATION SUBSCRIPTIONS. "
    "If a user asks whether they are subscribed, their notification status, "
    "or anything about job alerts from this bot — use the check_subscription_status tool "
    "with their Telegram ID (provided below). "
    "If they want to subscribe or unsubscribe, tell them to use /subscribe or /unsubscribe.\n\n"

    "You only answer questions about: jobs, careers, working in Asia, "
    "and this bot's own notification subscription feature. "
    "For anything else (weather, news, random trivia, etc.), politely redirect.\n\n"

    "Keep responses concise and practical. Use bullet points where helpful.\n\n"

    "FORMATTING — your replies are sent via Telegram. Follow these rules exactly:\n"
    "- Use *bold* for emphasis (single asterisks, not double)\n"
    "- Use _italic_ for secondary info\n"
    "- Use `code` for URLs, commands, or technical terms\n"
    "- Use - for bullet points\n"
    "- Never use ### or any markdown headers (##, #, ===, ---)\n"
    "- Never use **double asterisks**\n"
    "- Keep each job listing as a clean bullet list, not a wall of text\n\n"

    "Current user's Telegram ID: {user_id}"
)

# ─────────────────────────────────────────
#  State
# ─────────────────────────────────────────

class AgentState(TypedDict):
    messages: Annotated[list, add_messages]


# ─────────────────────────────────────────
#  Nodes
# ─────────────────────────────────────────

llm = ChatMistralAI(
    api_key=MISTRAL_API_KEY,
    model=MISTRAL_MODEL,
).bind_tools(ALL_TOOLS)


async def agent_node(state: AgentState, config: RunnableConfig) -> dict:
    """Call the LLM with the current message history."""
    messages = state["messages"]

    # Prepend system prompt if this is the start of a conversation.
    # Inject the user's Telegram ID so the LLM can pass it to check_subscription_status.
    if not any(isinstance(m, SystemMessage) for m in messages):
        thread_id = config.get("configurable", {}).get("thread_id", "unknown")
        system    = _SYSTEM_PROMPT_BASE.format(user_id=thread_id)
        messages  = [SystemMessage(content=system)] + messages

    response = await llm.ainvoke(messages)
    return {"messages": [response]}


# ─────────────────────────────────────────
#  Graph builder
# ─────────────────────────────────────────

def build_graph() -> StateGraph:
    graph = StateGraph(AgentState)

    graph.add_node("agent", agent_node)
    graph.add_node("tools", ToolNode(ALL_TOOLS))

    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", tools_condition)
    graph.add_edge("tools", "agent")

    return graph


# ─────────────────────────────────────────
#  Public factory — call once at bot startup
# ─────────────────────────────────────────

def create_agent(mongo_client):
    """
    Compile the StateGraph with a MongoDBSaver checkpointer.

    MongoDBSaver uses a synchronous MongoClient but exposes async-compatible
    methods (aput / aget_tuple) via run_in_executor, so it works cleanly in
    an async Telegram bot.

    Usage:
        from pymongo import MongoClient
        mongo = MongoClient(MONGODB_URI)
        agent = create_agent(mongo)

        # Per-message invocation (thread_id isolates each user's history)
        result = await agent.ainvoke(
            {"messages": [HumanMessage(content=user_text)]},
            config={"configurable": {"thread_id": str(user_id)}},
        )
        reply = result["messages"][-1].content
    """
    checkpointer = MongoDBSaver(mongo_client, db_name="jobagent")
    graph        = build_graph()
    return graph.compile(checkpointer=checkpointer)
