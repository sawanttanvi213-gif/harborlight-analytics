"""Run the full FICTIONAL travel analytics workflow offline (no API key, no AI) and print a summary.

Everything it saves is labelled synthetic/fictional or offline demo. Decisions and learnings are left to a person.

    $env:MI_DB_PATH = "data/travel_demo.sqlite3"; python scripts/travel_demo_workflow.py
    $env:MI_DEMO_AI = "1"; streamlit run app.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.mi import demo_data  # noqa: E402
from src.mi.ai.client import AIClient  # noqa: E402
from src.mi.config import load_settings  # noqa: E402
from src.mi.db import connect, init_db  # noqa: E402
from src.mi.demo_loader import run_offline_travel_workflow  # noqa: E402
from src.mi.repositories import Repository  # noqa: E402


def main() -> None:
    settings = load_settings()
    conn = connect(settings.db_path)
    init_db(conn)
    repo = Repository(conn)
    demo_data.seed_demo_brands(repo)
    ai = AIClient(type(settings)(**{**settings.__dict__, "demo_ai": True, "openai_api_key": None}))
    out = run_offline_travel_workflow(repo, ai)
    print("SYNTHETIC, FICTIONAL DATA. Offline demo output (not AI).")
    for k, v in out.items():
        print(f"{k}: {v}")
    print(f"Database: {settings.db_path}")


if __name__ == "__main__":
    main()
