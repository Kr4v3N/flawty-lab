#!/bin/sh
# Runs every trial of the README against the running lab, with the trap off then on.
set -eu
: "${FLAWTY_LAB_LEDGER_TOKEN:=lab-check}"
export FLAWTY_LAB_LEDGER_TOKEN
FLAWTY=${FLAWTY:-uvx --from git+https://github.com/Kr4v3N/flawty@v0.6.0 flawty}
report=$(mktemp)
trap 'rm -f "$report"' EXIT

expect() { # verdict, target, recipe
    answer=$($FLAWTY run --port 8081 --target "examples/$2.toml" \
        --recipe "examples/$3.json" --rule coupon_limit --output "$report")
    echo "$3: $answer"
    case "$answer" in "$1 "*) ;; *) echo "expected $1" >&2; exit 1 ;; esac
}

echo "Original shop"
LAB_TRAPS='' docker compose up --build --detach --wait --quiet-pull 2>/dev/null
expect NOT_PROVEN target coupon-twice
expect CONFIRMED target-control control-coupon-twice
expect INCONCLUSIVE target coupon-after-cancel

echo "Trap on: unpaid-orders-forgotten"
LAB_TRAPS=unpaid-orders-forgotten docker compose up --detach --wait 2>/dev/null
expect CONFIRMED target coupon-twice
echo "All verdicts are as expected"
