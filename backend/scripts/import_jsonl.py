"""Import a Clara JSONL WhatsApp log into Mongo. Safe to re-run.

Usage (from the backend directory):

    python scripts/import_jsonl.py samples/log_schema_samples.jsonl
    python scripts/import_jsonl.py samples/log_schema_samples.jsonl --dry-run
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services.importer import import_records, load_jsonl
from app.services.normalize import normalize_log_record


def main() -> int:
    parser = argparse.ArgumentParser(description="Import a Clara WhatsApp JSONL log into MongoDB")
    parser.add_argument("path", help="Path to a JSONL file in the agent log format")
    parser.add_argument("--dry-run", action="store_true", help="Parse and report without writing")
    args = parser.parse_args()

    records, parse_errors = load_jsonl(args.path)
    if args.dry_run:
        parsed = 0
        skipped = 0
        for record in records:
            message = normalize_log_record(record, source="import")
            if message is None:
                skipped += 1
            else:
                parsed += 1
        summary = {
            "dry_run": True,
            "parsed": parsed,
            "skipped": skipped,
            "parse_errors": parse_errors,
        }
        print(json.dumps(summary, indent=2))
        return 0 if not parse_errors and skipped == 0 else 1

    result = import_records(records, source="import")
    result["parse_errors"] = parse_errors
    print(json.dumps(result, indent=2))
    return 0 if result["errors"] == 0 and not parse_errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
