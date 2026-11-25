"""
=============================================================================
Lyra AI Platform — Client API Gateway, Licensing & Credit Quota Engine
Manages API key validation, task credit deduction, Razorpay-ready billing,
and IP protection to secure backend model weights and proprietary pipelines.
=============================================================================
"""

import os
import sys
import time
import json
import sqlite3
import secrets
import hashlib
import hmac
from typing import Dict, Any, List, Optional, Tuple

_backend_dir = os.path.dirname(os.path.abspath(__file__))
_data_dir = os.path.join(_backend_dir, "data")
os.makedirs(_data_dir, exist_ok=True)
_DB_PATH = os.path.join(_data_dir, "licensing.db")

# Credit Cost Table
CREDIT_COSTS: Dict[str, Dict[str, Any]] = {
    "yolo_inference": {
        "cost": 1,
        "label": "YOLO Neural Vision Inference",
        "unit": "per image"
    },
    "webcam_stream": {
        "cost": 1,
        "label": "Live Camera Neural Inspection",
        "unit": "per 10-sec block"
    },
    "table_ocr": {
        "cost": 2,
        "label": "PaddleOCR Tabular Document Extraction",
        "unit": "per document"
    },
    "whisper_speech": {
        "cost": 3,
        "label": "OpenAI Whisper Speech-to-Text",
        "unit": "per audio clip"
    },
    "llm_reasoning": {
        "cost": 2,
        "label": "Local LLM Neural Document Reasoning",
        "unit": "per prompt"
    },
    "model_training": {
        "cost": 25,
        "label": "CUDA Model Fine-Tuning & Validation",
        "unit": "per training session"
    },
    "edge_export": {
        "cost": 10,
        "label": "Edge Optimization & Benchmark Suite",
        "unit": "per export bundle"
    },
    "batch_annotation": {
        "cost": 5,
        "label": "Batch Auto-Annotation & Dataset Pipeline",
        "unit": "per batch job"
    },
    "model_arena": {
        "cost": 2,
        "label": "Head-to-Head Model Arena & Benchmark",
        "unit": "per evaluation run"
    }
}

DEFAULT_MASTER_KEY = "lyra_master_admin_2026"
DEFAULT_DEMO_KEY = "lyra_demo_client_100"


def _get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(_DB_PATH, timeout=10.0)
    conn.row_factory = sqlite3.Row
    return conn


def init_licensing_db() -> None:
    """Initialize licensing database tables and seed default keys if missing."""
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS api_keys (
                key TEXT PRIMARY KEY,
                client_name TEXT NOT NULL,
                client_email TEXT,
                credits_remaining INTEGER NOT NULL,
                credits_total INTEGER NOT NULL,
                tier TEXT NOT NULL DEFAULT 'demo',
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at REAL NOT NULL,
                expires_at REAL
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS credit_ledger (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                key TEXT NOT NULL,
                task TEXT NOT NULL,
                credits_deducted INTEGER NOT NULL,
                remaining_balance INTEGER NOT NULL,
                reference_id TEXT,
                timestamp REAL NOT NULL
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS billing_orders (
                order_id TEXT PRIMARY KEY,
                key TEXT NOT NULL,
                amount_inr REAL NOT NULL,
                credits_allotted INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'created',
                payment_id TEXT,
                created_at REAL NOT NULL
            )
        """)

        # Seed master admin key (unlimited credits)
        cursor.execute("SELECT key FROM api_keys WHERE key = ?", (DEFAULT_MASTER_KEY,))
        if not cursor.fetchone():
            cursor.execute("""
                INSERT INTO api_keys (key, client_name, client_email, credits_remaining, credits_total, tier, is_active, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (DEFAULT_MASTER_KEY, "Lyra Master Admin", "admin@arenesha.ai", 999999, 999999, "enterprise", 1, time.time()))

        # Seed default demo key with 100 free credits
        cursor.execute("SELECT key FROM api_keys WHERE key = ?", (DEFAULT_DEMO_KEY,))
        if not cursor.fetchone():
            cursor.execute("""
                INSERT INTO api_keys (key, client_name, client_email, credits_remaining, credits_total, tier, is_active, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (DEFAULT_DEMO_KEY, "Demo Evaluation Client", "client@demo.com", 100, 100, "demo", 1, time.time()))

        conn.commit()


def get_credit_costs() -> Dict[str, Dict[str, Any]]:
    """Return dictionary of credit costs across all studio features."""
    return CREDIT_COSTS


def validate_key(api_key: Optional[str]) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """
    Validate an API key. Returns (is_valid, error_message, client_data).
    """
    if not api_key or not str(api_key).strip():
        return False, "Missing API Key. Please provide X-API-Key header or api_key parameter.", None

    clean_key = str(api_key).strip()
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT key, client_name, client_email, credits_remaining, credits_total, tier, is_active, created_at, expires_at
            FROM api_keys WHERE key = ?
        """, (clean_key,))
        row = cursor.fetchone()

        if not row:
            return False, "Invalid API Key. Access denied.", None

        if not row["is_active"]:
            return False, "API Key is suspended or deactivated. Contact support.", None

        if row["expires_at"] and time.time() > row["expires_at"]:
            return False, "API Key has expired. Please renew your licensing subscription.", None

        client_data = {
            "key": row["key"],
            "client_name": row["client_name"],
            "client_email": row["client_email"],
            "credits_remaining": row["credits_remaining"],
            "credits_total": row["credits_total"],
            "tier": row["tier"],
            "is_active": bool(row["is_active"]),
            "created_at": row["created_at"],
            "is_master": row["key"] == DEFAULT_MASTER_KEY
        }
        return True, "Valid", client_data


def deduct_credits(api_key: Optional[str], task: str) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """
    Check credit balance and deduct credits for a requested AI task.
    Returns (success, message, telemetry_dict).
    """
    is_valid, msg, client = validate_key(api_key)
    if not is_valid or not client:
        return False, msg, None

    # Master admin key bypasses credit deductions
    if client.get("is_master"):
        return True, "Master key active (unlimited quota)", {
            "credits_deducted": 0,
            "credits_remaining": client["credits_remaining"],
            "client_name": client["client_name"],
            "tier": client["tier"]
        }

    cost_info = CREDIT_COSTS.get(task, {"cost": 1, "label": task})
    cost = cost_info.get("cost", 1)

    if client["credits_remaining"] < cost:
        return False, (
            f"Insufficient credits for '{cost_info.get('label', task)}'. "
            f"Required: {cost} credits, Remaining: {client['credits_remaining']} credits. "
            f"Please top up your API key balance."
        ), {
            "code": "INSUFFICIENT_CREDITS",
            "cost_required": cost,
            "credits_remaining": client["credits_remaining"],
            "topup_url": "/api/billing/plans"
        }

    # Deduct from DB
    new_balance = client["credits_remaining"] - cost
    now = time.time()
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE api_keys SET credits_remaining = ? WHERE key = ?", (new_balance, client["key"]))
        cursor.execute("""
            INSERT INTO credit_ledger (key, task, credits_deducted, remaining_balance, reference_id, timestamp)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (client["key"], task, cost, new_balance, "", now))
        conn.commit()

    return True, f"Deducted {cost} credit(s).", {
        "credits_deducted": cost,
        "credits_remaining": new_balance,
        "task": task,
        "client_name": client["client_name"],
        "tier": client["tier"]
    }


def generate_key(
    client_name: str,
    client_email: str = "",
    credits: int = 100,
    tier: str = "demo",
    valid_days: Optional[int] = None
) -> Dict[str, Any]:
    """Generate a new secure API key for a client."""
    client_slug = "".join(c for c in client_name.lower().replace(" ", "_") if c.isalnum() or c == "_")[:12]
    random_hex = secrets.token_hex(6)
    new_key = f"lyra_{tier}_{client_slug}_{random_hex}"
    now = time.time()
    expires_at = (now + valid_days * 86400) if valid_days else None

    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO api_keys (key, client_name, client_email, credits_remaining, credits_total, tier, is_active, created_at, expires_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (new_key, client_name.strip(), client_email.strip(), credits, credits, tier, 1, now, expires_at))
        conn.commit()

    return {
        "key": new_key,
        "client_name": client_name.strip(),
        "client_email": client_email.strip(),
        "credits_remaining": credits,
        "credits_total": credits,
        "tier": tier,
        "is_active": True,
        "created_at": now,
        "expires_at": expires_at
    }


def add_credits(api_key: str, credits: int, reference_id: str = "topup") -> Tuple[bool, str, int]:
    """Add credits to an existing API key."""
    is_valid, msg, client = validate_key(api_key)
    if not is_valid or not client:
        return False, msg, 0

    new_balance = client["credits_remaining"] + credits
    new_total = client["credits_total"] + credits
    now = time.time()

    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE api_keys SET credits_remaining = ?, credits_total = ? WHERE key = ?
        """, (new_balance, new_total, client["key"]))
        cursor.execute("""
            INSERT INTO credit_ledger (key, task, credits_deducted, remaining_balance, reference_id, timestamp)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (client["key"], "credit_topup", -credits, new_balance, reference_id, now))
        conn.commit()

    return True, f"Successfully credited {credits} credits.", new_balance


def list_keys() -> List[Dict[str, Any]]:
    """List all registered API keys (for admin overview)."""
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT key, client_name, client_email, credits_remaining, credits_total, tier, is_active, created_at, expires_at
            FROM api_keys ORDER BY created_at DESC
        """)
        rows = cursor.fetchall()
        return [dict(r) for r in rows]


def get_ledger(api_key: str, limit: int = 25) -> List[Dict[str, Any]]:
    """Return transaction history for a given key."""
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, key, task, credits_deducted, remaining_balance, reference_id, timestamp
            FROM credit_ledger WHERE key = ? ORDER BY id DESC LIMIT ?
        """, (api_key, limit))
        return [dict(r) for r in cursor.fetchall()]


def create_mock_billing_order(api_key: str, plan_id: str) -> Dict[str, Any]:
    """
    Create a Razorpay-compatible order for credit top-up.
    Plans:
      - 'starter': 250 credits @ 299 INR
      - 'growth': 1000 credits @ 999 INR
      - 'enterprise': 5000 credits @ 3999 INR
    """
    plans = {
        "starter": {"credits": 250, "inr": 299, "title": "Starter Pack (250 Credits)"},
        "growth": {"credits": 1000, "inr": 999, "title": "Growth Pack (1,000 Credits)"},
        "enterprise": {"credits": 5000, "inr": 3999, "title": "Scale Pack (5,000 Credits)"}
    }
    selected_plan = plans.get(plan_id, plans["growth"])
    order_id = f"order_lyra_{secrets.token_hex(8)}"
    now = time.time()

    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO billing_orders (order_id, key, amount_inr, credits_allotted, status, created_at)
            VALUES (?, ?, ?, ?, 'created', ?)
        """, (order_id, api_key, selected_plan["inr"], selected_plan["credits"], now))
        conn.commit()

    return {
        "order_id": order_id,
        "amount_inr": selected_plan["inr"],
        "currency": "INR",
        "credits": selected_plan["credits"],
        "title": selected_plan["title"],
        "key": api_key
    }


def complete_billing_order(order_id: str, payment_id: Optional[str] = None) -> Tuple[bool, str, int]:
    """Finalize order, verify, and deposit credits into user API key."""
    with _get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT order_id, key, credits_allotted, status FROM billing_orders WHERE order_id = ?", (order_id,))
        row = cursor.fetchone()
        if not row:
            return False, "Order not found", 0

        if row["status"] == "paid":
            return True, "Order already processed", 0

        credits = row["credits_allotted"]
        api_key = row["key"]
        pay_id = payment_id or f"pay_mock_{secrets.token_hex(6)}"

        cursor.execute("UPDATE billing_orders SET status = 'paid', payment_id = ? WHERE order_id = ?", (pay_id, order_id))
        conn.commit()

    success, msg, new_bal = add_credits(api_key, credits, reference_id=order_id)
    return success, msg, new_bal


# Auto-initialize database on import
init_licensing_db()
