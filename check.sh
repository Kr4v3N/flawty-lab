#!/bin/sh
# Runs every trial of the README against the running lab, with the traps off then on.
set -eu
: "${FLAWTY_LAB_LEDGER_TOKEN:=lab-check}"
export FLAWTY_LAB_LEDGER_TOKEN
FLAWTY=${FLAWTY:-uvx --from git+https://github.com/Kr4v3N/flawty@v0.10.0 flawty}
report=$(mktemp)
trap 'rm -f "$report"' EXIT

expect() { # verdict or verdicts, target, recipe, rule (coupon_limit by default)
    answer=$($FLAWTY run --port 8081 --target "examples/$2.toml" \
        --recipe "examples/$3.json" --rule "${4:-coupon_limit}" --output "$report")
    echo "$3: $answer"
    case " $1 " in *" ${answer%% *} "*) ;; *) echo "expected $1" >&2; exit 1 ;; esac
}

echo "Original shop"
LAB_TRAPS='' docker compose up --build --detach --wait --quiet-pull 2>/dev/null
expect NOT_PROVEN target coupon-twice
expect CONFIRMED target-control control-coupon-twice
expect INCONCLUSIVE target coupon-after-cancel
# The two orders do not always meet: then the second one gets another answer.
expect "NOT_PROVEN INCONCLUSIVE" target coupon-race
# Two logins of the same account: the original shop still holds.
expect "NOT_PROVEN INCONCLUSIVE" target coupon-race-two-logins
expect NOT_PROVEN target own-price charge_integrity
expect NOT_PROVEN target coupon-once charge_integrity

echo "Trap on: unpaid-orders-forgotten"
LAB_TRAPS=unpaid-orders-forgotten docker compose up --detach --wait 2>/dev/null
expect CONFIRMED target coupon-twice

echo "Trap on: client-price-trusted"
LAB_TRAPS=client-price-trusted docker compose up --detach --wait 2>/dev/null
expect CONFIRMED target own-price charge_integrity
echo "Trap on: coupon-check-not-locked"
LAB_TRAPS=coupon-check-not-locked docker compose up --detach --wait 2>/dev/null
expect NOT_PROVEN target coupon-twice
# A race depends on luck: one success in five tries is a proof.
for try in 1 2 3 4 5; do
    expect "CONFIRMED NOT_PROVEN INCONCLUSIVE" target coupon-race
    case "$answer" in "CONFIRMED "*) break ;; esac
done
case "$answer" in "CONFIRMED "*) ;; *) echo "the race never succeeded" >&2; exit 1 ;; esac
# The same race won with a separate login per simultaneous request (flawty 0.10.0).
for try in 1 2 3 4 5; do
    expect "CONFIRMED NOT_PROVEN INCONCLUSIVE" target coupon-race-two-logins
    case "$answer" in "CONFIRMED "*) break ;; esac
done
case "$answer" in "CONFIRMED "*) ;; *) echo "the two-login race never succeeded" >&2; exit 1 ;; esac
echo "All verdicts are as expected"
