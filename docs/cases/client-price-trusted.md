# Client price trusted

**Spoiler:** this page gives the answer.

## Scenario

The shop starts to sell engraved mugs. The product page computes the price with the engraving
and sends it with the item. A developer stores that price on the order line.

## The flaw

The server never computes the price itself. Anyone can edit the request before it leaves the
browser and choose what to pay. The order is valid and the payment matches its total, so nothing
looks wrong.

Sylius would normally replace the price with the one of the catalogue. The developer turned this
off with `setImmutable(true)`, a normal Sylius feature for lines that have a special price.

## Steps

1. Create a cart, add a mug with `"unitPrice": 100`, which means 1 €.
2. Enter an address, choose payment on delivery, place the order.

| Shop | Price of the line | flawty |
|---|---|---|
| Original | The catalogue price: `unitPrice` is ignored | `NOT_PROVEN` |
| Trap on | 1 € | `CONFIRMED`: charged 100, owed the catalogue price |

The catalogue price changes each time the lab starts. flawty reads it from the public list of
products, apart from the order.

A real discount must not be accused. With the coupon `WELCOME10`, the customer pays 10% less and
flawty answers `NOT_PROVEN`, because Sylius keeps the price before discount on the line.

## Where it is

[TrustingOrderModifier.php](../../shop/overlay/src/Trap/TrustingOrderModifier.php): reads the
price from the request and keeps it.

## How to fix it

- Never read a price from the request. Send the choice of the customer, such as the engraving,
  and compute the price on the server.
- Use `setImmutable(true)` only with a price that the server computed.
