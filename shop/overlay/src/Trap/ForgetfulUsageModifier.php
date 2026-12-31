<?php

declare(strict_types=1);

namespace App\Trap;

use Sylius\Component\Core\Model\OrderInterface;
use Sylius\Component\Core\Promotion\Modifier\OrderPromotionsUsageModifier;
use Sylius\Component\Core\Promotion\Modifier\OrderPromotionsUsageModifierInterface;
use Symfony\Component\DependencyInjection\Attribute\AsDecorator;

/** Sylius locks the coupon and checks its limit again when the order is saved. The flaw drops this check. */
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
        $withoutCheck = Traps::isOn(Traps::UNPAID_ORDERS_FORGOTTEN) || Traps::isOn(Traps::COUPON_CHECK_NOT_LOCKED);

        return $withoutCheck ? new OrderPromotionsUsageModifier() : $this->inner;
    }
}
