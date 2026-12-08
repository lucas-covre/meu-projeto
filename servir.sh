#!/usr/bin/env bash
# Serve o painel localmente (não publica). Porta padrão 8765.
set -euo pipefail
cd "$(dirname "$0")"
PORT="${1:-8765}"
echo "Painel em http://127.0.0.1:${PORT}/  (Ctrl+C para encerrar)"
exec python3 -m http.server "$PORT" --bind 127.0.0.1
