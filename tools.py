"""Helpdesk tools exposed to the LLM agent.

Each @tool function wraps one Odoo query (via odoo_client.odoo). The
docstrings of @tool functions are sent to the model as tool descriptions,
so they are part of the agent's behavior and are intentionally left as is.
Explanatory notes live in comments instead.
"""

from datetime import date

from langchain.tools import tool
from odoo_client import odoo

# --- Configuration ----------------------------------------------------------

TICKET = "helpdesk.ticket"  # Odoo model name for tickets
FIELDS = ["name", "stage_id", "priority", "team_id", "user_id",
          "partner_id", "create_date", "sla_deadline"]
MAX_ROWS = 50  # hard cap on rows returned to the model

# Semantic search settings (must match sync_embeddings.py).
CHROMA_DIR = "./chroma_db"
CHROMA_COLLECTION = "helpdesk_tickets"
EMBED_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
_vector_store = None  # loaded on first use so the agent starts fast


# --- Helpers ----------------------------------------------------------------

def build_domain(state=None, priority=None, text=None, created_after=None,
                  created_before=None, assigned_to=None, team=None):
    """Translate optional filters into an Odoo search domain (list of tuples).

    Only filters that are provided are added; all conditions are AND-ed.
    """
    domain = []
    # A folded stage means the ticket is closed.
    if state == "open":
        domain.append(("stage_id.fold", "=", False))
    elif state == "closed":
        domain.append(("stage_id.fold", "=", True))
    if priority:
        domain.append(("priority", "=", str(priority)))
    if text:
        # "|" makes the next two conditions an OR (Odoo prefix notation).
        domain += ["|", ("name", "ilike", text), ("description", "ilike", text)]
    if created_after:
        domain.append(("create_date", ">=", created_after))
    if created_before:
        domain.append(("create_date", "<=", created_before))
    if assigned_to:
        domain.append(("user_id.name", "ilike", assigned_to))
    if team:
        domain.append(("team_id.name", "ilike", team))
    return domain


# --- Tools ------------------------------------------------------------------

# Count tickets matching the filters.
@tool
def count_tickets(state: str | None = None, priority: str | None = None,
                  text: str | None = None, created_after: str | None = None,
                  created_before: str | None = None, assigned_to: str | None = None,
                  team: str | None = None) -> int:
    """Count helpdesk tickets. state: 'open' or 'closed' (omit for all).
    priority: '0' lowest to '3' urgent. text: substring matched against the
    ticket name or description. created_after/created_before: ISO dates
    'YYYY-MM-DD' bounding the creation date range. assigned_to: substring of
    the assigned agent's name. team: substring of the helpdesk team's name."""
    return odoo(TICKET, "search_count",
                build_domain(state, priority, text, created_after,
                             created_before, assigned_to, team))

# Search tickets, newest first, capped at MAX_ROWS.
@tool
def search_tickets(state: str | None = None, priority: str | None = None,
                   text: str | None = None, created_after: str | None = None,
                   created_before: str | None = None, assigned_to: str | None = None,
                   team: str | None = None, limit: int = 10) -> list:
    """Return helpdesk tickets matching the filters, newest first.
    Same filters as count_tickets. limit is capped at 50."""
    return odoo(TICKET, "search_read",
                build_domain(state, priority, text, created_after,
                             created_before, assigned_to, team),
                fields=FIELDS, limit=min(limit, MAX_ROWS),
                order="create_date desc")

# Open tickets whose SLA deadline is already in the past.
@tool
def get_overdue_tickets(limit: int = 10) -> list:
    """Return open tickets whose SLA deadline (sla_deadline) has already
    passed, oldest deadline first. limit is capped at 50."""
    # Open (not folded) and deadline before today.
    domain = [("stage_id.fold", "=", False),
              ("sla_deadline", "<", date.today().isoformat())]
    return odoo(TICKET, "search_read", domain,
                fields=FIELDS, limit=min(limit, MAX_ROWS),
                order="sla_deadline asc")

# List all helpdesk teams.
@tool
def list_teams() -> list:
    """List helpdesk teams: id and name. Use to confirm a team name before
    filtering or to show the user their options."""
    return odoo("helpdesk.team", "search_read", [], fields=["name"])

# List support agents, optionally restricted to one team.
@tool
def list_agents(team: str | None = None) -> list:
    """List support agents (id, name). If team is given (substring match),
    only members of that helpdesk team are returned."""
    if team:
        # Resolve the team by name, then read its member users.
        teams = odoo("helpdesk.team", "search_read",
                     [("name", "ilike", team)], fields=["name", "member_ids"])
        if not teams:
            return {"error": f"no helpdesk team matching '{team}'"}
        user_ids = teams[0]["member_ids"]
        if not user_ids:
            return []
        return odoo("res.users", "read", user_ids, fields=["name"])
    # No team given: derive agents from tickets that have an assignee.
    groups = odoo(TICKET, "read_group", [("user_id", "!=", False)],
                  fields=["user_id"], groupby=["user_id"])
    return [{"id": g["user_id"][0], "name": g["user_id"][1]} for g in groups]

# Group-by counts over all tickets, limited to a whitelist of dimensions.
@tool
def ticket_stats_by(group_by: str = "stage_id") -> list:
    """Count tickets grouped by a dimension. group_by must be one of:
    'stage_id', 'priority', 'team_id', 'user_id',
    'create_date:week', 'create_date:month'."""
    # Whitelist prevents the model from grouping by arbitrary fields.
    allowed = {"stage_id", "priority", "team_id", "user_id",
               "create_date:week", "create_date:month"}
    if group_by not in allowed:
        return {"error": f"group_by must be one of {sorted(allowed)}"}
    return odoo(TICKET, "read_group", [], fields=["id"], groupby=[group_by])

# Fetch one ticket with its description.
@tool
def get_ticket(ticket_id: int) -> dict:
    """Full details of one helpdesk ticket by its numeric id."""
    rows = odoo(TICKET, "read", [ticket_id], fields=FIELDS + ["description"])
    return rows[0] if rows else {"error": f"ticket {ticket_id} not found"}

# List helpdesk stages in display order.
@tool
def list_stages() -> list:
    """List the helpdesk stages: id, name, and whether the stage is folded
    (a folded stage counts as closed)."""
    return odoo("helpdesk.stage", "search_read", [],
                fields=["name", "fold", "sequence"], order="sequence")

# Write operation: change a ticket's stage and/or assignee.
@tool
def update_ticket(ticket_id: int, stage: str | None = None,
                   assign_to: str | None = None) -> dict:
    """Change a real ticket. stage: substring of a stage name (see
    list_stages) to move the ticket to. assign_to: substring of an agent's
    name (see list_agents) to assign the ticket to. Only call this when the
    user has clearly asked to change or assign a ticket; report back exactly
    what was changed."""
    # Make sure the ticket exists before resolving names.
    if not odoo(TICKET, "search_count", [("id", "=", ticket_id)]):
        return {"error": f"ticket {ticket_id} not found"}
    values = {}  # fields to write, built from the resolved names
    # First name match wins for both stage and agent.
    if stage:
        stages = odoo("helpdesk.stage", "search_read",
                      [("name", "ilike", stage)], fields=["name"])
        if not stages:
            return {"error": f"no stage matching '{stage}'"}
        values["stage_id"] = stages[0]["id"]
    if assign_to:
        users = odoo("res.users", "search_read",
                     [("name", "ilike", assign_to)], fields=["name"])
        if not users:
            return {"error": f"no agent matching '{assign_to}'"}
        values["user_id"] = users[0]["id"]
    if not values:
        return {"error": "nothing to update: pass stage and/or assign_to"}
    # Apply the change, then return the fresh ticket so the answer can confirm it.
    odoo(TICKET, "write", [ticket_id], values)
    rows = odoo(TICKET, "read", [ticket_id], fields=FIELDS)
    return {"updated": values, "ticket": rows[0]}


# --- Semantic search --------------------------------------------------------

# Load embeddings + Chroma only when first needed.
def _get_store():
    global _vector_store
    if _vector_store is None:
        from langchain_chroma import Chroma
        from langchain_huggingface import HuggingFaceEmbeddings
        _vector_store = Chroma(
            collection_name=CHROMA_COLLECTION,
            embedding_function=HuggingFaceEmbeddings(model_name=EMBED_MODEL),
            persist_directory=CHROMA_DIR)
    return _vector_store

# Similarity search over locally embedded tickets.
@tool
def semantic_search_tickets(query: str, limit: int = 5) -> dict:
    """Find helpdesk tickets by meaning (semantic similarity), not exact
    filters. Use when the user describes a topic or asks for similar
    tickets, in Arabic or English. Returns ticket ids, names, similarity
    (0 to 1, higher is closer) and key metadata. limit is capped at 50."""
    import os
    if not os.path.isdir(CHROMA_DIR):
        return {"error": "No ticket index found. Run `python sync_embeddings.py` first."}
    store = _get_store()
    if store._collection.count() == 0:
        return {"error": "Ticket index is empty. Run `python sync_embeddings.py` first."}
    hits = store.similarity_search_with_relevance_scores(
        query, k=max(1, min(limit, MAX_ROWS)))
    results = [{"id": doc.metadata.get("ticket_id"),
                "name": doc.metadata.get("name"),
                "similarity": round(float(score), 3),
                "stage": doc.metadata.get("stage"),
                "priority": doc.metadata.get("priority"),
                "team": doc.metadata.get("team"),
                "assignee": doc.metadata.get("assignee")}
               for doc, score in hits]
    return {"note": "Results are ranked by meaning, not by exact filters.",
            "results": results}