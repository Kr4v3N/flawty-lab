<?php

declare(strict_types=1);

namespace App\Trap;

use Sylius\Component\Core\Model\OrderInterface;
use Sylius\Component\Core\Promotion\Modifier\OrderPromotionsUsageModifier;
use Sylius\Component\Core\Promotion\Modifier\OrderPromotionsUsageModifierInterface;
use Symfony\Component\DependencyInjection\Attribute\AsDecorator;

/** Sylius checks the limit again when the order is placed. The flaw drops this second check. */
#[AsDecorator('sylius.modifier.promotion.order_usage', priority: -100)]
final class ForgetfulUsageModifier implements OrderPromotionsUsageModifierInterface
{
    public function __construct(private readonly OrderPromotionsUsageModifierInterface $inner)
    {
    }

    public function increment(OrderInterface $order): void
    {
        $this->modifier()->increment($order);
    }

    public function decrement(OrderInterface $order): void
    {
        $this->modifier()->decrement($order);
    }

    private function modifier(): OrderPromotionsUsageModifierInterface
    {
        return Traps::isOn(Traps::UNPAID_ORDERS_FORGOTTEN) ? new OrderPromotionsUsageModifier() : $this->inner;
    }
}
