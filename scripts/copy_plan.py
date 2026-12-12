#!/usr/bin/env python3
"""
Copy a coached athlete's week plan to another athlete who trains the same sessions.

    python3 scripts/copy_plan.py alima ilya

Reads athletes/<src>/data/plan_events.json, writes athletes/<dst>/data/plan_events.json.
Push afterwards with: python3 scripts/push_plan.py --athlete <dst> [--dry-run]
"""

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def athlete_dir(name):
    return REPO_ROOT / "athletes" / name


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: copy_plan.py <src> <dst>")
    src, dst = sys.argv[1], sys.argv[2]

    src_cfg = json.loads((athlete_dir(src) / "athlete.json").read_text())
    dst_cfg = json.loads((athlete_dir(dst) / "athlete.json").read_text())
    events = json.loads((athlete_dir(src) / "data" / "plan_events.json").read_text())

    # Steps use zone targets ("Z2 HR"), which Intervals resolves against each athlete's own zones.
    # Only the prose carries an absolute cap ("пульс до 156", "верх Z2 156", "156 (Z2)"), so swap the source's Z2 ceiling
    # for the target's. Both values live in athlete.json and must be refreshed after a threshold test.
    src_cap, dst_cap = src_cfg.get("z2_max_hr"), dst_cfg.get("z2_max_hr")
    if not src_cap or not dst_cap:
        sys.exit("z2_max_hr is missing in athlete.json of src or dst")

    src_prefix, dst_prefix = f"claude-plan-{src}-", f"claude-plan-{dst}-"
    for e in events:
        # A distinct external_id keeps push_plan's upsert and --clear scoped to the target's calendar.
        if not e["external_id"].startswith(src_prefix):
            sys.exit(f"unexpected external_id: {e['external_id']}")
        e["external_id"] = dst_prefix + e["external_id"][len(src_prefix):]
        for pattern in ("до {}", "Z2 {}", "{} (Z2"):
            e["description"] = e["description"].replace(pattern.format(src_cap), pattern.format(dst_cap))

    out = athlete_dir(dst) / "data" / "plan_events.json"
    out.write_text(json.dumps(events, ensure_ascii=False, indent=1) + "\n")
    # A number that is neither cap (a stale one) is not swapped; check_text.py flags it.
    print(f"✅ {len(events)} events: {src} → {dst} (Z2 cap {src_cap} → {dst_cap}) → {out.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
