#!/bin/sh
set -e
for trap_name in $(echo "$LAB_TRAPS" | tr ',' ' '); do
    case "$trap_name" in
        unpaid-orders-forgotten | client-price-trusted) echo "Trap on: $trap_name" ;;
        *) echo "Unknown trap: $trap_name" >&2; exit 1 ;;
    esac
done
bin/console doctrine:database:create --if-not-exists --no-interaction
bin/console doctrine:migrations:migrate --no-interaction --quiet
bin/console sylius:fixtures:load lab --no-interaction
# The first request is slow. Do it before the shop is declared ready.
(sleep 1; wget -q -O /dev/null http://127.0.0.1:8000/api/v2/shop/products/MUG; touch /tmp/ready) &
exec php -S 0.0.0.0:8000 -t public public/index.php
