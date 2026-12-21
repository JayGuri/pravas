"""Seed staff accounts and (optionally) a realistic demo dataset.

    python -m scripts.seed                 # admin + counsellors (idempotent)
    python -m scripts.seed --demo          # + demo students whose conversations run through the real engine
    python -m scripts.seed --reset-demo    # remove everything tagged demo: true, then exit

Demo conversations are not hand-written records: scripted student messages are fed to the same
engine the app uses (rules mode, no LLM), so profiles, scores, gaps and briefs are real outputs.
Every demo document carries `demo: true`. Emails use the reserved .example domain.
Passwords come from SEED_*_PASSWORD env vars; development defaults are refused in production.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import secrets
import sys
from datetime import UTC, datetime, timedelta, timezone

from app import db as database
from app.ai import engine
from app.config import settings
from app.core import hash_password, now
from app.routes.console import reload_custom_entries

IST = timezone(timedelta(hours=5, minutes=30))
DEV_PASSWORDS = {"admin": "PravasAdmin#2026", "counsellor": "PravasCounsel#2026", "student": "PravasStudent#2026"}

STAFF = [
    ("Meera Kapoor", "admin@pravas.example", "admin"),
    ("Arjun Desai", "arjun@pravas.example", "counsellor"),
    ("Nisha Verma", "nisha@pravas.example", "counsellor"),
    ("Imran Qureshi", "imran@pravas.example", "counsellor"),
]

# (name, email or None for phone-only, phone, channel, language, days_ago, status, messages)
DEMO = [
    (
        "Aarav Mehta",
        "student@pravas.example",
        "+919820011001",
        "web",
        "en-IN",
        2,
        "qualified",
        [
            "Hi, I'm Aarav Mehta from Pune",
            "I want to do an MSc in Data Science in the UK for September 2027",
            "What is the tuition for MSc Data Science at UCL?",
            "I got 78% in my BTech in Computer Science and my IELTS score is 7.5",
            "My budget is around 35 lakhs. How much bank balance do I need for the UK visa?",
            "Can I talk to a counsellor to plan my applications?",
        ],
    ),
    (
        "Sneha Iyer",
        "sneha.iyer@pravas.example",
        "+919845022002",
        "web",
        "en-IN",
        5,
        "contacted",
        [
            "Hello, my name is Sneha Iyer and I live in Bangalore",
            "I'm planning an MBA in Ireland, maybe January 2027",
            "I'm preparing for PTE right now",
            "Are there scholarships for Indian students in Ireland?",
            "My budget is 28 lakh, can I work part time while studying in Ireland?",
        ],
    ),
    (
        "Rohan Kulkarni",
        None,
        "+919890033003",
        "phone",
        "en-IN",
        1,
        "new",
        [
            "Hi, this is Rohan Kulkarni calling from Nashik",
            "I'm confused, I don't know where to start. I want to study computer science abroad",
            "I haven't taken IELTS yet",
            "My family can arrange maybe 18 lakhs, is that enough for the UK?",
        ],
    ),
    (
        "Fatima Shaikh",
        "fatima.shaikh@pravas.example",
        "+919867044004",
        "web",
        "en-IN",
        8,
        "qualified",
        [
            "Hi I am Fatima Shaikh from Mumbai",
            "Which universities in Dubai offer MSc AI?",
            "I want to do an MSc in Artificial Intelligence in Dubai for September 2027",
            "I have 82% in BSc IT and 2 years of work experience",
            "My budget is 25 lakh",
        ],
    ),
    (
        "Karan Singh",
        "karan.singh@pravas.example",
        "+919811055005",
        "web",
        "en-IN",
        12,
        "contacted",
        [
            "Hello, I'm Karan Singh from Delhi",
            "My UK visa was refused last year, I'm worried about applying again",
            "I want to do an MSc in Finance in the UK for September 2027",
            "How long is the graduate route after masters?",
        ],
    ),
    (
        "Priyanka Nair",
        "priyanka.nair@pravas.example",
        "+919847066006",
        "web",
        "en-IN",
        16,
        "applying",
        [
            "Hi, my name is Priyanka Nair, I'm from Kochi",
            "I want to do an LLM in Ireland for September 2027, I'm interested in Trinity College Dublin",
            "What is the IELTS requirement for Trinity College Dublin? I scored IELTS 7",
            "I have 72% in my LLB and my budget is 40 lakhs",
            "Please book a session with a counsellor",
        ],
    ),
    (
        "Sunita Joshi",
        None,
        "+919822077007",
        "phone",
        "hi-IN",
        3,
        "new",
        [
            "Namaste, meri beti ke liye call kar rahi hoon. My daughter wants to study public health in the UK",
            "She has 68% in her BSc and wants to go in September 2027",
            "UK mein kitna kharcha hoga? Is it safe for girls?",
        ],
    ),
    (
        "Vikram Rao",
        None,
        "+919900088008",
        "phone",
        "en-IN",
        6,
        "new",
        [
            "Hello this is Vikram Rao from Hyderabad",
            "Do UK universities accept a 15 year education gap?",
            "Can I take my pet dog with me to Ireland?",
            "Which intake is better for a mechanical engineering masters?",
        ],
    ),
    (
        "Ananya Gupta",
        "ananya.gupta@pravas.example",
        "+919810099009",
        "web",
        "en-IN",
        20,
        "enrolled",
        [
            "Hi, I'm Ananya Gupta from Noida",
            "I'm comparing UCL and the University of Edinburgh for an MSc Computer Science, what are the deadlines?",
            "My IELTS is 8 and I have 85% in BTech",
            "I'm aiming for September 2027 and budget is 45 lakhs",
        ],
    ),
]


def _password(role: str) -> str:
    value = os.environ.get(f"SEED_{role.upper()}_PASSWORD")
    if value:
        return value
    if settings.is_production and settings.DEMO_MODE and role != "admin":
        return secrets.token_urlsafe(18)  # demo visitors use one-click sign-in; nobody needs this password
    if settings.is_production:
        sys.exit(f"Set SEED_{role.upper()}_PASSWORD; development default passwords are refused in production.")
    return DEV_PASSWORDS[role]


async def seed_staff(db, *, admin_only: bool = False) -> dict[str, dict]:
    out = {}
    for name, email, role in STAFF:
        if admin_only and role != "admin":
            continue
        existing = await db.users.find_one({"email": email})
        if existing:
            out[email] = existing
            continue
        doc = {
            "name": name,
            "email": email,
            "password_hash": hash_password(_password(role)),
            "role": role,
            "phone": None,
            "phone_verified": False,
            "active": True,
            "created_at": now(),
        }
        doc["_id"] = (await db.users.insert_one(doc)).inserted_id
        out[email] = doc
        print(f"  created {role:<10} {email}")
    return out


async def _shift(db, lead_id, conv_id, delta: timedelta) -> None:
    """Move a freshly simulated conversation back in time so the dashboard shows a realistic history."""
    conv = await db.conversations.find_one({"_id": conv_id})
    turns = [{**t, "at": t["at"] - delta} for t in conv["turns"]]
    update = {"turns": turns, "started_at": conv["started_at"] - delta, "demo": True}
    if conv.get("ended_at"):
        update["ended_at"] = conv["ended_at"] - delta
    if conv.get("brief"):
        update["brief"] = {**conv["brief"], "generated_at": conv["brief"]["generated_at"] - delta}
    await db.conversations.update_one({"_id": conv_id}, {"$set": update})
    lead = await db.leads.find_one({"_id": lead_id})
    await db.leads.update_one(
        {"_id": lead_id},
        {
            "$set": {
                "created_at": lead["created_at"] - delta,
                "last_contact_at": lead["last_contact_at"] - delta,
                "demo": True,
            }
        },
    )
    await db.kb_gaps.update_many({"conversation_id": conv_id}, {"$set": {"demo": True}})
    await db.outbound_messages.update_many({"conversation_id": conv_id}, {"$set": {"demo": True}})


def _next_weekday_slot(days_ahead: int, hour: int, minute: int = 0) -> datetime:
    day = (now().astimezone(IST) + timedelta(days=days_ahead)).date()
    while day.weekday() == 6:
        day += timedelta(days=1)
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=IST).astimezone(UTC)


async def seed_demo(db, staff: dict[str, dict]) -> None:
    if await db.leads.count_documents({"demo": True}):
        print("  demo data already present (use --reset-demo to rebuild)")
        return
    providers = settings.LLM_PROVIDERS
    settings.LLM_PROVIDERS = ""  # deterministic rules mode for reproducible demo data
    try:
        await _seed_demo(db, staff)
    finally:
        settings.LLM_PROVIDERS = providers  # this also runs inside the live server, which keeps its LLM


async def _seed_demo(db, staff: dict[str, dict]) -> None:
    counsellors = [u for u in staff.values() if u["role"] == "counsellor"]
    student_pw = hash_password(_password("student"))
    for i, (name, email, phone, channel, language, days_ago, status, messages) in enumerate(DEMO):
        if email:
            user = {
                "name": name,
                "email": email,
                "password_hash": student_pw,
                "role": "student",
                "phone": phone,
                "phone_verified": True,
                "active": True,
                "created_at": now() - timedelta(days=days_ago),
                "demo": True,
            }
            user["_id"] = (await db.users.insert_one(user)).inserted_id
            lead = await engine.get_or_create_lead_for_user(db, user)
        else:
            lead = await engine.get_or_create_lead_for_phone(db, phone)
        c = counsellors[i % len(counsellors)]
        await db.leads.update_one(
            {"_id": lead["_id"]}, {"$set": {"assigned_to": {"id": c["_id"], "name": c["name"]}, "status": status}}
        )
        lead = await db.leads.find_one({"_id": lead["_id"]})
        conv = await engine.start_conversation(
            db, lead, channel, language, external_id=f"demo-call-{i}" if channel == "phone" else None
        )
        for text in messages:
            await engine.handle_turn(db, conv, text)
        await engine.end_conversation(db, conv)
        await _shift(db, lead["_id"], conv["_id"], timedelta(days=days_ago, hours=i))
        lead = await db.leads.find_one({"_id": lead["_id"]})
        print(f"  {name:<16} {channel:<5} {lead['score']['classification']:<4} {lead['score']['total']:>3}/100")

    aarav = await db.users.find_one({"email": "student@pravas.example"})
    aarav_lead = await db.leads.find_one({"user_id": aarav["_id"]})
    priyanka = await db.users.find_one({"email": "priyanka.nair@pravas.example"})
    priyanka_lead = await db.leads.find_one({"user_id": priyanka["_id"]})
    for student, lead, starts, topic in [
        (aarav, aarav_lead, _next_weekday_slot(1, 11), "Shortlist and application plan for MSc Data Science"),
        (priyanka, priyanka_lead, _next_weekday_slot(3, 15, 30), "LLM applications to Trinity and UCD"),
    ]:
        c = lead["assigned_to"]
        await db.appointments.insert_one(
            {
                "starts_at": starts,
                "duration_min": settings.SLOT_MINUTES,
                "mode": "video",
                "topic": topic,
                "status": "booked",
                "counsellor_id": c["id"],
                "counsellor": c,
                "student_id": student["_id"],
                "student": {"id": student["_id"], "name": student["name"]},
                "lead_id": lead["_id"],
                "meeting_link": f"https://meet.jit.si/PravasCounselling-demo-{str(lead['_id'])[-8:]}",
                "created_at": now(),
                "demo": True,
            }
        )
    await db.leads.update_one(
        {"_id": aarav_lead["_id"]},
        {
            "$push": {
                "notes": {
                    "id": "demo-note-1",
                    "text": "Strong profile. Shortlist UCL (reach), Manchester and Leeds; check CAS timeline.",
                    "author": aarav_lead["assigned_to"],
                    "at": now() - timedelta(days=1),
                }
            }
        },
    )
    print("  booked 2 demo appointments")


async def reset_demo(db) -> None:
    for coll in ("users", "leads", "conversations", "appointments", "kb_gaps", "outbound_messages"):
        res = await db[coll].delete_many({"demo": True})
        print(f"  removed {res.deleted_count:>3} demo docs from {coll}")


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--demo", action="store_true", help="also create demo students and conversations")
    parser.add_argument("--reset-demo", action="store_true", help="delete all demo-tagged documents and exit")
    args = parser.parse_args()
    db = await database.connect()
    try:
        if args.reset_demo:
            await reset_demo(db)
            return
        print("Staff accounts:")
        staff = await seed_staff(db)
        await reload_custom_entries(db)
        if args.demo:
            print("Demo data:")
            await seed_demo(db, staff)
        if not settings.is_production and not any(os.environ.get(f"SEED_{r.upper()}_PASSWORD") for r in DEV_PASSWORDS):
            print("\nDevelopment sign-ins (change these for any shared deployment):")
            print(f"  admin      admin@pravas.example   / {DEV_PASSWORDS['admin']}")
            print(f"  counsellor arjun@pravas.example   / {DEV_PASSWORDS['counsellor']}")
            if args.demo:
                print(f"  student    student@pravas.example / {DEV_PASSWORDS['student']}")
    finally:
        await database.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
