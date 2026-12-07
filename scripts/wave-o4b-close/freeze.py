"""CLI entry point for a new immutable O4B.CLOSE source cut."""

import argparse

from common import QA, freeze

parser = argparse.ArgumentParser()
parser.add_argument("--name", required=True)
args = parser.parse_args()
assert args.name.replace("-", "").isalnum()
result = freeze(QA / "release" / args.name / "freeze.json")
print({"source_files": len(result["source_sha256"]), "head": result["alembic_head"], "freeze": args.name})
