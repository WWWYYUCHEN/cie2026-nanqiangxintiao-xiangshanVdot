#!/usr/bin/env bash
set -euo pipefail
: "${ENTRY:?set ENTRY to the clean checkout vdot-r4 namespace}"
: "${REQUEST:?set REQUEST to the main-approved private queue request}"
exec python3 -E -B "$ENTRY/tools/queue_ab.py" --request "$REQUEST" --execute "$@"
