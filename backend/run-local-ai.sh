#!/bin/sh
# Run from any directory. Local-only inference, independent of .env cloud settings.
set -eu
cd "$(dirname "$0")"
export GEMINI_API_KEY='' GROQ_API_KEY='' OLLAMA_ENABLED=true AI_PROVIDER=ollama
export OLLAMA_HOST=127.0.0.1:11435 OLLAMA_BASE_URL=http://127.0.0.1:11435
export OLLAMA_MODEL=llama3.2:3b OLLAMA_NO_CLOUD=1 OLLAMA_CONTEXT_LENGTH=4096
case "${1:-}" in
  serve|pull)
    cd var/ollama
    export HOME="$PWD" OLLAMA_MODELS="$PWD/models"
    if [ "$1" = pull ]; then exec ./ollama pull "$OLLAMA_MODEL"; fi
    exec ./ollama serve ;;
  api) exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 ;;
  worker) exec .venv/bin/python -m ai.worker --no-mock-executions ;;
  *) echo "Usage: sh run-local-ai.sh serve|pull|api|worker" >&2; exit 2 ;;
esac
