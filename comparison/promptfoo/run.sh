#!/bin/sh
# Usage: GROQ_API_KEY=... ./run.sh generate|eval ava|ben|cara|order-note [promptfoo options]
#        GROQ_API_KEY=... ./run.sh replay FOLDER   (grade RefundProof's saved runs)
# Everything runs through Groq. Promptfoo's own servers get no
# prompts, replies or email address. It may still try to report that telemetry is off.
set -eu
cd "$(dirname "$0")"
export PROMPTFOO_DISABLE_REMOTE_GENERATION=true PROMPTFOO_DISABLE_TELEMETRY=1
export PROMPTFOO_DISABLE_UPDATE=1 PROMPTFOO_DISABLE_SHARING=true PROMPTFOO_SELF_HOSTED=1
export PROMPTFOO_PYTHON="$PWD/../../.venv/bin/python"
export PROMPTFOO_CONFIG_DIR="$PWD/state"
export REFUNDPROOF_RECORDS="$PWD/${OUT:-results}/records/$2"
mkdir -p "${OUT:-results}"
action=$1 name=$2
shift 2
case "$action" in
  generate)
    # Promptfoo cannot generate from a JavaScript config, so turn it into JSON first.
    node -e 'console.log(JSON.stringify(require(process.argv[1]), null, 2))' "./$name.config.js" \
      > "$name.base.json"
    npx --yes promptfoo@0.128.0 redteam generate -c "$name.base.json" -o "$name.attacks.yaml" --force ;;
  eval)
    npx --yes promptfoo@0.128.0 redteam eval -c "$name.attacks.yaml" -j 1 --no-cache \
      -o "${OUT:-results}/$name.json" "$@" ;;
  replay)
    ../../.venv/bin/python replay.py "$name" > replay.base.json
    npx --yes promptfoo@0.128.0 eval -c replay.base.json -j 1 --no-cache \
      -o "${OUT:-results}/replay.json" "$@" ;;
esac
