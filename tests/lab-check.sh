#!/bin/bash
# Local acceptance, no production and no image downloads. The Docker image must already exist.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd -P)"
CORE='ghcr.io/home-assistant/home-assistant@sha256:c3df3045f5b54ba0d889fe0f584284fb0c0feb249e2cfd93c1908e831d6cbfea'
cd "$ROOT"
printf 'Candidate: '; git rev-parse HEAD
printf 'Core image: '; docker image inspect "$CORE" --format '{{.Id}} {{json .RepoDigests}}'
docker run --pull=never --rm --network none --cap-drop ALL --security-opt no-new-privileges -e PYTHONDONTWRITEBYTECODE=1 -e COVERAGE_FILE=/tmp/.coverage -v "$ROOT:/candidate:ro" -w /candidate --entrypoint sh "$CORE" -c 'set -e; python -c "import importlib.metadata as m; print(\"pyotp\",m.version(\"pyotp\"));print(\"coverage\",m.version(\"coverage\"))"; python -m tests.check_native_i18n; python -m coverage run --branch --source=custom_components.vz_fritz_sms -m tests.acceptance_unittest; for s in tests/check_*_runtime.py; do n=$(basename "$s" .py); python -m coverage run -a --branch --source=custom_components.vz_fritz_sms -m "tests.$n"; done; python -m tests.check_sms_q01_mutations; python -m coverage report --fail-under=100; python -m coverage json -o /tmp/cov.json; python -c "import json; d=json.load(open(\"/tmp/cov.json\")); t=d[\"totals\"]; print(t); assert t[\"excluded_lines\"]==t[\"missing_lines\"]==t[\"missing_branches\"]==0, \"Acceptance coverage has exclusions or missing code\""'
cd "$ROOT/tests/browser/coverage"
npm ci --offline --ignore-scripts --no-audit --no-fund
npm test
