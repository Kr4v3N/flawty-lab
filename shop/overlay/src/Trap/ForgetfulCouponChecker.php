<?php

declare(strict_types=1);

namespace App\Trap;

use Doctrine\ORM\EntityManagerInterface;
use Sylius\Component\Core\Model\OrderInterface;
use Sylius\Component\Core\Model\PromotionCouponInterface as CoreCouponInterface;
use Sylius\Component\Core\OrderPaymentStates;
use Sylius\Component\Promotion\Checker\Eligibility\PromotionCouponEligibilityCheckerInterface;
use Sylius\Component\Promotion\Model\PromotionCouponInterface;
use Sylius\Component\Promotion\Model\PromotionSubjectInterface;
use Symfony\Component\DependencyInjection\Attribute\AsDecorator;

/** The flaw: only paid orders count, so an order paid on delivery does not use the coupon. */
#[AsDecorator('sylius.checker.promotion.promotion_coupon_per_customer_usage_limit_eligibility')]
final class ForgetfulCouponChecker implements PromotionCouponEligibilityCheckerInterface
{
    public function __construct(
        private readonly PromotionCouponEligibilityCheckerInterface $inner,
        private readonly EntityManagerInterface $entityManager,
    ) {
    }

    public function isEligible(PromotionSubjectInterface $promotionSubject, PromotionCouponInterface $promotionCoupon): bool
    {
        if (
            !Traps::isOn(Traps::UNPAID_ORDERS_FORGOTTEN) ||
            !$promotionSubject instanceof OrderInterface ||
            !$promotionCoupon instanceof CoreCouponInterface ||
            null === $promotionCoupon->getPerCustomerUsageLimit()
        ) {
            return $this->inner->isEligible($promotionSubject, $promotionCoupon);
        }

        $paid = $this->entityManager->getRepository($promotionSubject::class)->count([
            'customer' => $promotionSubject->getCustomer(),
            'promotionCoupon' => $promotionCoupon,
            'paymentState' => OrderPaymentStates::STATE_PAID,
        ]);

        return $paid < $promotionCoupon->getPerCustomerUsageLimit();
    }
}
