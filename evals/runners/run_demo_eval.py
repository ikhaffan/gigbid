"""Kept from the starter kit's layout: runs the quick decision evaluation (same as decision_eval --smoke)."""
import asyncio

from evals.runners.decision_eval import main

if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(10, True)))
