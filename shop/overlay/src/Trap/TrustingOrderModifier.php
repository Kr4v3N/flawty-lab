<?php

declare(strict_types=1);

namespace App\Trap;

use Sylius\Component\Order\Model\OrderInterface;
use Sylius\Component\Order\Model\OrderItemInterface;
use Sylius\Component\Order\Modifier\OrderModifierInterface;
use Symfony\Component\DependencyInjection\Attribute\AsDecorator;
use Symfony\Component\HttpFoundation\RequestStack;

/** The flaw: the price sent by the browser is kept, and Sylius is told not to compute it again. */
#[AsDecorator('sylius.modifier.order')]
final class TrustingOrderModifier implements OrderModifierInterface
{
    public function __construct(
        private readonly OrderModifierInterface $inner,
        private readonly RequestStack $requestStack,
    ) {
    }

    public function addToOrder(OrderInterface $cart, OrderItemInterface $cartItem): void
    {
        $price = Traps::isOn(Traps::CLIENT_PRICE_TRUSTED) ? $this->priceFromBrowser() : null;
        if (null !== $price) {
            $cartItem->setUnitPrice($price);
            $cartItem->setImmutable(true);
        }

        $this->inner->addToOrder($cart, $cartItem);
    }

    public function removeFromOrder(OrderInterface $cart, OrderItemInterface $item): void
    {
        $this->inner->removeFromOrder($cart, $item);
    }

    private function priceFromBrowser(): ?int
    {
        $body = json_decode((string) $this->requestStack->getCurrentRequest()?->getContent(), true);
        $price = is_array($body) ? $body['unitPrice'] ?? null : null;

        return is_int($price) && $price >= 0 ? $price : null;
    }
}
