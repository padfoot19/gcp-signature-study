#!/bin/bash
# The whole chain from the command line on made-up daily files: try_all.sh <python> <registry page> <made-up files> <events.json> <cleaned made-up archive> <new folder>
set -euo pipefail
py=$1; reg=$2; raw=$3; ev=$4; arc=$5; out=$6
here=$(cd "$(dirname "$0")" && pwd); cfg=$here/../../configs
mkdir "$out"
cd "$here"
"$py" second_program.py --registry "$reg" --overrides "$cfg/event_window_overrides.json" --error-list "$cfg/rotten_eggs_source.txt" --raw "$raw" --events "$ev" --out "$out/second.json" --processes 2
PYTHONPATH="$here/../../src" "$py" archive_sums.py --archive "$arc" --registry "$reg" --events "$ev" --out "$out/archive_sums.json"
"$py" readings.py --registry "$reg" --overrides "$cfg/event_window_overrides.json" --error-list "$cfg/rotten_eggs_source.txt" --list-arm "$cfg/rotten_eggs_prose_arm.json" --list-json "$cfg/rotten_eggs.json" --raw "$raw" --events "$ev" --out "$out/readings.json" --processes 2
# First values are the second program's own Z to three decimals, so every event must match as registered.
"$py" - "$out" <<'P'
import json, sys
t = sys.argv[1] + "/"
z = {e["event"]: e["z"] for e in json.load(open(t + "second.json"))["events"]}
json.dump({"result": {"reproduction": {"pipeline": {"compared": [{"event_id": i, "pipeline_z": v} for i, v in z.items()]}}}}, open(t + "verdict.json", "w"))
v = lambda x: [{"z": round(x, 3), "low": round(x, 3) - 0.0005, "high": round(x, 3) + 0.0005, "from": "z"}]
json.dump({"events": {i: {"values": v(x), "df": [], "eggs": {"text": "9", "low": 9, "high": 9}, "why_none": None} for i, x in z.items()}}, open(t + "first.json", "w"))
P
"$py" decide.py --verdict "$out/verdict.json" --first "$out/first.json" --first-sha256 "$(sha256sum "$out/first.json" | cut -c1-64)" --readings "$out/readings.json" --second "$out/second.json" --archive-sums "$out/archive_sums.json" --out "$out/record.json" > "$out/said.txt"
"$py" -c 'import json,sys; r=json.load(open(sys.argv[1])); assert not r["test_1"]["differ"] and all(e["matched"]=="as registered" for e in r["events"].values()); print(len(r["events"]), "events: every sum, count and Z equal, every event matches")' "$out/record.json"
