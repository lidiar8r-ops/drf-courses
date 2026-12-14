"""Тесты пользователей, JWT-авторизации, профилей и платежей."""

import os
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from materials.models import Course, Lesson

from .models import Payment, User
from .tasks import block_inactive_users


# Быстрый хешер только для тестов: ускоряет создание пользователей.
# CELERY_TASK_ALWAYS_EAGER — задачи выполняются синхронно, без Redis.
@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    CELERY_TASK_ALWAYS_EAGER=True,
)
class UsersBaseTestCase(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            email="owner@example.com", password="StrongPass123!"
        )
        self.other = User.objects.create_user(
            email="other@example.com", password="StrongPass123!"
        )
        self.course = Course.objects.create(title="Курс", owner=self.owner)
        self.lesson = Lesson.objects.create(
            course=self.course, owner=self.owner, title="Урок"
        )

    def client_as(self, user=None):
        client = APIClient()
        if user is not None:
            client.force_authenticate(user=user)
        return client


class RegistrationAndJWTTests(UsersBaseTestCase):
    def test_registration_without_auth(self):
        response = APIClient().post(
            "/api/users/",
            {
                "email": "new@example.com",
                "password": "StrongPass123!",
                "first_name": "Иван",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        user = User.objects.get(email="new@example.com")
        self.assertTrue(user.check_password("StrongPass123!"))
        self.assertNotIn("password", response.data)

    def test_duplicate_email_case_insensitive(self):
        response = APIClient().post(
            "/api/users/",
            {"email": "OWNER@example.com", "password": "StrongPass123!"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("email", response.data)

    def test_weak_password_rejected(self):
        response = APIClient().post(
            "/api/users/",
            {"email": "weak@example.com", "password": "123"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("password", response.data)

    def test_token_pair_and_refresh(self):
        client = APIClient()
        response = client.post(
            "/api/token/",
            {"email": "owner@example.com", "password": "StrongPass123!"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)

        refreshed = client.post(
            "/api/token/refresh/",
            {"refresh": response.data["refresh"]},
            format="json",
        )
        self.assertEqual(refreshed.status_code, 200, refreshed.data)
        self.assertIn("access", refreshed.data)

    def test_api_closed_without_token(self):
        response = APIClient().get("/api/courses/")
        self.assertEqual(response.status_code, 401)

    def test_token_gives_access(self):
        client = APIClient()
        tokens = client.post(
            "/api/token/",
            {"email": "owner@example.com", "password": "StrongPass123!"},
            format="json",
        ).data
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        self.assertEqual(client.get("/api/courses/").status_code, 200)


class ProfileTests(UsersBaseTestCase):
    def test_own_profile_is_full(self):
        Payment.objects.create(
            user=self.owner,
            course=self.course,
            payment_date="2026-11-01",
            amount="1000.00",
            payment_method="cash",
        )
        response = self.client_as(self.owner).get(f"/api/users/{self.owner.id}/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("last_name", response.data)
        self.assertIn("payments", response.data)
        self.assertEqual(len(response.data["payments"]), 1)
        self.assertEqual(response.data["payments"][0]["course_title"], "Курс")

    def test_foreign_profile_is_public(self):
        response = self.client_as(self.owner).get(f"/api/users/{self.other.id}/")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("last_name", response.data)
        self.assertNotIn("payments", response.data)

    def test_update_own_profile(self):
        response = self.client_as(self.other).patch(
            f"/api/users/{self.other.id}/", {"city": "Москва"}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.other.refresh_from_db()
        self.assertEqual(self.other.city, "Москва")

    def test_cannot_update_foreign_profile(self):
        response = self.client_as(self.other).patch(
            f"/api/users/{self.owner.id}/", {"city": "Москва"}, format="json"
        )
        self.assertEqual(response.status_code, 403)

    def test_delete_own_profile(self):
        response = self.client_as(self.other).delete(
            f"/api/users/{self.other.id}/"
        )
        self.assertEqual(response.status_code, 204)
        self.assertFalse(User.objects.filter(pk=self.other.id).exists())

    def test_cannot_delete_foreign_profile(self):
        response = self.client_as(self.other).delete(
            f"/api/users/{self.owner.id}/"
        )
        self.assertEqual(response.status_code, 403)

    def test_users_list_requires_auth(self):
        self.assertEqual(APIClient().get("/api/users/").status_code, 401)
        self.assertEqual(
            self.client_as(self.other).get("/api/users/").status_code, 200
        )


class PaymentTests(UsersBaseTestCase):
    def setUp(self):
        super().setUp()
        self.client = self.client_as(self.owner)
        self.course_payment = Payment.objects.create(
            user=self.owner,
            course=self.course,
            payment_date="2026-11-01",
            amount="15000.00",
            payment_method="transfer",
        )
        self.lesson_payment = Payment.objects.create(
            user=self.owner,
            lesson=self.lesson,
            payment_date="2026-11-05",
            amount="3000.00",
            payment_method="cash",
        )

    def test_list_requires_auth(self):
        self.assertEqual(APIClient().get("/api/payments/").status_code, 401)

    def test_create_course_payment(self):
        response = self.client.post(
            "/api/payments/",
            {
                "user": self.owner.id,
                "course": self.course.id,
                "payment_date": "2026-12-01",
                "amount": "12000.00",
                "payment_method": "transfer",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)

    def test_create_lesson_payment(self):
        response = self.client.post(
            "/api/payments/",
            {
                "user": self.owner.id,
                "lesson": self.lesson.id,
                "payment_date": "2026-12-01",
                "amount": "3000.00",
                "payment_method": "cash",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)

    def test_both_targets_rejected(self):
        response = self.client.post(
            "/api/payments/",
            {
                "user": self.owner.id,
                "course": self.course.id,
                "lesson": self.lesson.id,
                "payment_date": "2026-12-01",
                "amount": "3000.00",
                "payment_method": "cash",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_no_target_rejected(self):
        response = self.client.post(
            "/api/payments/",
            {
                "user": self.owner.id,
                "payment_date": "2026-12-01",
                "amount": "3000.00",
                "payment_method": "cash",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_filter_by_course(self):
        response = self.client.get(f"/api/payments/?course={self.course.id}")
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["id"], self.course_payment.id)

    def test_filter_by_lesson(self):
        response = self.client.get(f"/api/payments/?lesson={self.lesson.id}")
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["id"], self.lesson_payment.id)

    def test_filter_by_payment_method(self):
        response = self.client.get("/api/payments/?payment_method=cash")
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["id"], self.lesson_payment.id)

    def test_default_ordering_newest_first(self):
        response = self.client.get("/api/payments/")
        dates = [item["payment_date"] for item in response.data]
        self.assertEqual(dates, ["2026-11-05", "2026-11-01"])

    def test_ordering_by_payment_date_ascending(self):
        response = self.client.get("/api/payments/?ordering=payment_date")
        dates = [item["payment_date"] for item in response.data]
        self.assertEqual(dates, ["2026-11-01", "2026-11-05"])


class StripeServiceTests(TestCase):
    """Сервисные функции Stripe (сам SDK замокан)."""

    def setUp(self):
        from unittest.mock import patch

        from users.services import stripe_service

        # Тестовый ключ, чтобы сервис не считал Stripe ненастроенным
        patcher = patch.object(stripe_service.stripe, "api_key", "sk_test_dummy")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_amount_to_stripe(self):
        from users.services.stripe_service import amount_to_stripe

        self.assertEqual(amount_to_stripe("199.90"), 19990)
        self.assertEqual(amount_to_stripe("0.01"), 1)
        self.assertEqual(amount_to_stripe(15000), 1500000)
        self.assertEqual(amount_to_stripe("0.005"), 1)  # округление до копейки

    def test_create_product_passes_name_and_description(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        from users.services import stripe_service

        with patch(
            "stripe.Product.create",
            return_value=SimpleNamespace(id="prod_1"),
        ) as create_mock:
            product = stripe_service.create_product("Курс", "Описание")
        self.assertEqual(product.id, "prod_1")
        create_mock.assert_called_once_with(name="Курс", description="Описание")

    def test_create_price_converts_to_kopecks(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        from users.services import stripe_service

        with patch(
            "stripe.Price.create",
            return_value=SimpleNamespace(id="price_1"),
        ) as create_mock:
            stripe_service.create_price("prod_1", Decimal("150.00"))
        create_mock.assert_called_once_with(
            product="prod_1", unit_amount=15000, currency="rub"
        )

    def test_create_checkout_session_params(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        from django.conf import settings

        from users.services import stripe_service

        with patch(
            "stripe.checkout.Session.create",
            return_value=SimpleNamespace(id="cs_1", url="https://pay"),
        ) as create_mock:
            session = stripe_service.create_checkout_session(
                price_id="price_1", payment_id=7
            )
        self.assertEqual(session.url, "https://pay")
        create_mock.assert_called_once_with(
            mode="payment",
            line_items=[{"price": "price_1", "quantity": 1}],
            success_url=settings.STRIPE_SUCCESS_URL,
            cancel_url=settings.STRIPE_CANCEL_URL,
            client_reference_id="7",
            metadata={"payment_id": "7"},
        )

    def test_create_checkout_session_without_payment_id(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        from users.services import stripe_service

        with patch(
            "stripe.checkout.Session.create",
            return_value=SimpleNamespace(id="cs_1", url="https://pay"),
        ) as create_mock:
            stripe_service.create_checkout_session(price_id="price_1")
        _, kwargs = create_mock.call_args
        self.assertNotIn("metadata", kwargs)
        self.assertNotIn("client_reference_id", kwargs)

    def test_stripe_error_becomes_service_error(self):
        from unittest.mock import patch

        import stripe

        from users.services import stripe_service

        with patch("stripe.Product.create", side_effect=stripe.StripeError("boom")):
            with self.assertRaises(stripe_service.StripeServiceError) as ctx:
                stripe_service.create_product("Курс")
        self.assertIn("boom", str(ctx.exception))

    def test_empty_api_key_raises_service_error(self):
        from unittest.mock import patch

        from users.services import stripe_service

        with patch.object(stripe_service.stripe, "api_key", None):
            with self.assertRaises(stripe_service.StripeServiceError):
                stripe_service.create_product("Курс")

    def test_session_status_mapping(self):
        from types import SimpleNamespace

        from users.services.stripe_service import (
            session_status_to_payment_status,
        )

        paid = SimpleNamespace(status="complete", payment_status="paid")
        open_ = SimpleNamespace(status="open", payment_status="unpaid")
        expired = SimpleNamespace(status="expired", payment_status="unpaid")
        self.assertEqual(session_status_to_payment_status(paid), "paid")
        self.assertEqual(session_status_to_payment_status(open_), "pending")
        self.assertEqual(session_status_to_payment_status(expired), "expired")


class StripePaymentTests(UsersBaseTestCase):
    """Оплата через Stripe: действия pay и status (Stripe замокан)."""

    def setUp(self):
        super().setUp()
        self.client = self.client_as(self.owner)
        self.payment = Payment.objects.create(
            user=self.owner,
            course=self.course,
            payment_date="2026-12-01",
            amount="150.00",
            payment_method="transfer",
        )
        self.url = f"/api/payments/{self.payment.id}/pay/"

    def _session(self, status="open", payment_status="unpaid"):
        from types import SimpleNamespace

        return SimpleNamespace(
            id="cs_test_session",
            url="https://checkout.stripe.com/c/pay/cs_test_session",
            status=status,
            payment_status=payment_status,
        )

    def test_pay_creates_product_price_session_and_saves_ids(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        with (
            patch(
                "users.views.create_product",
                return_value=SimpleNamespace(id="prod_test"),
            ) as product_mock,
            patch(
                "users.views.create_price",
                return_value=SimpleNamespace(id="price_test"),
            ) as price_mock,
            patch(
                "users.views.create_checkout_session",
                return_value=self._session(),
            ) as session_mock,
        ):
            response = self.client.post(self.url)

        self.assertEqual(response.status_code, 200, response.data)
        # Сумма передаётся в рублях, сервис переведёт её в копейки
        price_mock.assert_called_once_with(
            product_id="prod_test", amount=Decimal("150.00")
        )
        session_mock.assert_called_once_with(
            price_id="price_test", payment_id=self.payment.id
        )
        product_mock.assert_called_once()
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.stripe_product_id, "prod_test")
        self.assertEqual(self.payment.stripe_price_id, "price_test")
        self.assertEqual(self.payment.stripe_session_id, "cs_test_session")
        self.assertEqual(
            self.payment.payment_link,
            "https://checkout.stripe.com/c/pay/cs_test_session",
        )
        self.assertEqual(self.payment.status, Payment.Status.PENDING)
        self.assertEqual(response.data["payment_link"], self.payment.payment_link)

    def test_pay_twice_reuses_saved_link(self):
        from unittest.mock import patch

        self.payment.payment_link = "https://checkout.stripe.com/existing"
        self.payment.stripe_session_id = "cs_existing"
        self.payment.save(update_fields=("payment_link", "stripe_session_id"))
        with patch("users.views.create_product") as product_mock:
            response = self.client.post(self.url)
        product_mock.assert_not_called()
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(
            response.data["payment_link"], "https://checkout.stripe.com/existing"
        )

    def test_pay_lesson_payment_rejected(self):
        payment = Payment.objects.create(
            user=self.owner,
            lesson=self.lesson,
            payment_date="2026-12-02",
            amount="50.00",
            payment_method="cash",
        )
        response = self.client.post(f"/api/payments/{payment.id}/pay/")
        self.assertEqual(response.status_code, 400)
        self.assertIn("detail", response.data)

    def test_pay_foreign_payment_forbidden(self):
        response = self.client_as(self.other).post(self.url)
        self.assertEqual(response.status_code, 403)

    def test_pay_stripe_error_returns_502(self):
        from unittest.mock import patch

        from users.services.stripe_service import StripeServiceError

        with patch(
            "users.views.create_product",
            side_effect=StripeServiceError("Invalid API Key"),
        ):
            response = self.client.post(self.url)
        self.assertEqual(response.status_code, 502)
        self.assertIn("Invalid API Key", response.data["detail"])
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.payment_link, "")

    def test_status_updates_payment_and_returns_details(self):
        from unittest.mock import patch

        self.payment.stripe_session_id = "cs_test_session"
        self.payment.save(update_fields=("stripe_session_id",))
        with patch(
            "users.views.retrieve_session",
            return_value=self._session(status="complete", payment_status="paid"),
        ):
            response = self.client.get(f"/api/payments/{self.payment.id}/status/")

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["stripe_status"], "complete")
        self.assertEqual(response.data["payment_status"], "paid")
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, Payment.Status.PAID)

    def test_status_without_session_returns_400(self):
        response = self.client.get(f"/api/payments/{self.payment.id}/status/")
        self.assertEqual(response.status_code, 400)


class PaymentReturnPagesTests(TestCase):
    """Страницы возврата Stripe открываются без авторизации."""

    def test_success_page(self):
        response = APIClient().get("/api/payments/success/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("успешно", response.content.decode())

    def test_cancel_page(self):
        response = APIClient().get("/api/payments/cancel/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("отменена", response.content.decode())


class BlockInactiveUsersTaskTests(TestCase):
    """Периодическая задача блокировки пользователей без входа > 30 дней."""

    def make_user(self, email, last_login=None):
        user = User.objects.create_user(
            email=email, password="StrongPass123!"
        )
        if last_login is not None:
            User.objects.filter(pk=user.pk).update(last_login=last_login)
            user.refresh_from_db()
        return user

    def test_blocks_only_users_inactive_over_month(self):
        month_ago = timezone.now() - timedelta(days=31)
        old = self.make_user("old@example.com", last_login=month_ago)
        recent = self.make_user(
            "recent@example.com", last_login=timezone.now() - timedelta(days=1)
        )
        never_logged_in = self.make_user("new@example.com")

        blocked = block_inactive_users()

        self.assertEqual(blocked, 1)
        old.refresh_from_db()
        recent.refresh_from_db()
        never_logged_in.refresh_from_db()
        self.assertFalse(old.is_active)
        self.assertTrue(recent.is_active)
        # Ни разу не входившие не блокируются: last_login = NULL
        self.assertTrue(never_logged_in.is_active)

    def test_second_run_skips_already_blocked(self):
        self.make_user(
            "old@example.com",
            last_login=timezone.now() - timedelta(days=40),
        )
        self.assertEqual(block_inactive_users(), 1)
        # Повторный запуск: пользователь уже заблокирован
        self.assertEqual(block_inactive_users(), 0)

    def test_threshold_is_configurable(self):
        self.make_user(
            "week@example.com",
            last_login=timezone.now() - timedelta(days=8),
        )
        self.assertEqual(block_inactive_users(days=7), 1)


class CeleryConfigTests(TestCase):
    """Настройки Celery: таймзона и расписание beat."""

    def test_celery_timezone_matches_django(self):
        self.assertEqual(settings.CELERY_TIMEZONE, settings.TIME_ZONE)

    def test_block_task_is_scheduled(self):
        schedule = settings.CELERY_BEAT_SCHEDULE
        self.assertIn("block-inactive-users", schedule)
        self.assertEqual(
            schedule["block-inactive-users"]["task"],
            "users.tasks.block_inactive_users",
        )

    def test_broker_url_comes_from_env(self):
        # Redis-адрес не зашит в код: значение подставляется из .env
        expected = os.environ.get(
            "CELERY_BROKER_URL", "redis://localhost:6379/0"
        )
        self.assertEqual(settings.CELERY_BROKER_URL, expected)
