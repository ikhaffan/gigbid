.PHONY: dev test eval seed lint report e2e smoke
dev: ; python -m scripts.dev
seed: ; python -m data.generate
test: ; pytest -q
e2e: ; cd apps/web && npm run build && npx playwright test
lint: ; ruff check .
smoke: ; python -m evals.runners.decision_eval --smoke
eval: ; python -m evals.runners.rag_eval 20 && python -m evals.runners.decision_eval 12 && python -m evals.runners.experiment 10 && python -m evals.runners.safety_eval && python -m scripts.report
report: ; python -m scripts.report
