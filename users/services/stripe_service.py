"""Сервисные функции для работы с платежами Stripe.

Все обращения к Stripe собраны здесь: продукт -> цена -> сессия оплаты,
а также получение данных сессии для проверки статуса. Ошибки Stripe
превращаются в StripeServiceError с текстом, который можно отдать в API.
"""

from decimal import ROUND_HALF_UP, Decimal
from functools import wraps

import stripe
from django.conf import settings

# Тестовый ключ задаётся в .env (STRIPE_SECRET_KEY)
stripe.api_key = settings.STRIPE_SECRET_KEY

# Валюта по умолчанию для цен в Stripe
DEFAULT_CURRENCY = "rub"


class StripeServiceError(Exception):
    """Ошибка обращения к Stripe с сообщением для ответа API."""


def _handle_errors(function):
    """Проверить ключ и перевести ошибки Stripe в StripeServiceError."""

    @wraps(function)
    def wrapper(*args, **kwargs):
        if not stripe.api_key:
            raise StripeServiceError(
                "Ключ Stripe не настроен: заполните STRIPE_SECRET_KEY в .env."
            )
        try:
            return function(*args, **kwargs)
        except stripe.StripeError as error:
            message = getattr(error, "user_message", None) or str(error)
            raise StripeServiceError(message) from error

    return wrapper


def amount_to_stripe(amount) -> int:
    """Перевести сумму в рублях в копейки — в таком виде Stripe её ждёт.

    199.90 -> 19990. Округление до копейки вверх при половине.
    """
    kopecks = Decimal(amount) * 100
    return int(kopecks.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


@_handle_errors
def create_product(name: str, description: str = ""):
    """Создать продукт в Stripe (название и описание курса)."""
    return stripe.Product.create(
        name=name[:250],
        description=description[:1000] or None,
    )


@_handle_errors
def create_price(product_id: str, amount, currency: str = DEFAULT_CURRENCY):
    """Создать цену продукта. amount — Decimal в рублях, в Stripe уйдёт
    в копейках (unit_amount)."""
    return stripe.Price.create(
        product=product_id,
        unit_amount=amount_to_stripe(amount),
        currency=currency,
    )


@_handle_errors
def create_checkout_session(price_id: str, payment_id=None):
    """Создать сессию оплаты Checkout и получить ссылку на оплату.

    price_id — id цены, которую нужно оплатить (обязательно);
    payment_id — id нашего платежа, сохраняется в metadata сессии.
    """
    params = {
        "mode": "payment",
        "line_items": [{"price": price_id, "quantity": 1}],
        "success_url": settings.STRIPE_SUCCESS_URL,
        "cancel_url": settings.STRIPE_CANCEL_URL,
    }
    if payment_id is not None:
        params["client_reference_id"] = str(payment_id)
        params["metadata"] = {"payment_id": str(payment_id)}
    return stripe.checkout.Session.create(**params)


@_handle_errors
def retrieve_session(session_id: str):
    """Получить данные сессии оплаты по её id."""
    return stripe.checkout.Session.retrieve(session_id)


def session_status_to_payment_status(session) -> str:
    """Сопоставить статусы Stripe со статусами нашей модели Payment."""
    if session.payment_status == "paid" or session.status == "complete":
        return "paid"
    if session.status == "expired":
        return "expired"
    return "pending"
