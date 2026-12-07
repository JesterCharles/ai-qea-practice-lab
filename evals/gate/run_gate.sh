#!/bin/sh
# The whole quality gate in one CI-neutral script (T10). GitHub Actions and GitLab CI both just call it.
#   sh evals/gate/run_gate.sh            # 3 repeats, mock model
#   REPEAT=1 sh evals/gate/run_gate.sh
# Exit code: 0 gate passed, 4 gate failed, anything else = the run itself broke.
set -eu
REPEAT=${REPEAT:-3}
[ -f .env ] || { cp .env.example .env; sed -i.bak 's/^LLM_PROVIDER=.*/LLM_PROVIDER=mock/' .env && rm -f .env.bak; }
docker compose run --rm evals golden-run --repeat "$REPEAT" --out evals/out/candidate.json
if [ -f evals/gate/baseline.json ]; then
  docker compose run --rm evals gate --golden evals/out/candidate.json --baseline evals/gate/baseline.json
else
  docker compose run --rm evals gate --golden evals/out/candidate.json
fi
