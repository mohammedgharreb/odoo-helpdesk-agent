"""Thin Odoo XML-RPC client.

Connection settings are read from environment variables (or a local .env
file, which must never be committed). The client authenticates once at import
time and exposes odoo() for calling any model method.
"""

import os
import xmlrpc.client

from dotenv import load_dotenv

# --- Configuration ----------------------------------------------------------

load_dotenv()  # reads .env in this folder (never commit it!)

ODOO_URL = os.environ["ODOO_URL"]          # e.g. http://localhost:8069
ODOO_DB = os.environ["ODOO_DB"]            # database name
ODOO_USER = os.environ["ODOO_USER"]        # login of a dedicated API user
ODOO_API_KEY = os.environ["ODOO_API_KEY"]  # Preferences > Account Security > New API Key

# --- Authentication ---------------------------------------------------------

# The "common" endpoint handles login; "object" (below) runs model methods.
common = xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/common")
uid = common.authenticate(ODOO_DB, ODOO_USER, ODOO_API_KEY, {})
if not uid:
    raise RuntimeError("Odoo authentication failed - check ODOO_DB / ODOO_USER / ODOO_API_KEY")

# --- Public API -------------------------------------------------------------

models = xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/object")


def odoo(model: str, method: str, *args, **kwargs):
    """Call any Odoo model method through execute_kw."""
    return models.execute_kw(ODOO_DB, uid, ODOO_API_KEY, model, method, args, kwargs)
