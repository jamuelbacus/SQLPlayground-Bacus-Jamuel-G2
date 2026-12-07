from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import DatabaseError
from django.test import TestCase
from django.urls import reverse

from lessons.engine import QueryError
from sqlplayground.views import custom_404, custom_500

User = get_user_model()


class CustomErrorHandlingTests(TestCase):
    """Test custom error handling."""

    def setUp(self):
        """Set up the test data."""
        self.user = User.objects.create_user(
            username="learner",
            email="learner@example.com",
            password="Str0ngPass!234",
        )
        self.client.force_login(self.user)
        self.client.raise_request_exception = False

    def test_error_handlers_are_registered(self):
        """Test that the error handlers are registered."""
        from sqlplayground import urls

        self.assertIs(urls.handler404, custom_404)
        self.assertIs(urls.handler500, custom_500)

    def test_missing_saved_query_uses_custom_404(self):
        """Test that the missing saved query uses custom 404."""
        response = self.client.get(reverse("saved_query_detail", args=[999999]))

        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, "404.html")
        self.assertNotContains(response, "Traceback", status_code=404)

    def test_404_uses_app_header_when_logged_in(self):
        """Test that the 404 page uses the app header for learners."""
        response = self.client.get(reverse("saved_query_detail", args=[999999]))

        self.assertContains(response, "data-app-header", status_code=404)
        self.assertContains(response, "Log out", status_code=404)

    def test_404_uses_public_header_for_guests(self):
        """Test that the 404 page uses the public header for guests."""
        self.client.logout()

        response = self.client.get("/missing-page/")

        self.assertNotContains(response, "data-app-header", status_code=404)
        self.assertContains(response, "Create account", status_code=404)

    def test_403_uses_the_shared_header_for_the_signed_in_role(self):
        """Test that the 403 page keeps the signed-in header."""
        response = self.client.get(reverse("administrator_dashboard"))

        self.assertTemplateUsed(response, "403.html")
        self.assertContains(response, "data-app-header", status_code=403)

    def test_unknown_lesson_slug_uses_custom_404(self):
        """Test that the unknown lesson slug uses custom 404."""
        response = self.client.get(reverse("lesson_detail", args=["does-not-exist"]))

        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, "404.html")
        self.assertNotContains(response, "Traceback", status_code=404)

    @patch(
        "dashboard.views.LessonProgress.objects.filter",
        side_effect=DatabaseError(
            "connection lost dsn=postgres://user:supersecret@host/db"
        ),
    )
    def test_database_error_renders_custom_500_without_sensitive_text(self, _filter):
        """Test that the database error renders custom 500 without sensitive text."""
        with patch("django.utils.log.request_logger.error"):
            response = self.client.get(reverse("learner_dashboard"))

        self.assertEqual(response.status_code, 500)
        self.assertTemplateUsed(response, "500.html")
        self.assertNotContains(response, "data-app-header", status_code=500)
        self.assertNotContains(response, "Log out", status_code=500)
        for sensitive in (
            "Traceback",
            "DatabaseError",
            "supersecret",
            "dsn=",
            "postgres://",
        ):
            with self.subTest(sensitive=sensitive):
                self.assertNotContains(response, sensitive, status_code=500)

    @patch(
        "dashboard.views.run_query", side_effect=QueryError("Only SELECT is allowed.")
    )
    def test_practice_sql_error_keeps_existing_handling(self, _run_query):
        """Test that the practice sql error keeps existing handling."""
        response = self.client.post(
            reverse("sandbox_execute"), {"sql": "SELECT * FROM students;"}
        )

        self.assertRedirects(response, reverse("sandbox"))
        followup = self.client.get(reverse("sandbox"))
        self.assertEqual(followup.status_code, 200)
        self.assertTemplateNotUsed(followup, "500.html")
        self.assertContains(followup, "Only SELECT is allowed.")
