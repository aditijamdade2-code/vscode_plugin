"""
=============================================================================
Lyra AI Platform - Real-Time Webhook & Event Automation Rules Engine
Evaluates live object detections against declarative trigger rules, dispatches
asynchronous alerts via Generic Webhooks, Slack, Discord, and Local Commands,
and maintains an audit log with debounce cooldowns.
=============================================================================
"""

import os
import sys
import time
import json
import uuid
import threading
import subprocess
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

try:
    import urllib.request
    import urllib.error
    _HAS_URLLIB = True
except ImportError:
    _HAS_URLLIB = False

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

RULES_FILE = DATA_DIR / "alert_rules.json"
EVENTS_FILE = DATA_DIR / "alert_events.json"

_RULES_LOCK = threading.Lock()
_MAX_HISTORY_EVENTS = 200

# Default sample rules if file does not exist
DEFAULT_RULES = [
    {
        "rule_id": "rule_person_safety",
        "name": "Restricted Person Detection Alert",
        "enabled": True,
        "trigger_class": "person",
        "min_confidence": 0.70,
        "min_count": 1,
        "channel_type": "webhook",
        "target_url_or_cmd": "http://127.0.0.1:8000/api/mock_webhook",
        "cooldown_seconds": 30,
        "last_triggered_at": 0.0,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    },
    {
        "rule_id": "rule_vehicle_count",
        "name": "Traffic Volume Threshold Alert",
        "enabled": False,
        "trigger_class": "car",
        "min_confidence": 0.60,
        "min_count": 3,
        "channel_type": "discord",
        "target_url_or_cmd": "https://discord.com/api/webhooks/example",
        "cooldown_seconds": 60,
        "last_triggered_at": 0.0,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    }
]


def _load_rules_unlocked() -> List[Dict[str, Any]]:
    """Load alert rules from disk or initialize with defaults."""
    if not RULES_FILE.exists():
        _save_rules_unlocked(DEFAULT_RULES)
        return list(DEFAULT_RULES)
    try:
        with open(RULES_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return list(DEFAULT_RULES)


def _save_rules_unlocked(rules: List[Dict[str, Any]]) -> None:
    """Save alert rules to disk."""
    try:
        with open(RULES_FILE, "w", encoding="utf-8") as f:
            json.dump(rules, f, indent=2)
    except Exception as e:
        print(f"[Rules Engine] Error saving rules: {e}", file=sys.stderr)


def _load_events_unlocked() -> List[Dict[str, Any]]:
    """Load event history from disk."""
    if not EVENTS_FILE.exists():
        return []
    try:
        with open(EVENTS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def _record_event(event: Dict[str, Any]) -> None:
    """Append a triggered event to the audit log in a thread-safe manner."""
    with _RULES_LOCK:
        events = _load_events_unlocked()
        events.insert(0, event)
        if len(events) > _MAX_HISTORY_EVENTS:
            events = events[:_MAX_HISTORY_EVENTS]
        try:
            with open(EVENTS_FILE, "w", encoding="utf-8") as f:
                json.dump(events, f, indent=2)
        except Exception as e:
            print(f"[Rules Engine] Error saving event: {e}", file=sys.stderr)


def _send_http_json(url: str, payload: Dict[str, Any], timeout: float = 3.5) -> Tuple[bool, int, str]:
    """Dispatch HTTP POST with JSON body."""
    try:
        data_bytes = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data_bytes,
            headers={
                "Content-Type": "application/json",
                "User-Agent": "Lyra-AI-Alert-Dispatcher/1.3.9"
            },
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status_code = resp.getcode()
            body = resp.read().decode("utf-8", errors="ignore")[:300]
            return True, status_code, body
    except urllib.error.HTTPError as he:
        return False, he.code, f"HTTP Error: {he.reason}"
    except urllib.error.URLError as ue:
        return False, 0, f"Network Error: {ue.reason}"
    except Exception as e:
        return False, 0, str(e)


def _dispatch_worker(rule: Dict[str, Any], event_record: Dict[str, Any], detections_sample: List[Dict[str, Any]]) -> None:
    """Execute asynchronous alert dispatch in background thread."""
    channel = rule.get("channel_type", "webhook").lower()
    target = rule.get("target_url_or_cmd", "").strip()

    delivered_ok = False
    status_code = 0
    resp_message = ""

    if channel == "webhook":
        payload = {
            "event": "detection_alert",
            "rule_id": rule["rule_id"],
            "rule_name": rule["name"],
            "trigger_class": rule["trigger_class"],
            "matched_count": event_record["count_found"],
            "max_confidence": event_record["max_confidence"],
            "timestamp": event_record["timestamp"],
            "detections": detections_sample[:10]
        }
        delivered_ok, status_code, resp_message = _send_http_json(target, payload)

    elif channel == "slack":
        slack_payload = {
            "text": f"Lyra AI Alert: {rule['name']} detected {event_record['count_found']}x {rule['trigger_class']} (conf: {event_record['max_confidence']})",
            "blocks": [
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": f"*Lyra AI Detection Alert Triggered*\n*Rule:* {rule['name']}\n*Class:* `{rule['trigger_class']}`\n*Instances Detected:* `{event_record['count_found']}`\n*Max Confidence:* `{event_record['max_confidence']}`\n*Time:* `{event_record['timestamp']}`"
                    }
                }
            ]
        }
        delivered_ok, status_code, resp_message = _send_http_json(target, slack_payload)

    elif channel == "discord":
        discord_payload = {
            "content": f"**Lyra AI Detection Alert:** {rule['name']}",
            "embeds": [
                {
                    "title": rule["name"],
                    "color": 15548997,  # Red/Amber
                    "description": "Visual detection alert triggered by model inference stream.",
                    "fields": [
                        {"name": "Trigger Class", "value": str(rule["trigger_class"]), "inline": True},
                        {"name": "Instance Count", "value": str(event_record["count_found"]), "inline": True},
                        {"name": "Max Confidence", "value": str(event_record["max_confidence"]), "inline": True}
                    ],
                    "timestamp": event_record["timestamp"]
                }
            ]
        }
        delivered_ok, status_code, resp_message = _send_http_json(target, discord_payload)

    elif channel == "local_command":
        try:
            env = dict(os.environ)
            env["LYRA_ALERT_RULE"] = rule["name"]
            env["LYRA_ALERT_CLASS"] = rule["trigger_class"]
            env["LYRA_ALERT_COUNT"] = str(event_record["count_found"])
            env["LYRA_ALERT_CONF"] = str(event_record["max_confidence"])
            proc = subprocess.Popen(target, shell=True, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            delivered_ok = True
            status_code = 200
            resp_message = f"Process spawned (PID: {proc.pid})"
        except Exception as e:
            delivered_ok = False
            status_code = 500
            resp_message = str(e)

    event_record["delivered_ok"] = delivered_ok
    event_record["status_code"] = status_code
    event_record["response_message"] = resp_message

    _record_event(event_record)


def evaluate_detections_against_rules(detections: List[Dict[str, Any]], source_label: str = "stream") -> List[Dict[str, Any]]:
    """
    Evaluate detections against all active rules and trigger dispatches if conditions are satisfied.
    Applies debounce cooldown per rule to prevent alert storms.
    """
    if not detections:
        return []

    now = time.time()
    triggered_events = []

    with _RULES_LOCK:
        rules = _load_rules_unlocked()
        rules_modified = False

        for rule in rules:
            if not rule.get("enabled", True):
                continue

            target_class = str(rule.get("trigger_class", "*")).lower()
            min_conf = float(rule.get("min_confidence", 0.50))
            min_count = int(rule.get("min_count", 1))
            cooldown = float(rule.get("cooldown_seconds", 30))
            last_triggered = float(rule.get("last_triggered_at", 0.0))

            # Check cooldown debounce
            if (now - last_triggered) < cooldown:
                continue

            # Count matching detections
            matching_dets = []
            max_conf = 0.0

            for d in detections:
                c_name = str(d.get("class_name") or d.get("label") or "").lower()
                conf = float(d.get("confidence") or d.get("conf") or 0.0)

                if (target_class == "*" or target_class == c_name) and conf >= min_conf:
                    matching_dets.append(d)
                    if conf > max_conf:
                        max_conf = conf

            if len(matching_dets) >= min_count:
                # Trigger Rule!
                rule["last_triggered_at"] = now
                rules_modified = True

                event_id = f"evt_{uuid.uuid4().hex[:10]}"
                event_record = {
                    "event_id": event_id,
                    "rule_id": rule["rule_id"],
                    "rule_name": rule["name"],
                    "trigger_class": rule["trigger_class"],
                    "count_found": len(matching_dets),
                    "max_confidence": round(max_conf, 3),
                    "channel_type": rule.get("channel_type", "webhook"),
                    "target_url_or_cmd": rule.get("target_url_or_cmd", ""),
                    "source_label": source_label,
                    "delivered_ok": False,
                    "status_code": 0,
                    "response_message": "dispatching...",
                    "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now))
                }
                triggered_events.append(event_record)

                # Spawn background thread to dispatch alert
                thread = threading.Thread(
                    target=_dispatch_worker,
                    args=(dict(rule), event_record, matching_dets),
                    daemon=True
                )
                thread.start()

        if rules_modified:
            _save_rules_unlocked(rules)

    return triggered_events


def list_rules() -> List[Dict[str, Any]]:
    """Retrieve all configured alert rules."""
    with _RULES_LOCK:
        return _load_rules_unlocked()


def create_rule(
    name: str,
    trigger_class: str = "person",
    min_confidence: float = 0.70,
    min_count: int = 1,
    channel_type: str = "webhook",
    target_url_or_cmd: str = "",
    cooldown_seconds: int = 30,
    enabled: bool = True
) -> Dict[str, Any]:
    """Create and persist a new alert rule."""
    rule_id = f"rule_{uuid.uuid4().hex[:8]}"
    new_rule = {
        "rule_id": rule_id,
        "name": name.strip() or f"Alert for {trigger_class}",
        "enabled": bool(enabled),
        "trigger_class": trigger_class.strip().lower() or "*",
        "min_confidence": round(float(min_confidence), 2),
        "min_count": max(1, int(min_count)),
        "channel_type": channel_type.strip().lower(),
        "target_url_or_cmd": target_url_or_cmd.strip(),
        "cooldown_seconds": max(2, int(cooldown_seconds)),
        "last_triggered_at": 0.0,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    }

    with _RULES_LOCK:
        rules = _load_rules_unlocked()
        rules.append(new_rule)
        _save_rules_unlocked(rules)

    return new_rule


def update_rule(rule_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Update fields of an existing alert rule."""
    with _RULES_LOCK:
        rules = _load_rules_unlocked()
        target_rule = None
        for r in rules:
            if r["rule_id"] == rule_id:
                target_rule = r
                break
        if not target_rule:
            return None

        for k, v in updates.items():
            if k in target_rule and k not in ("rule_id", "created_at"):
                if k == "min_confidence":
                    target_rule[k] = round(float(v), 2)
                elif k in ("min_count", "cooldown_seconds"):
                    target_rule[k] = int(v)
                elif k == "enabled":
                    target_rule[k] = bool(v)
                else:
                    target_rule[k] = v

        _save_rules_unlocked(rules)
        return dict(target_rule)


def delete_rule(rule_id: str) -> bool:
    """Delete a rule by ID."""
    with _RULES_LOCK:
        rules = _load_rules_unlocked()
        orig_len = len(rules)
        rules = [r for r in rules if r["rule_id"] != rule_id]
        if len(rules) < orig_len:
            _save_rules_unlocked(rules)
            return True
        return False


def test_rule_delivery(rule_id: str) -> Dict[str, Any]:
    """Execute an immediate synchronous test delivery of a specific rule."""
    with _RULES_LOCK:
        rules = _load_rules_unlocked()
        target_rule = None
        for r in rules:
            if r["rule_id"] == rule_id:
                target_rule = dict(r)
                break

    if not target_rule:
        raise ValueError(f"Rule {rule_id} does not exist.")

    mock_dets = [{
        "class_name": target_rule["trigger_class"],
        "confidence": target_rule["min_confidence"] + 0.10,
        "xyxy": [50.0, 50.0, 200.0, 200.0]
    }]

    event_record = {
        "event_id": f"test_{uuid.uuid4().hex[:8]}",
        "rule_id": target_rule["rule_id"],
        "rule_name": f"[TEST] {target_rule['name']}",
        "trigger_class": target_rule["trigger_class"],
        "count_found": 1,
        "max_confidence": mock_dets[0]["confidence"],
        "channel_type": target_rule["channel_type"],
        "target_url_or_cmd": target_rule["target_url_or_cmd"],
        "source_label": "manual_test",
        "delivered_ok": False,
        "status_code": 0,
        "response_message": "",
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    }

    _dispatch_worker(target_rule, event_record, mock_dets)
    return event_record


def list_events(limit: int = 50) -> List[Dict[str, Any]]:
    """Retrieve event history records."""
    with _RULES_LOCK:
        events = _load_events_unlocked()
    return events[:limit]


def clear_events() -> bool:
    """Clear audit event log."""
    with _RULES_LOCK:
        try:
            with open(EVENTS_FILE, "w", encoding="utf-8") as f:
                json.dump([], f)
            return True
        except Exception:
            return False
