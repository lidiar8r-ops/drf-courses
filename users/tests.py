"""Тесты пользователей, JWT-авторизации, профилей и платежей."""

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from materials.models import Course, Lesson

from .models import Payment, User


# Быстрый хешер только для тестов: ускоряет создание пользователей.
@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"]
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
