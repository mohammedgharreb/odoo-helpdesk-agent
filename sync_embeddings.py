"""Sync Odoo helpdesk tickets into a local Chroma vector DB.

Run this once, then again after tickets change:  python sync_embeddings.py
Everything runs locally (Hugging Face embeddings on CPU, Chroma on disk).
"""

import html
import re

from langchain_chroma import Chroma
from langchain_huggingface import HuggingFaceEmbeddings

from odoo_client import odoo

# --- Configuration ----------------------------------------------------------

CHROMA_DIR = "./chroma_db"
COLLECTION = "helpdesk_tickets"
# Multilingual (Arabic + English). Lighter English-only option:
# "sentence-transformers/all-MiniLM-L6-v2"
EMBED_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
FIELDS = ["name", "description", "stage_id", "priority", "team_id", "user_id"]
BATCH = 64


# --- Helpers ----------------------------------------------------------------

def clean(text):
    """Odoo descriptions are HTML: strip tags and collapse whitespace."""
    if not text:
        return ""
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def m2o(value):
    """Many2one fields come back as [id, name] or False."""
    return value[1] if value else ""


def main():
    tickets = odoo("helpdesk.ticket", "search_read", [], fields=FIELDS)
    print(f"Fetched {len(tickets)} tickets from Odoo")
    if not tickets:
        return

    print(f"Loading embedding model {EMBED_MODEL} (first run downloads it)...")
    embeddings = HuggingFaceEmbeddings(model_name=EMBED_MODEL)
    store = Chroma(collection_name=COLLECTION, embedding_function=embeddings,
                   persist_directory=CHROMA_DIR)

    for i in range(0, len(tickets), BATCH):
        chunk = tickets[i:i + BATCH]
        ids, texts, metas = [], [], []
        for t in chunk:
            name = t["name"] or ""
            desc = clean(t.get("description"))
            ids.append(str(t["id"]))  # ticket id is the Chroma id
            texts.append(f"{name}. {desc}" if desc else name)
            # Chroma metadata must be str/int/float/bool (no None).
            metas.append({
                "ticket_id": t["id"],
                "name": name,
                "stage": m2o(t.get("stage_id")),
                "priority": str(t.get("priority") or "0"),
                "team": m2o(t.get("team_id")),
                "assignee": m2o(t.get("user_id")),
            })
        # Same id overwrites the old vector, so re-running is an upsert.
        vectors = embeddings.embed_documents(texts)
        store._collection.upsert(ids=ids, embeddings=vectors,
                                 documents=texts, metadatas=metas)
        print(f"  upserted {min(i + BATCH, len(tickets))}/{len(tickets)}")

    print(f"Done. Vector DB saved in {CHROMA_DIR}")


if __name__ == "__main__":
    main()
