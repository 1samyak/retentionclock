"""Local JSON CLI; no payload echoed on error."""
import argparse
import json
import sys
from .core import evaluate

MAX_BYTES = 4_000_000


def unique_object(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("duplicate key")
        result[k] = v
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description="Offline retention dry-run (never deletes)")
    parser.add_argument("snapshot")
    args = parser.parse_args(argv)
    try:
        with open(args.snapshot, "rb") as source:
            data = source.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError("input too large")
        snapshot = json.loads(data, object_pairs_hook=unique_object)
        result = evaluate(snapshot)
    except (OSError, ValueError, RecursionError, UnicodeError):
        print("retentionclock: invalid or unavailable snapshot", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0
