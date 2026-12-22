"""Write the public catalogue to frontend/prerender/catalog.json, which the web build turns into static pages.

Run after editing data/kb: python -m scripts.export_catalog   (a test fails while the file is out of date)
"""

import json
from pathlib import Path

from app.ai.kb import load_kb
from app.routes import catalog

OUT = Path(__file__).resolve().parents[2] / "frontend" / "prerender" / "catalog.json"


def snapshot() -> str:
    data = {
        "universities": catalog.universities(country=None, q=None, subject=None)["items"],
        "university": {u["id"]: catalog.university(u["id"]) for u in load_kb().universities},
        "scholarships": catalog.scholarships(country=None, level=None, funding=None)["items"],
        "cities": catalog.cities(country=None)["items"],
    }
    return json.dumps(data, ensure_ascii=False, indent=1) + "\n"


if __name__ == "__main__":
    OUT.write_text(snapshot(), encoding="utf-8", newline="\n")
    print(f"wrote {OUT}")
