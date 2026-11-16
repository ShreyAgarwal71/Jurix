#!/bin/sh
# The monthly corpus refresh (T-132), for a crontab entry such as
#     0 8 1 * * /path/to/Jurix/02_backend/refresh_monthly.sh
# It runs `python -m app.ingestion.refresh` with any arguments given to this script, so a
# small run can be tried by hand first:  ./refresh_monthly.sh --source uscode --titles 1 4
# Everything the command prints goes to data/refresh-logs/refresh-<UTC date and time>.log, and
# the script exits with the command's own status (0, 1 or 2; see the README).

# Stop at the first failing line, and treat an unset variable as an error.
set -eu

# cron starts in the home folder; the command must run from 02_backend, this script's folder.
cd "$(dirname "$0")"

# cron's PATH is only /usr/bin:/bin, and uv is installed under ~/.local/bin.
PATH="$HOME/.local/bin:$PATH"
export PATH

LOG_DIR="data/refresh-logs"
mkdir -p "$LOG_DIR"
LOG_FILE="$LOG_DIR/refresh-$(date -u +%Y-%m-%dT%H%M%SZ).log"

# exec replaces this shell with the command, so the exit status is the command's.
# --frozen: use the locked dependencies as they are, never update uv.lock on its own.
exec uv run --frozen python -m app.ingestion.refresh "$@" >"$LOG_FILE" 2>&1
