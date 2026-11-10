#!/bin/sh
set -eu

# Run from the project directory, even when launched from elsewhere.
cd "$(dirname "$0")"

.venv/bin/python scraper.py

printf '\nStarting server at http://localhost:8000 (Ctrl+C to stop)\n'
exec .venv/bin/python -m http.server 8000
