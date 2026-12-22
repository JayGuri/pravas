"""Mongo documents → API shapes (see ARCHITECTURE.md › Shared shapes)."""

from __future__ import annotations

from typing import Any

from app.ai.scoring import ALL_FIELDS, completeness
from app.core import iso


def _ref(value: dict | None) -> dict | None:
    return {"id": str(value["id"]), "name": value.get("name")} if value else None


def profile_out(lead: dict) -> dict:
    out: dict[str, Any] = {f: lead.get(f) for f in ALL_FIELDS}
    out["target_countries"] = lead.get("target_countries") or []
    out["field_meta"] = {
        k: {**v, "updated_at": iso(v.get("updated_at"))} for k, v in (lead.get("field_meta") or {}).items()
    }
    return out


def score_out(lead: dict) -> dict:
    return lead.get("score") or {
        "total": 0,
        "intent": 0,
        "financial": 0,
        "timeline": 0,
        "classification": "Cold",
        "reasons": [],
    }


def lead_summary(lead: dict) -> dict:
    return {
        "id": str(lead["_id"]),
        "name": lead.get("name"),
        "phone": lead.get("phone"),
        "email": lead.get("email"),
        "location": lead.get("location"),
        "course_interest": lead.get("course_interest"),
        "target_countries": lead.get("target_countries") or [],
        "score": score_out(lead),
        "status": lead.get("status", "new"),
        "persona": lead.get("persona"),
        "assigned_to": _ref(lead.get("assigned_to")),
        "last_contact_at": iso(lead.get("last_contact_at")),
        "completeness": completeness(lead)["percent"],
    }


def lead_out(lead: dict) -> dict:
    return {
        **profile_out(lead),
        **lead_summary(lead),
        "user_id": str(lead["user_id"]) if lead.get("user_id") else None,
        "flags": lead.get("flags") or {},
        "memory_summary": lead.get("memory_summary"),
        "notes": [
            {"id": n["id"], "text": n["text"], "author": _ref(n.get("author")), "at": iso(n.get("at"))}
            for n in lead.get("notes", [])
        ],
        "completeness": completeness(lead),
        "created_at": iso(lead.get("created_at")),
    }


def turn_out(turn: dict) -> dict:
    out = {"role": turn["role"], "text": turn["text"], "at": iso(turn.get("at"))}
    for key in ("intent", "sources", "grounded", "provider"):
        if turn.get(key) is not None:
            out[key] = turn[key]
    return out


def brief_out(brief: dict | None) -> dict | None:
    if not brief:
        return None
    return {**brief, "generated_at": iso(brief.get("generated_at"))}


# The counsellor's assessment (lead class, objections, sales actions) stays on the console side.
_STAFF_BRIEF = {"headline", "persona", "sentiment", "objections", "recommended_actions"}


def student_conversation_out(conv: dict) -> dict:
    out = conversation_out(conv)
    if out["brief"]:
        out["brief"] = {k: v for k, v in out["brief"].items() if k not in _STAFF_BRIEF}
    return out


def conversation_out(conv: dict, lead: dict | None = None) -> dict:
    out = {
        "id": str(conv["_id"]),
        "lead_id": str(conv["lead_id"]),
        "channel": conv["channel"],
        "language": conv.get("language", "en-IN"),
        "status": conv["status"],
        "started_at": iso(conv.get("started_at")),
        "ended_at": iso(conv.get("ended_at")),
        "turns": [turn_out(t) for t in conv.get("turns", [])],
        "brief": brief_out(conv.get("brief")),
    }
    if lead is not None:
        out["lead"] = lead_summary(lead)
    return out


def conversation_summary(conv: dict, lead_name: str | None = None) -> dict:
    turns = conv.get("turns", [])
    return {
        "id": str(conv["_id"]),
        "lead_id": str(conv["lead_id"]),
        "lead_name": lead_name,
        "channel": conv["channel"],
        "language": conv.get("language", "en-IN"),
        "status": conv["status"],
        "started_at": iso(conv.get("started_at")),
        "ended_at": iso(conv.get("ended_at")),
        "turn_count": len(turns),
        "last_message": turns[-1]["text"][:160] if turns else None,
        "headline": (conv.get("brief") or {}).get("headline"),
    }


def appointment_out(appt: dict) -> dict:
    return {
        "id": str(appt["_id"]),
        "starts_at": iso(appt["starts_at"]),
        "duration_min": appt.get("duration_min", 30),
        "mode": appt["mode"],
        "topic": appt.get("topic", ""),
        "status": appt["status"],
        "counsellor": _ref(appt.get("counsellor")),
        "student": _ref(appt.get("student")),
        "lead_id": str(appt["lead_id"]) if appt.get("lead_id") else None,
        "meeting_link": appt.get("meeting_link"),
        "created_at": iso(appt.get("created_at")),
    }


def gap_out(gap: dict) -> dict:
    return {
        "id": str(gap["_id"]),
        "question": gap.get("question"),
        "occurrences": gap.get("occurrences", 1),
        "status": gap.get("status", "open"),
        "answer": gap.get("answer"),
        "created_at": iso(gap.get("created_at")),
        "last_seen_at": iso(gap.get("last_seen_at")),
        "lead_id": str(gap["lead_id"]) if gap.get("lead_id") else None,
        "conversation_id": str(gap["conversation_id"]) if gap.get("conversation_id") else None,
    }


def entry_out(entry: dict) -> dict:
    return {
        "id": str(entry["_id"]),
        "title": entry["title"],
        "text": entry["text"],
        "tags": entry.get("tags", []),
        "author": _ref(entry.get("author")),
        "created_at": iso(entry.get("created_at")),
    }


def message_out(msg: dict) -> dict:
    return {
        "id": str(msg["_id"]),
        "lead_id": str(msg["lead_id"]) if msg.get("lead_id") else None,
        "lead_name": msg.get("lead_name"),
        "channel": msg.get("channel", "whatsapp"),
        "kind": msg.get("kind"),
        "body": msg.get("body"),
        "status": msg.get("status"),
        "error": msg.get("error"),
        "created_at": iso(msg.get("created_at")),
    }
