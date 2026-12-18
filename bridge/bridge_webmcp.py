"""Small, ID-scoped browser adapter. Never export the native MCP dispatcher."""
import hashlib
import re
import secrets
import time


class Refused(ValueError):
    pass


def _result_path(cb, name):
    # Only media intentionally staged at the top level of 99_work.
    if not isinstance(name, str) or not re.fullmatch(r"[\w][\w .-]{0,159}", name):
        raise Refused("invalid_filename")
    base = cb.workspace_root().resolve() / "99_work"
    src = base / name
    if (src.suffix.lower() not in cb.SHOW_EXT or not src.is_file()
            or base.resolve() != base or src.resolve() != src
            or src.stat().st_size > 150 * 1024 * 1024):
        raise Refused("invalid_media")
    return src


def _summary(req):
    keys = ("id", "step", "title", "character_name", "status", "prompt",
            "credit_limit_mcp", "estimated_mcp_credits", "credits_used_mcp", "user_answer")
    data = {key: req.get(key) for key in keys}
    data["result_count"] = len(req.get("results") or [])
    data["reference_count"] = len((req.get("library") or {}).get("references") or [])
    return data


def dispatch(cb, workspace, body):
    if not isinstance(body, dict) or body.get("workspace_id") != workspace:
        raise Refused("workspace_mismatch")
    action = body.get("action")
    if action == "status":
        health = cb._load_health()
        credits = cb.load_credits()
        root = cb.workspace_root().resolve()
        return {
            "workspace_id": workspace, "workspace_name": "/".join(root.parts[-2:]),
            "version": cb.VERSION, "local_wait_active": cb._wait_active(),
            "tripo_config_detected": cb.detect_tripo_mcp_config()["detected"],
            "tripo_last_report": health.get("tripo_state", "unknown"),
            "reported_at": health.get("checked_at"),
            "cached_mcp_balance": credits.get("mcp_balance"),
            "balance_age_sec": credits.get("mcp_age_sec"),
            "higgsfield": "not_verified", "generation_enabled": False,
        }
    rid = body.get("id")
    if not isinstance(rid, str) or not cb.ID_RE.fullmatch(rid):
        raise Refused("invalid_id")
    if action in ("read", "wait"):
        end = time.monotonic() + (15 if action == "wait" else 0)
        while True:
            req = cb.load_req(rid)
            ready = req["status"] == "pending" or cb._is_resumed_waiting_pickup(req)
            if ready or req["status"] != "waiting_user" or time.monotonic() >= end:
                return dict(_summary(req), ready=ready)
            time.sleep(0.5)

    session = body.get("session")
    if not isinstance(session, str) or not re.fullmatch("[a-f0-9]{64}", session):
        raise Refused("invalid_session")
    key = hashlib.sha256(session.encode()).hexdigest()
    with cb._agent_lock():
        req = cb.load_req(rid)
        if cb._wait_active():
            raise Refused("local_listener_active")
        if action == "claim":
            if req["status"] != "pending" and not cb._is_resumed_waiting_pickup(req):
                raise Refused("not_pending")
            if req["status"] != "pending" and req.get("worker_name") != "WebMCP":
                raise Refused("other_worker")
            req.update(status="working", worker_name="WebMCP", browser_owner=key,
                       resume_pending=False, resume_handled_at=time.time())
            cb.add_message(req, "WebMCP が指定の依頼を受け取りました")
        elif (req["status"] != "working" or cb._is_resumed_waiting_pickup(req)
              or not secrets.compare_digest(req.get("browser_owner", ""), key)):
            raise Refused("not_your_active_request")
        elif action in ("progress", "confirm"):
            msg = body.get("message")
            if not isinstance(msg, str) or not msg.strip() or len(msg) > 1000:
                raise Refused("invalid_message")
            cb.add_message(req, msg.strip())
            if action == "confirm":
                req["status"] = "waiting_user"
        elif action == "result":
            src = _result_path(cb, body.get("filename"))
            if any(item.get("path") == str(src) for item in req.get("results", [])):
                raise Refused("already_registered")
            return cb.t_result({"id": rid, "path": str(src), "label": src.name})
        elif action == "release":
            req["status"] = "pending"
            req.pop("browser_owner", None)
            req.pop("worker_name", None)
            cb.add_message(req, "WebMCP が依頼を待機中に戻しました")
        else:
            raise Refused("unknown_action")
        cb.save_req(req)
        return {"id": rid, "status": req["status"]}
