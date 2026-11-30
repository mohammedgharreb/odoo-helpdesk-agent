"""Same agent as agent.py (qwen2.5:7b via Ollama) but the tools come from the
odoo-mcp server instead of tools.py.

Needs the MCP server running first (see GUIDE.md, terminal 1).
Run:  python mcp_agent.py
Or in app.py change `from agent import agent` to `from mcp_agent import agent`.
"""
import asyncio
import threading
from datetime import date

from langchain.agents import create_agent
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_ollama import ChatOllama

# --- Configuration ----------------------------------------------------------

MCP_URL = "http://127.0.0.1:8000/mcp"

# Same rules as your agent.py, but the tools are generic (search_records on any
# model), so the model must be told WHICH model and fields to use.
SYSTEM_PROMPT = f"""You are a helpdesk assistant connected to a live Odoo database.
Today's date is {date.today().isoformat()} - use it whenever the user says today, yesterday, this week.
You answer questions about support tickets using your tools.

Model notes: the ticket model is 'helpdesk.ticket'. Useful fields: name, stage_id,
priority ('0' lowest to '3' urgent), user_id (assigned agent), team_id,
partner_id (customer), sla_deadline, create_date, close_date. A folded stage
means the ticket is closed.

How to use the tools:
- To list or filter tickets: search_records with model='helpdesk.ticket', a domain
  like [["user_id.name","ilike","Marc"]] and a small limit.
- To count or group (per stage, per agent, per team): aggregate_records.
- If you are unsure about a field name, call get_model_fields for 'helpdesk.ticket'.
- Domain examples: tickets created today -> [["create_date",">=","2026-11-29"]] (use today's
  date from above). Tickets per team -> aggregate_records with groupby 'team_id'. Tickets
  assigned to Marc -> [["user_id.name","ilike","Marc"]].
- NEVER invent a number. If a tool returns 0 rows or an empty aggregate, say zero.

Rules:
- Always use the tools for numbers, never guess. Quote ticket ids in answers.
- NEVER ask the user a clarifying question before trying at least one tool.
  Filters match substrings (ilike), so when the user gives a full name, search
  with the single most distinctive word (e.g. 'Marc', not 'Mark Demo').
- If a search returns nothing, look at the real names (search_records on
  'res.users' or 'helpdesk.team') and retry with the closest one. Only ask the
  user after tools have failed twice, and ask one short specific question.
- You are read-only. Do not try to change data."""

# --- Background event loop --------------------------------------------------
# MCP tools are async; this keeps one background event loop so the
# sync `agent.invoke(...)` used by app.py keeps working.
_loop = asyncio.new_event_loop()
threading.Thread(target=_loop.run_forever, daemon=True).start()


def _run(coro):
    """Run a coroutine on the background loop and block until it finishes."""
    return asyncio.run_coroutine_threadsafe(coro, _loop).result()


# --- MCP tools and agent ----------------------------------------------------


async def _build():
    """Connect to the MCP server, load its tools and build the agent."""
    client = MultiServerMCPClient(
        {"odoo": {"transport": "streamable_http", "url": MCP_URL}}
    )
    tools = await client.get_tools()
    print(f"[mcp] loaded {len(tools)} tools: {[t.name for t in tools]}")
    return create_agent(
        model=ChatOllama(model="qwen2.5:7b", temperature=0),
        tools=tools,
        system_prompt=SYSTEM_PROMPT,
    )


_inner = _run(_build())


class _SyncAgent:
    """Sync facade over the async MCP agent, so callers can use invoke()."""

    def invoke(self, payload):
        """Run the agent on the background loop and return its final state."""
        return _run(_inner.ainvoke(payload))


# Same public name as agent.py, so app.py can import either one.
agent = _SyncAgent()

if __name__ == "__main__":
    print("Ask about your helpdesk (MCP version). Empty line to quit.")
    while True:  # simple REPL; an empty line exits
        question = input("you> ").strip()
        if not question:
            break
        result = agent.invoke(
            {"messages": [{"role": "user", "content": question}]})
        print("bot>", result["messages"][-1].content, "\n")
