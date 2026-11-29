#!/usr/bin/env bash
# On-demand Intervals.icu snapshot for a coached athlete: ./scripts/sync_athlete.sh alima [--days 14]
# Uses the coach's key from .sync_config.json and the athlete id from athletes/<name>/athlete.json.
# All output (latest, history, intervals, ftp_history) goes to athletes/<name>/data/; data/ is never touched.
set -euo pipefail
name="${1:?usage: sync_athlete.sh <name> [sync.py args]}"; shift
root="$(cd "$(dirname "$0")/.." && pwd)"
dir="$root/athletes/$name"
id="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("athlete_id") or "")' "$dir/athlete.json")"
if [ -z "$id" ]; then echo "athlete_id is empty in $dir/athlete.json"; exit 1; fi
mkdir -p "$dir/data"
SYNC_DATA_DIR="$dir/data" python3 "$root/scripts/sync.py" --athlete-id "$id" --output "$dir/data/latest.json" "$@"
