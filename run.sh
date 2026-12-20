#!/usr/bin/env bash
# Start Intern Radar. First run does an initial sync, then serves + keeps syncing.
set -euo pipefail
cd "$(dirname "$0")"

if ! python3 -c "import flask, requests, bs4, dotenv, pypdf, docx" >/dev/null 2>&1; then
  echo "Installing Python dependencies…"
  python3 -m pip install -q -r requirements.txt
fi

if [ ! -f data/radar.db ]; then
  echo "First run — pulling live Summer 2027 roles, scoring them with the LLM, and fetching postings…"
  python3 -m radar.pipeline --reason initial
fi

exec python3 app.py
