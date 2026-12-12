"""Generate a stable contract for frontend development without starting a server."""
import json
import os
from pathlib import Path


def main():
    os.environ["QDRANT_PATH"] = ":memory:"
    from backend.app import app

    target = Path(__file__).resolve().parents[1] / "docs" / "openapi.json"
    target.write_text(json.dumps(app.openapi(), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                      encoding="utf-8")


if __name__ == "__main__":
    main()
