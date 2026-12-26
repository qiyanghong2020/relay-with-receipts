#!/bin/sh
set -eu
base=$(CDPATH='' cd "$(dirname "$0")/.." && pwd)
demo=$(mktemp -d)
cd "$demo"
echo "Demo directory: $demo"
relay() { python3 "$base/relay.py" "$@"; }
relay init "$base/examples/brief.json"
for task in draft audit; do
    relay run "$task" --worker "fixture-$task" -- python3 "$base/examples/offline.py"
    run=$(relay status | awk -v id="$task" '$1==id {print $6}')
    sha=$(relay status | awk -v id="$task" '$1==id {print $7}')
    cat ".relay/$run/output.txt"
    # Scripted acceptance applies to these offline fixtures only.
    relay accept "$task" "$sha" --note "offline tutorial fixture"
done
relay status --board
echo "Board: $demo/.relay/board.html"
