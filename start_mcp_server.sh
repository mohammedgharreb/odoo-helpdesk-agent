#!/usr/bin/env bash
# Terminal 1: local odoo-mcp server (HTTP on 127.0.0.1 only).
# Runs from its OWN venv (mcp 2.x) - see the setup commands I sent.
# Connection settings come from the .env file next to this script (never commit it).
# Required there: ODOO_URL, ODOO_DB, ODOO_USER, ODOO_API_KEY (same as odoo_client.py).
cd "$(dirname "$0")"
set -a; source ./.env; set +a
export ODOO_USERNAME="$ODOO_USER"
export ODOO_PASSWORD="$ODOO_API_KEY"
export ODOO_TRANSPORT="xmlrpc"
# Only 7 read tools instead of 41, so the 7b model does not get lost:
export ODOO_MCP_TOOLS_INCLUDE="search_records,read_record,aggregate_records,get_model_fields,list_models,get_odoo_profile,health_check"
# Writes stay OFF (ODOO_MCP_ENABLE_WRITES not set).
exec "$HOME/mcp-server-venv/bin/odoo-mcp" --transport streamable-http --host 127.0.0.1 --port 8000 --path /mcp
