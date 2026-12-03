"""Helpdesk agent: a LangChain agent backed by a local Ollama model and the
custom Odoo tools in tools.py.

Import `agent` from other modules (app.py, voice.py), or run this file for a
simple command-line chat.
"""

from langchain.agents import create_agent
from langchain_ollama import ChatOllama

from tools import (count_tickets, search_tickets, ticket_stats_by,
                   get_ticket, list_stages, get_overdue_tickets,
                   list_teams, list_agents, update_ticket,
                   semantic_search_tickets)

# --- System prompt ----------------------------------------------------------

SYSTEM_PROMPT = """You are a helpdesk assistant connected to a live Odoo database.
You answer questions about support tickets using your tools.

Model notes: helpdesk.ticket has priority '0' lowest to '3' urgent; a folded
stage means the ticket is closed; sla_deadline is the SLA deadline.

Rules:
- Always use the tools for numbers, never guess. Quote ticket ids in answers.
- NEVER ask the user a clarifying question before trying at least one tool.
  The filters match substrings (ilike), so when the user gives a full name,
  search with the single most distinctive word (e.g. 'Marc', not 'Mark Demo').
- If a search by name or team returns nothing, call list_agents or list_teams,
  then retry with the closest real name. Only ask the user after tools have
  failed twice, and ask one short specific question.
- Use semantic_search_tickets when the user asks by meaning or similarity
  ("tickets about login problems", "similar to ticket 12") rather than exact
  filters, then quote the real ticket ids it returns.
- update_ticket changes real data in Odoo - only call it when the user clearly
  asked to change a ticket's stage or assignee, and confirm exactly what you
  changed in your answer."""

# --- Agent ------------------------------------------------------------------

# Local model, temperature 0 for deterministic, factual answers.
agent = create_agent(
    model=ChatOllama(model="qwen2.5:7b", temperature=0),
    tools=[count_tickets, search_tickets, ticket_stats_by,
           get_ticket, list_stages, get_overdue_tickets,
           list_teams, list_agents, update_ticket,
           semantic_search_tickets],
    system_prompt=SYSTEM_PROMPT,
)

# --- CLI --------------------------------------------------------------------

if __name__ == "__main__":
    print("Ask about your helpdesk. Empty line to quit.")
    while True:  # simple REPL; an empty line exits
        question = input("you> ").strip()
        if not question:
            break
        result = agent.invoke(
            {"messages": [{"role": "user", "content": question}]})
        print("bot>", result["messages"][-1].content, "\n")