# Quality gate on GitHub Actions

`.github/workflows/gate.yml` runs `evals/gate/run_gate.sh` on every pull request: the golden set three times with
the mock model (no key, no cost), then `evals gate`. Exit code 4 fails the job.

1. Push your fork to GitHub. Actions are on by default for forks you own; if not, open the **Actions** tab and enable them.
2. Open a pull request (any change outside `docs/` and `*.md`). The **quality gate** job runs next to the fast checks.
3. Make it blocking: **Settings → Branches → Add branch protection rule** for `main`, tick **Require status checks to
   pass before merging**, and pick **quality gate (mock model, no key)**.
4. Accept a baseline: run `docker compose run --rm evals golden-run --repeat 3 --out evals/gate/baseline.json` on the
   build you accept, commit the file, and from then on the gate also fails on regressions against it.
5. Results: each run uploads `candidate.json` and `gate.json` as the **gate** artifact (bottom of the run's page).

Run the same thing locally first: `sh evals/gate/run_gate.sh`.
