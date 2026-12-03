# Odoo Helpdesk Voice AI Agent

A local AI agent that answers questions about Odoo helpdesk tickets by text or voice.

- LLM: Ollama `qwen2.5:7b` through LangChain
- Tools: custom Odoo XML-RPC tools (`tools.py`) or a generic MCP server (`mcp_agent.py`)
- Voice: faster-whisper (speech to text) and edge-tts (text to speech)
- GUI: Flask single-page chat with a mic button

## Files
| File | Purpose |
|---|---|
| `odoo_client.py` | XML-RPC client, reads settings from `.env` |
| `tools.py` | Helpdesk tools for the agent |
| `agent.py` | Agent with custom tools (also a CLI chat) |
| `mcp_agent.py` | Same agent with tools loaded from an MCP server |
| `app.py` | Flask voice GUI |
| `voice.py` | Command-line voice chat (needs ffplay) |
| `sync_embeddings.py` | Copies tickets into the local Chroma vector DB |
| `start_mcp_server.sh` | Starts the local Odoo MCP server (reads `.env`) |

## Setup
1. `pip install -r requirements.txt`
2. `ollama pull qwen2.5:7b`
3. Copy `.env.example` to `.env` and fill in your Odoo details.
4. `python app.py` and open http://127.0.0.1:5000

To use MCP instead, start your MCP server on port 8000 and change `from agent import agent` in `app.py` to `from mcp_agent import agent`.

The agent can change ticket stage or assignee only when you clearly ask it to (custom-tools version). The MCP version is read-only.

## Semantic search
The agent can find tickets by meaning, not just exact filters, in Arabic and English. Tickets are embedded locally with Hugging Face (`paraphrase-multilingual-MiniLM-L12-v2`) and stored in a local Chroma DB (`./chroma_db`). Nothing leaves your machine.

Setup:
1. `pip install -r requirements.txt` (the first run downloads the model, about 500MB)
2. `python sync_embeddings.py` (run it again after tickets change)

Example question: "Find tickets similar to a customer who can't log in."

For a lighter English-only model, change `EMBED_MODEL` to `sentence-transformers/all-MiniLM-L6-v2` in both `sync_embeddings.py` and `tools.py`, then re-run the sync.