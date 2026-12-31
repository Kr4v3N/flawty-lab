<?php

declare(strict_types=1);

namespace App\Trap;

/** The traps named in LAB_TRAPS. Without any, the shop is the original one. */
final class Traps
{
    public const UNPAID_ORDERS_FORGOTTEN = 'unpaid-orders-forgotten';
    public const CLIENT_PRICE_TRUSTED = 'client-price-trusted';
    public const COUPON_CHECK_NOT_LOCKED = 'coupon-check-not-locked';

    public static function isOn(string $trap): bool
    {
        return in_array($trap, explode(',', (string) getenv('LAB_TRAPS')), true);
    }
}
