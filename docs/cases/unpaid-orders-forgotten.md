# Unpaid orders forgotten

**Spoiler:** this page gives the answer.

## Scenario

The shop offers 10% off with `WELCOME10`, once per customer. A developer writes the check:
"count the paid orders of this customer that used the coupon".

## The flaw

With payment on delivery, an order is placed long before it is paid. It is not counted, so the
customer can order again and again with the same coupon. Nothing looks wrong: each order is
valid and each request is allowed.

## Steps

1. Create a cart, add a mug, enter an address.
2. Enter `WELCOME10`, choose payment on delivery, place the order.
3. Do it again with the same account.

| Shop | Second use of the coupon | flawty |
|---|---|---|
| Original | Refused: `Coupon code is invalid` | `NOT_PROVEN` |
| Trap on | Accepted, with the discount | `CONFIRMED`: used 2 times, limit 1 |

## Where it is

- [ForgetfulCouponChecker.php](../../shop/overlay/src/Trap/ForgetfulCouponChecker.php): the wrong count.
- [ForgetfulUsageModifier.php](../../shop/overlay/src/Trap/ForgetfulUsageModifier.php): removes the
  second check that Sylius makes when the order is placed.

## How to fix it

- Count every order that is placed and not cancelled, paid or not.
- Check again when the order is placed, with a database lock. The original Sylius does both.
