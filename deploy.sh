#!/bin/bash
# Quick server deploy — starts the orchestrator with all scripts running concurrently
# Usage: ./deploy.sh [loop]

set -e
cd "$(dirname "$0")"

# Activate venv
source env/bin/activate

if [ "$1" = "loop" ]; then
    echo "📡 Starting orchestrator in LOOP mode (repeats every 4h)"
    python -m scripts.orchestrate --loop
else
    echo "📡 Starting orchestrator (one-shot)"
    python -m scripts.orchestrate
fi
