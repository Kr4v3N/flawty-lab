#!/bin/sh
set -e
# Left by an earlier start of the same container: the shop is not ready yet.
rm -f /tmp/ready
for trap_name in $(echo "$LAB_TRAPS" | tr ',' ' '); do
    case "$trap_name" in
        unpaid-orders-forgotten | client-price-trusted | coupon-check-not-locked) echo "Trap on: $trap_name" ;;
        *) echo "Unknown trap: $trap_name" >&2; exit 1 ;;
    esac
done
# Both passwords are random and new at each start, so no one can know them in advance.
DATABASE_URL="mysql://root:$(cat /run/lab-database/password)@mysql/lab?serverVersion=8.4.0&charset=utf8mb4"
LAB_ADMIN_PASSWORD=$(php -r 'echo bin2hex(random_bytes(16));')
export DATABASE_URL LAB_ADMIN_PASSWORD
printf %s "$LAB_ADMIN_PASSWORD" > /run/lab-admin/password
bin/console doctrine:database:create --if-not-exists --no-interaction
bin/console doctrine:migrations:migrate --no-interaction --quiet
bin/console sylius:fixtures:load lab --no-interaction
# The first request is slow. Do it before the shop is declared ready.
(sleep 1; wget -q -O /dev/null http://127.0.0.1:8000/api/v2/shop/products/MUG; touch /tmp/ready) &
exec php -S 0.0.0.0:8000 -t public public/index.php
