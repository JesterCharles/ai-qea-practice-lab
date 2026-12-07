# Quality gate on GitLab CI

`.gitlab-ci.yml` runs `evals/gate/run_gate.sh` on every merge request: the golden set three times with the mock model
(no key, no cost), then `evals gate`. Exit code 4 fails the job. It is the same script the GitHub workflow calls.

1. Push your fork to a GitLab project (**New project → Import project → Repository by URL**, or add a `gitlab`
   remote and push).
2. The job uses Docker-in-Docker (`docker:27` with the `docker:27-dind` service). GitLab.com shared runners allow it.
   On a self-managed runner, the runner needs `privileged = true` in its `config.toml`.
3. Open a merge request. The **quality-gate** job runs in the pipeline; you can also start it from
   **Build → Pipelines → Run pipeline**.
4. Make it blocking: **Settings → Merge requests → Merge checks**, tick **Pipelines must succeed**.
5. Accept a baseline: run `docker compose run --rm evals golden-run --repeat 3 --out evals/gate/baseline.json` on the
   build you accept and commit it; the gate then also fails on regressions against it.
6. Results: `candidate.json` and `gate.json` are kept as job artifacts (the job page, **Browse**).

The course's own gate (Week 11 Day 2) runs in GitLab and extends the Week 9 pipeline; this file is the lab's version
of that idea, cut down to the gate.
