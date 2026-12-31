FROM ghcr.io/sylius/sylius-php:8.3-alpine@sha256:1f301ca7c285bfdffd2d7ad04a6cdabc07a3453f5c9d1c59a94b7ff03f746944

ENV APP_ENV=prod APP_DEBUG=0 PHP_DATE_TIMEZONE=UTC COMPOSER_ALLOW_SUPERUSER=1
WORKDIR /srv/sylius

# Sylius-Standard v2.3.1, the official project skeleton.
ADD https://github.com/Sylius/Sylius-Standard/archive/62d4258e7670a25afb93da4c9bd6ddb7518d7a60.tar.gz /tmp/skeleton.tar.gz
RUN tar -xzf /tmp/skeleton.tar.gz --strip-components=1 && rm /tmp/skeleton.tar.gz

COPY composer.json composer.lock ./
RUN composer install --no-dev --no-scripts --no-interaction --no-progress --prefer-dist \
    && rm -rf /root/.composer

# The payment plugins of the skeleton are not needed here.
RUN rm -f config/packages/sylius_adyen.yaml config/packages/sylius_mollie.yaml \
        config/packages/sylius_paypal.yaml config/packages/sylius_pdf_generation.yaml \
        config/packages/sylius_refund.yaml config/packages/sylius_stripe.yaml \
        config/routes/sylius_adyen.yaml config/routes/sylius_mollie.yaml \
        config/routes/sylius_paypal.yaml config/routes/sylius_refund.yaml \
        config/routes/sylius_stripe.yaml config/routes/js_translation.yaml
COPY overlay/ ./
COPY start.sh /usr/local/bin/start-shop

ENV SYLIUS_TELEMETRY_ENABLED=0 \
    MAILER_DSN=null://null \
    DATABASE_URL="mysql://root@mysql/lab?serverVersion=8.4.0&charset=utf8mb4" \
    PHP_CLI_SERVER_WORKERS=4
RUN bin/console lexik:jwt:generate-keypair --no-interaction \
    && bin/console cache:warmup --no-optional-warmers \
    && chown -R www-data var public/media config/jwt config/encryption

USER www-data
ENTRYPOINT ["sh", "/usr/local/bin/start-shop"]
