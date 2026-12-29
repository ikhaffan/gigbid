# Extension X2: proposal experiments
Turn on "Test two writing strategies" in Settings. Jobs are split by a hash of their id, and Analytics compares reply rates.
`python -m evals.runners.experiment` runs both strategies on the same jobs with the same hidden random draw and applies McNemar's exact test. Result: [REPORT.md](REPORT.md), section 7.
