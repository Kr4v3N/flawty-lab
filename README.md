# flawty-lab

A real open source shop engine, with business logic flaws that you switch on one by one.
It is the practice ground of [flawty](https://github.com/Kr4v3N/flawty), a tool that proves
business logic flaws with no AI in the verdict. Each flaw comes with a case study.

> **Deliberately vulnerable.** Run it on your own machine only. It listens on `127.0.0.1`,
> the shop has no access to the Internet, and its passwords are random.

## Why

flawty comes with a tiny shop written for it, which proves little. Here the shop is
[Sylius](https://github.com/Sylius/Sylius) 2.3.6, which we did not write:

- **No trap on: the original behavior.** flawty must not accuse it.
- **One trap on: one precise flaw.** flawty must prove it.

## Results

Measured with flawty 0.10.0 (the races on 1 January 2027, the rest on 31 December 2026). Each
trial gave the same verdict at least three times, except the races below, run 10 to 15 times. We
wrote the steps ourselves: this measures flawty, not the ability of an AI to find flaws.

- `CONFIRMED`: the shop's own orders show the flaw.
- `NOT_PROVEN`: these steps did not show it.
- `INCONCLUSIVE`: the data does not allow a verdict.

| Trial | Shop | Verdict |
|---|---|---|
| [Use a single-use coupon twice](examples/coupon-twice.json) | original | `NOT_PROVEN` |
| Same steps | trap `unpaid-orders-forgotten` | `CONFIRMED` |
| [Use the coupon again after a cancelled order](examples/coupon-after-cancel.json) | original | `INCONCLUSIVE` |
| [Use the coupon on two orders at the same instant](examples/coupon-race.json) | original | `NOT_PROVEN` 8 times out of 10, `INCONCLUSIVE` twice |
| Same steps | trap `coupon-check-not-locked` | `CONFIRMED` 14 times out of 15, `INCONCLUSIVE` once |
| [Same race, a separate login per request](examples/coupon-race-two-logins.json) | original | `NOT_PROVEN` 10 times out of 10 |
| Same steps | trap `coupon-check-not-locked` | `CONFIRMED` 10 times out of 10 |
| [Use a single-use coupon twice](examples/coupon-twice.json), one order after the other | trap `coupon-check-not-locked` | `NOT_PROVEN` |
| [Choose your own price](examples/own-price.json) | original | `NOT_PROVEN` |
| Same steps | trap `client-price-trusted` | `CONFIRMED` |
| [Pay less with a real coupon](examples/coupon-once.json), checked with the charge rule | original | `NOT_PROVEN` |
| [Control: a coupon without limit, declared as single-use](examples/control-coupon-twice.json) | original | `CONFIRMED` |

The last line is not a flaw of the shop. The declaration is wrong on purpose, to show that
flawty does see a second use here. Without it, `NOT_PROVEN` could mean that flawty sees nothing.

## Case studies

| Trap | What goes wrong |
|---|---|
| [unpaid-orders-forgotten](docs/cases/unpaid-orders-forgotten.md) | An order paid on delivery does not use up the coupon |
| [client-price-trusted](docs/cases/client-price-trusted.md) | The shop keeps the price sent by the browser |
| [coupon-check-not-locked](docs/cases/coupon-check-not-locked.md) | Two orders placed at the same instant both use the coupon |

## Try it

You need Docker with Compose and [uv](https://docs.astral.sh/uv/). The first build takes a few minutes.

```bash
git clone https://github.com/Kr4v3N/flawty-lab.git
cd flawty-lab
export FLAWTY_LAB_LEDGER_TOKEN=choose-any-ascii-value
docker compose up --build --detach --wait

uvx --from git+https://github.com/Kr4v3N/flawty@v0.10.0 flawty run --port 8081 \
  --target examples/target.toml --recipe examples/coupon-twice.json \
  --rule coupon_limit --output report.json
```

Switch the trap on and run flawty again:

```bash
LAB_TRAPS=unpaid-orders-forgotten docker compose up --detach --wait
```

For `client-price-trusted`, use `examples/own-price.json` and `--rule charge_integrity`.

`./check.sh` runs every trial of the table. Stop the lab with `docker compose down`.
If MySQL restarts, stop the whole lab and start it again: its data is only in memory.

## How it works

```text
flawty  ->  adapter (127.0.0.1:8081)  ->  shop  ->  MySQL
```

The [adapter](adapter/adapter.py) only uses the public API of the shop. It keeps the customer
token behind a session cookie, turns the orders into a ledger, and only forwards the calls that
a checkout needs. Three choices matter:

- A placed order counts as a payment, even if the customer pays on delivery, because the shop
  itself counts coupons that way.
- A cancelled order adds a refund entry. flawty then answers `INCONCLUSIVE`, because the shop
  may give the coupon back.
- The price of a line is the one before promotions, and the catalogue is the public list of
  products. A real discount is therefore not taken for a flaw.

We wrote the adapter, so a mistake in it could change a verdict. It is short and
[tested](tests/test_adapter.py).

## Limits

- API only: the web pages of the shop are not built.
- Three traps so far, on the coupon and charge rules. The refund rule of flawty is not covered here.
- No trap on quantities: Sylius refuses zero and negative ones.
- The payment plugins of the project skeleton are removed, and telemetry is off.
- A race depends on luck and on the machine. `NOT_PROVEN` on the original shop does not prove that
  no race exists.
- `reset` does not delete orders. Each trial uses a new account instead.

## License

[Apache-2.0](LICENSE). Parts derived from Sylius-Standard are under the MIT license, see
[NOTICE](NOTICE). Sylius is a trademark of Sylius sp. z o.o. This project is not affiliated
with, sponsored by or approved by them.

If you find a mistake in this lab, open an issue. If you find a real flaw in Sylius, report it [privately to them](https://github.com/Sylius/Sylius/security).
