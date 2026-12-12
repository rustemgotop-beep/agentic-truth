#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ "${1:-}" == streamlit ]]; then
  exec .venv/bin/python -m streamlit run app.py
fi
if [[ "${1:-}" == docker ]]; then
  exec docker compose up --build
fi
if [[ ! -x .venv/bin/python ]]; then
  "${PYTHON:-python3}" -m venv .venv
fi
python=.venv/bin/python
"$python" -c 'import sys; sys.exit("Нужен Python 3.11 или новее") if sys.version_info < (3,11) else None'
node -e 'const [major, minor] = process.versions.node.split(".").map(Number); if (major<22 || (major===22 && minor<14)) throw Error("Нужен Node.js 22.14 или новее")'
if [[ ! -f .venv/.api-ready || requirements-api.txt -nt .venv/.api-ready ]]; then
  "$python" -m pip install -r requirements-api.txt
  touch .venv/.api-ready
fi
if [[ ! -x frontend/node_modules/.bin/next ]]; then
  npm --prefix frontend ci
fi
exec "$python" scripts/dev.py
