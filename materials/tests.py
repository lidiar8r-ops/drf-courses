"""Тесты курсов, уроков, подписок и пагинации."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import Group
from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from users.models import User

from .models import Course, Lesson, Subscription
from .tasks import send_course_update_email


# Быстрый хешер только для тестов: ускоряет создание пользователей.
# CELERY_TASK_ALWAYS_EAGER — задачи выполняются синхронно, без Redis.
@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    CELERY_TASK_ALWAYS_EAGER=True,
)
class MaterialsBaseTestCase(TestCase):
    """Общие тестовые данные: пользователи, модератор, курс, урок."""

    def setUp(self):
        self.moderators = Group.objects.create(name="moderators")
        self.owner = User.objects.create_user(
            email="owner@example.com", password="StrongPass123!"
        )
        self.other = User.objects.create_user(
            email="other@example.com", password="StrongPass123!"
        )
        self.moderator = User.objects.create_user(
            email="moderator@example.com", password="StrongPass123!"
        )
        self.moderator.groups.add(self.moderators)

        self.course = Course.objects.create(
            title="Python с нуля", description="Базовый курс", owner=self.owner
        )
        self.lesson = Lesson.objects.create(
            course=self.course,
            owner=self.owner,
            title="Введение",
            description="Знакомство с Python",
            video_link="https://www.youtube.com/watch?v=example",
        )

    def client_as(self, user=None):
        client = APIClient()
        if user is not None:
            client.force_authenticate(user=user)
        return client


class LessonValidatorTests(MaterialsBaseTestCase):
    """Валидатор video_link: только YouTube."""

    def setUp(self):
        super().setUp()
        self.client = self.client_as(self.owner)

    def create_lesson(self, video_link):
        return self.client.post(
            "/api/lessons/",
            {
                "course": self.course.id,
                "title": "Новый урок",
                "video_link": video_link,
            },
            format="json",
        )

    def test_youtube_link_accepted(self):
        response = self.create_lesson("https://www.youtube.com/watch?v=abc")
        self.assertEqual(response.status_code, 201, response.data)

    def test_youtu_be_link_accepted(self):
        response = self.create_lesson("https://youtu.be/abc")
        self.assertEqual(response.status_code, 201, response.data)

    def test_foreign_link_rejected(self):
        response = self.create_lesson("https://stepik.org/lesson/123")
        self.assertEqual(response.status_code, 400)
        self.assertIn("video_link", response.data)

    def test_foreign_link_rejected_on_update(self):
        response = self.client.patch(
            f"/api/lessons/{self.lesson.id}/",
            {"video_link": "https://example.com/video"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("video_link", response.data)

    def test_empty_link_allowed(self):
        response = self.create_lesson("")
        self.assertEqual(response.status_code, 201, response.data)


class LessonCRUDTests(MaterialsBaseTestCase):
    """CRUD уроков с учётом прав доступа."""

    def test_create_requires_auth(self):
        response = APIClient().post(
            "/api/lessons/", {"course": self.course.id, "title": "X"}, format="json"
        )
        self.assertEqual(response.status_code, 401)

    def test_create_sets_owner(self):
        response = self.client_as(self.owner).post(
            "/api/lessons/",
            {"course": self.course.id, "title": "Типы данных"},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["owner"], self.owner.id)

    def test_list_owner_sees_only_own(self):
        response = self.client_as(self.owner).get("/api/lessons/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)

        response = self.client_as(self.other).get("/api/lessons/")
        self.assertEqual(response.data["count"], 0)

    def test_moderator_list_sees_all(self):
        response = self.client_as(self.moderator).get("/api/lessons/")
        self.assertEqual(response.data["count"], 1)

    def test_other_cannot_retrieve(self):
        response = self.client_as(self.other).get(
            f"/api/lessons/{self.lesson.id}/"
        )
        self.assertEqual(response.status_code, 404)

    def test_moderator_can_update(self):
        response = self.client_as(self.moderator).patch(
            f"/api/lessons/{self.lesson.id}/", {"title": "Новое"}, format="json"
        )
        self.assertEqual(response.status_code, 200)

    def test_other_cannot_update(self):
        response = self.client_as(self.other).patch(
            f"/api/lessons/{self.lesson.id}/", {"title": "Новое"}, format="json"
        )
        self.assertEqual(response.status_code, 404)

    def test_moderator_cannot_create(self):
        response = self.client_as(self.moderator).post(
            "/api/lessons/", {"course": self.course.id, "title": "X"}, format="json"
        )
        self.assertEqual(response.status_code, 403)

    def test_moderator_cannot_delete(self):
        response = self.client_as(self.moderator).delete(
            f"/api/lessons/{self.lesson.id}/"
        )
        self.assertEqual(response.status_code, 403)

    def test_owner_can_delete(self):
        response = self.client_as(self.owner).delete(
            f"/api/lessons/{self.lesson.id}/"
        )
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Lesson.objects.filter(pk=self.lesson.id).exists())


class CoursePermissionTests(MaterialsBaseTestCase):
    """Права на курсы: владелец и модератор."""

    def test_create_sets_owner(self):
        response = self.client_as(self.owner).post(
            "/api/courses/", {"title": "Новый курс"}, format="json"
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["owner"], self.owner.id)

    def test_other_does_not_see_course(self):
        detail = self.client_as(self.other).get(f"/api/courses/{self.course.id}/")
        self.assertEqual(detail.status_code, 404)
        listing = self.client_as(self.other).get("/api/courses/")
        self.assertEqual(listing.data["count"], 0)

    def test_moderator_sees_all_but_cannot_create_or_delete(self):
        client = self.client_as(self.moderator)
        self.assertEqual(client.get("/api/courses/").data["count"], 1)
        self.assertEqual(
            client.post("/api/courses/", {"title": "X"}, format="json").status_code,
            403,
        )
        self.assertEqual(
            client.delete(f"/api/courses/{self.course.id}/").status_code, 403
        )

    def test_moderator_can_update(self):
        response = self.client_as(self.moderator).patch(
            f"/api/courses/{self.course.id}/", {"title": "Новое"}, format="json"
        )
        self.assertEqual(response.status_code, 200)

    def test_owner_can_delete(self):
        response = self.client_as(self.owner).delete(
            f"/api/courses/{self.course.id}/"
        )
        self.assertEqual(response.status_code, 204)


class SubscriptionTests(MaterialsBaseTestCase):
    """Подписка на обновления курса и признак is_subscribed."""

    def test_subscribe_and_flag_in_course(self):
        client = self.client_as(self.owner)
        response = client.post(f"/api/courses/{self.course.id}/subscribe/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["message"], "подписка добавлена")
        self.assertTrue(response.data["is_subscribed"])
        self.assertTrue(
            Subscription.objects.filter(user=self.owner, course=self.course).exists()
        )

        # Признак подписки в карточке курса
        detail = client.get(f"/api/courses/{self.course.id}/")
        self.assertEqual(detail.status_code, 200)
        self.assertTrue(detail.data["is_subscribed"])

    def test_moderator_subscribes_to_foreign_course(self):
        # Модератор видит любые курсы — подписка и признак работают и на чужом
        client = self.client_as(self.moderator)
        response = client.post(f"/api/courses/{self.course.id}/subscribe/")
        self.assertEqual(response.data["message"], "подписка добавлена")
        detail = client.get(f"/api/courses/{self.course.id}/")
        self.assertTrue(detail.data["is_subscribed"])

    def test_repeated_post_removes_subscription(self):
        client = self.client_as(self.owner)
        client.post(f"/api/courses/{self.course.id}/subscribe/")
        response = client.post(f"/api/courses/{self.course.id}/subscribe/")
        self.assertEqual(response.data["message"], "подписка удалена")
        self.assertFalse(response.data["is_subscribed"])
        self.assertFalse(
            Subscription.objects.filter(user=self.owner, course=self.course).exists()
        )

    def test_requires_auth(self):
        response = APIClient().post(f"/api/courses/{self.course.id}/subscribe/")
        self.assertEqual(response.status_code, 401)

    def test_unknown_course_returns_404(self):
        response = self.client_as(self.other).post("/api/courses/999/subscribe/")
        self.assertEqual(response.status_code, 404)

    def test_flag_is_false_for_non_subscribed_user(self):
        detail = self.client_as(self.moderator).get(
            f"/api/courses/{self.course.id}/"
        )
        self.assertFalse(detail.data["is_subscribed"])

    def test_no_duplicate_subscriptions(self):
        Subscription.objects.create(user=self.owner, course=self.course)
        self.client_as(self.owner).post(f"/api/courses/{self.course.id}/subscribe/")
        self.assertEqual(
            Subscription.objects.filter(user=self.owner, course=self.course).count(),
            0,
        )


class PaginationTests(MaterialsBaseTestCase):
    """Пагинация списков курсов и уроков."""

    def setUp(self):
        super().setUp()
        Course.objects.bulk_create(
            [
                Course(title=f"Курс {i}", owner=self.owner)
                for i in range(2, 8)
            ]
        )
        Lesson.objects.bulk_create(
            [
                Lesson(course=self.course, owner=self.owner, title=f"Урок {i}")
                for i in range(2, 13)
            ]
        )
        self.client = self.client_as(self.owner)

    def test_courses_default_page_size(self):
        response = self.client.get("/api/courses/")
        self.assertEqual(response.data["count"], 7)
        self.assertEqual(len(response.data["results"]), 5)
        self.assertIsNotNone(response.data["next"])

    def test_courses_page_size_query_param(self):
        response = self.client.get("/api/courses/?page_size=3")
        self.assertEqual(len(response.data["results"]), 3)
        self.assertIsNotNone(response.data["next"])

    def test_courses_max_page_size(self):
        response = self.client.get("/api/courses/?page_size=1000")
        # max_page_size=50, но курсов всего 7
        self.assertEqual(len(response.data["results"]), 7)

    def test_courses_second_page(self):
        response = self.client.get("/api/courses/?page=2")
        self.assertEqual(len(response.data["results"]), 2)
        self.assertIsNone(response.data["next"])

    def test_lessons_default_page_size(self):
        response = self.client.get("/api/lessons/")
        self.assertEqual(response.data["count"], 12)
        self.assertEqual(len(response.data["results"]), 10)

    def test_lessons_page_size_query_param(self):
        response = self.client.get("/api/lessons/?page_size=4")
        self.assertEqual(len(response.data["results"]), 4)


class CourseUpdateNotificationTests(MaterialsBaseTestCase):
    """Обновление курса ставит Celery-задачу рассылки подписчикам."""

    def setUp(self):
        super().setUp()
        self.client = self.client_as(self.owner)
        self.subscriber = User.objects.create_user(
            email="subscriber@example.com", password="StrongPass123!"
        )
        Subscription.objects.create(
            user=self.subscriber, course=self.course
        )

    @patch("materials.views.send_course_update_email.delay")
    def test_update_course_schedules_email(self, delay_mock):
        response = self.client.patch(
            f"/api/courses/{self.course.id}/",
            {"title": "Python с нуля (v2)"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        # Задача поставлена строго после успешного сохранения
        delay_mock.assert_called_once_with(self.course.id)

    @patch("materials.views.send_course_update_email.delay")
    def test_retrieve_does_not_schedule_email(self, delay_mock):
        response = self.client.get(f"/api/courses/{self.course.id}/")
        self.assertEqual(response.status_code, 200)
        delay_mock.assert_not_called()

    @patch("materials.views.send_course_update_email.delay")
    def test_failed_update_does_not_schedule_email(self, delay_mock):
        response = self.client.patch(
            f"/api/courses/{self.course.id}/",
            {"title": "x" * 201},  # длиннее max_length=200
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        delay_mock.assert_not_called()


class LessonUpdateNotificationTests(MaterialsBaseTestCase):
    """Доп. задание: при обновлении урока письма — не чаще раза в 4 часа."""

    def setUp(self):
        super().setUp()
        self.client = self.client_as(self.owner)
        self.subscriber = User.objects.create_user(
            email="subscriber@example.com", password="StrongPass123!"
        )
        Subscription.objects.create(
            user=self.subscriber, course=self.course
        )

    def age_course(self, hours):
        """Сдвинуть время последнего обновления курса в прошлое."""
        Course.objects.filter(pk=self.course.pk).update(
            updated_at=timezone.now() - timedelta(hours=hours)
        )

    def update_lesson(self, title="Введение (обновлено)"):
        return self.client.patch(
            f"/api/lessons/{self.lesson.id}/", {"title": title}, format="json"
        )

    @patch("materials.views.send_course_update_email.delay")
    def test_update_after_four_hours_schedules_email(self, delay_mock):
        self.age_course(hours=5)
        response = self.update_lesson()
        self.assertEqual(response.status_code, 200, response.data)
        delay_mock.assert_called_once_with(self.course.id)

    @patch("materials.views.send_course_update_email.delay")
    def test_update_within_four_hours_keeps_silent(self, delay_mock):
        self.age_course(hours=3)
        response = self.update_lesson()
        self.assertEqual(response.status_code, 200, response.data)
        delay_mock.assert_not_called()

    @patch("materials.views.send_course_update_email.delay")
    def test_repeated_lesson_updates_send_one_email(self, delay_mock):
        self.age_course(hours=5)
        self.assertEqual(self.update_lesson("Урок 1").status_code, 200)
        self.assertEqual(self.update_lesson("Урок 2").status_code, 200)
        # После первой рассылки updated_at обновился — второе письмо не ушло
        delay_mock.assert_called_once_with(self.course.id)


class SendCourseUpdateEmailTaskTests(MaterialsBaseTestCase):
    """Сама задача рассылки: письма подписчикам курса."""

    def make_subscriber(self, email, is_active=True):
        return User.objects.create_user(
            email=email, password="StrongPass123!", is_active=is_active
        )

    def test_email_sent_to_each_subscriber(self):
        first = self.make_subscriber("first@example.com")
        second = self.make_subscriber("second@example.com")
        Subscription.objects.create(user=first, course=self.course)
        Subscription.objects.create(user=second, course=self.course)

        sent = send_course_update_email(self.course.pk)

        self.assertEqual(sent, 2)
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(
            {message.to[0] for message in mail.outbox},
            {"first@example.com", "second@example.com"},
        )
        self.assertIn(self.course.title, mail.outbox[0].subject)

    def test_no_subscribers_sends_nothing(self):
        self.assertEqual(send_course_update_email(self.course.pk), 0)
        self.assertEqual(len(mail.outbox), 0)

    def test_missing_course_is_skipped(self):
        self.assertEqual(send_course_update_email(999999), 0)
        self.assertEqual(len(mail.outbox), 0)

    def test_inactive_subscriber_is_skipped(self):
        active = self.make_subscriber("active@example.com")
        inactive = self.make_subscriber("inactive@example.com", False)
        Subscription.objects.create(user=active, course=self.course)
        Subscription.objects.create(user=inactive, course=self.course)

        self.assertEqual(send_course_update_email(self.course.pk), 1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["active@example.com"])
