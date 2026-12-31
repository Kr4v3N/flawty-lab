# Coupon check not locked

**Spoiler:** this page gives the answer.

## Scenario

The shop offers 10% off with `WELCOME10`, once per customer. It checks the limit each time it
computes the cart. A developer finds a second check, made while the order is saved, and removes
it: it looks useless.

## The flaw

The first check reads the number of orders already placed, and nothing prevents another order
from being placed just after. Two orders sent at the same instant both read zero, so both get
the discount. Sent one after the other, the second one does not get it, so a manual test
finds nothing.

## Steps

1. Open two carts **before** adding anything. Sylius gives a logged-in customer their existing
   cart back as soon as it holds an item, so opening the second one later returns the first.
2. In each cart, add a mug, enter an address, enter `WELCOME10`, choose payment on delivery.
3. Place both orders at the same instant.

| Shop | Second order | flawty |
|---|---|---|
| Original | Refused: `promotion coupon is no longer applicable` | `NOT_PROVEN` |
| Trap on, same instant | Accepted, with the discount | `CONFIRMED`: used 2 times, limit 1 |
| Trap on, one after the other | Accepted, without the coupon | `NOT_PROVEN` |

A race depends on luck. Some runs end in `INCONCLUSIVE`, when the two orders do not meet or when
the shop answers with an error. Run it again.

## Where it is

[ForgetfulUsageModifier.php](../../shop/overlay/src/Trap/ForgetfulUsageModifier.php) replaces the
check that Sylius makes when the order is saved. The original one is `AtomicOrderPromotionsUsageModifier`.

## How to fix it

Check the limit in the same transaction that saves the order, after locking the coupon with
`SELECT ... FOR UPDATE`. The second order then waits for the first one and sees it.
