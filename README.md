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
| `start_mcp_server.sh` | Starts the local Odoo MCP server (reads `.env`) |

## Setup
1. `pip install python-dotenv langchain langchain-ollama langchain-mcp-adapters flask faster-whisper edge-tts`
2. `ollama pull qwen2.5:7b`
3. Copy `.env.example` to `.env` and fill in your Odoo details.
4. `python app.py` and open http://127.0.0.1:5000

To use MCP instead, start your MCP server on port 8000 and change `from agent import agent` in `app.py` to `from mcp_agent import agent`.

The agent can change ticket stage or assignee only when you clearly ask it to (custom-tools version). The MCP version is read-only.

