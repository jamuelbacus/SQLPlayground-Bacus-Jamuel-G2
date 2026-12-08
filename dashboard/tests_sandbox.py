from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from dashboard.models import QueryHistory, SavedQuery
from lessons.engine import MAXIMUM_SQL_LENGTH, TOO_LONG_SQL_MESSAGE
from lessons.tests_engine import (
    AUTHORIZER_REJECTION,
    CTE_WRITE_STATEMENTS,
    DIRECT_WRITE_STATEMENTS,
    STABLE_REJECTION,
    TRIGGER_SQL,
)
from sqlplayground.test_helpers import csrf_token_from_response, post_with_csrf_token

User = get_user_model()


class SandboxAccessTests(TestCase):
    """Test sandbox access."""

    def setUp(self):
        """Set up the test data."""
        self.learner = User.objects.create_user(
            username="learner1",
            email="learner1@example.com",
            password="Str0ngPass!234",
        )
        self.administrator = User.objects.create_user(
            username="admin1",
            email="admin1@example.com",
            password="Str0ngPass!234",
            role=User.Role.ADMINISTRATOR,
        )

    def test_anonymous_user_is_sent_to_login(self):
        """Test that the anonymous user is sent to login."""
        response = self.client.get(reverse("sandbox"))

        self.assertRedirects(response, f"{reverse('login')}?next={reverse('sandbox')}")

    def test_administrator_cannot_open_sandbox(self):
        """Test that the administrator cannot open sandbox."""
        self.client.force_login(self.administrator)

        self.assertEqual(self.client.get(reverse("sandbox")).status_code, 403)

    def test_learner_opens_sandbox_with_schema(self):
        """Test that the learner opens sandbox with schema."""
        self.client.force_login(self.learner)

        response = self.client.get(reverse("sandbox"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "dashboard/sandbox.html")
        self.assertEqual(
            [table["name"] for table in response.context["database_schema"]],
            ["students", "courses", "enrollments"],
        )

    def test_old_learning_url_redirects_permanently(self):
        """Test that the old learning url redirects permanently."""
        self.client.force_login(self.learner)

        response = self.client.get("/dashboard/learning/")

        self.assertEqual(response.status_code, 301)
        self.assertEqual(response.url, reverse("sandbox"))


class SandboxExecutionTests(TestCase):
    """Test sandbox execution."""

    def setUp(self):
        """Set up the test data."""
        self.learner = User.objects.create_user(
            username="learner1",
            email="learner1@example.com",
            password="Str0ngPass!234",
        )
        self.client.force_login(self.learner)

    def test_successful_query_returns_rows_and_records_history(self):
        """Test that the successful query returns rows and records history."""
        response = self.client.post(
            reverse("sandbox_execute"),
            {"sql": "SELECT first_name, last_name FROM students;"},
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        result = response.context["last_result"]
        self.assertTrue(result["success"])
        self.assertEqual(result["row_count"], 6)
        self.assertEqual(result["columns"], ["first_name", "last_name"])

        history = QueryHistory.objects.get(user=self.learner)
        self.assertEqual(history.status, "success")
        self.assertEqual(history.row_count, 6)

    def test_sandbox_shows_schema_count_and_result_tabs(self):
        """Test that the sandbox shows the schema count and result tabs."""
        response = self.client.get(reverse("sandbox"))

        self.assertContains(response, "Database schema")
        self.assertContains(response, "3 tables")
        self.assertContains(response, "data-result-tabs")
        self.assertContains(response, 'data-result-tab="results"')
        self.assertContains(response, 'data-result-tab="messages"')

    def test_sandbox_result_reports_elapsed_time(self):
        """Test that the sandbox result stores elapsed time."""
        response = self.client.post(
            reverse("sandbox_execute"),
            {"sql": "SELECT * FROM students;"},
            follow=True,
        )

        result = response.context["last_result"]

        self.assertIsInstance(result["elapsed_ms"], int)
        self.assertGreater(result["elapsed_ms"], 0)

    def test_invalid_query_records_an_error(self):
        """Test that the invalid query records an error."""
        response = self.client.post(
            reverse("sandbox_execute"),
            {"sql": "SELEC first_name FROM students;"},
            follow=True,
        )

        result = response.context["last_result"]
        self.assertFalse(result["success"])
        self.assertIn("Only SELECT queries", result["error"])

        history = QueryHistory.objects.get(user=self.learner)
        self.assertEqual(history.status, "error")
        self.assertIn("Only SELECT queries", history.error_message)

    def test_application_tables_are_not_reachable(self):
        """Test that the application tables are not reachable."""
        response = self.client.post(
            reverse("sandbox_execute"),
            {"sql": "SELECT * FROM accounts_customuser;"},
            follow=True,
        )

        result = response.context["last_result"]
        self.assertFalse(result["success"])
        self.assertIn("no such table", result["error"])

    def test_get_execute_redirects_without_running(self):
        """Test that the get execute redirects without running."""
        response = self.client.get(reverse("sandbox_execute"))

        self.assertRedirects(response, reverse("sandbox"))
        self.assertFalse(QueryHistory.objects.exists())

    def test_last_query_is_restored_on_the_next_visit(self):
        """Test that the last query is restored on the next visit."""
        self.client.post(
            reverse("sandbox_execute"),
            {"sql": "SELECT course_name FROM courses;"},
        )

        response = self.client.get(reverse("sandbox"))

        self.assertContains(response, "SELECT course_name FROM courses;")


class SavedQueryTests(TestCase):
    """Test saved query."""

    def setUp(self):
        """Set up the test data."""
        self.learner = User.objects.create_user(
            username="learner1",
            email="learner1@example.com",
            password="Str0ngPass!234",
        )
        self.other_learner = User.objects.create_user(
            username="learner2",
            email="learner2@example.com",
            password="Str0ngPass!234",
        )
        self.client.force_login(self.learner)
        self.saved_query = SavedQuery.objects.create(
            user=self.learner,
            title="All students",
            sql="SELECT * FROM students;",
        )
        self.other_saved_query = SavedQuery.objects.create(
            user=self.other_learner,
            title="Other query",
            sql="SELECT * FROM courses;",
        )

    def assert_other_query_unchanged(self):
        """Assert that another user's query is unchanged."""
        self.other_saved_query.refresh_from_db()
        self.assertEqual(self.other_saved_query.title, "Other query")
        self.assertEqual(self.other_saved_query.sql, "SELECT * FROM courses;")
        self.assertEqual(SavedQuery.objects.count(), 2)

    def test_saved_query_list_is_available_from_the_sandbox(self):
        """Test that the saved query list is available from the sandbox."""
        response = self.client.get(reverse("saved_query_list"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "All students")
        self.assertContains(response, reverse("sandbox"))

    def test_learner_can_create_a_saved_query(self):
        """Test that the learner can create a saved query."""
        response = self.client.post(
            reverse("saved_query_create"),
            {"title": "Courses", "sql": "SELECT * FROM courses;"},
        )

        created = SavedQuery.objects.get(user=self.learner, title="Courses")
        self.assertRedirects(response, reverse("saved_query_detail", args=[created.pk]))

    def test_learner_cannot_open_another_learners_saved_query(self):
        """Test that the learner cannot open another learners saved query."""
        self.client.force_login(self.other_learner)

        response = self.client.get(
            reverse("saved_query_detail", args=[self.saved_query.pk])
        )

        self.assertEqual(response.status_code, 404)

    def test_saved_query_delete_removes_the_query(self):
        """Test that the saved query delete removes the query."""
        response = self.client.post(
            reverse("saved_query_delete", args=[self.saved_query.pk])
        )

        self.assertRedirects(response, reverse("saved_query_list"))
        self.assertFalse(SavedQuery.objects.filter(pk=self.saved_query.pk).exists())

    def test_learner_cannot_open_another_learners_saved_query_edit_page(self):
        """Test that the learner cannot open another learners saved query edit page."""
        self.client.force_login(self.learner)

        response = self.client.get(
            reverse("saved_query_edit", args=[self.other_saved_query.pk])
        )

        self.assertEqual(response.status_code, 404)
        self.assert_other_query_unchanged()

    def test_learner_cannot_edit_another_learners_saved_query(self):
        """Test that the learner cannot edit another learners saved query."""
        self.client.force_login(self.learner)

        response = self.client.post(
            reverse("saved_query_edit", args=[self.other_saved_query.pk]),
            {"title": "Hijacked", "sql": "DELETE FROM students;"},
        )

        self.assertEqual(response.status_code, 404)
        self.assert_other_query_unchanged()

    def test_learner_cannot_open_another_learners_saved_query_delete_confirmation(self):
        """Test that the learner cannot open another learners saved query delete confirmation."""
        self.client.force_login(self.learner)

        response = self.client.get(
            reverse("saved_query_delete", args=[self.other_saved_query.pk])
        )

        self.assertEqual(response.status_code, 404)
        self.assert_other_query_unchanged()

    def test_learner_cannot_delete_another_learners_saved_query(self):
        """Test that the learner cannot delete another learners saved query."""
        self.client.force_login(self.learner)

        response = self.client.post(
            reverse("saved_query_delete", args=[self.other_saved_query.pk])
        )

        self.assertEqual(response.status_code, 404)
        self.assert_other_query_unchanged()

    def test_owner_can_edit_their_saved_query(self):
        """Test that the owner can edit their saved query."""
        url = reverse("saved_query_edit", args=[self.saved_query.pk])

        response = self.client.post(
            url,
            {"title": "Edited students", "sql": "SELECT last_name FROM students;"},
        )

        self.assertRedirects(
            response, reverse("saved_query_detail", args=[self.saved_query.pk])
        )
        self.saved_query.refresh_from_db()
        self.assertEqual(self.saved_query.title, "Edited students")
        self.assertEqual(self.saved_query.sql, "SELECT last_name FROM students;")

    def test_owner_can_delete_their_saved_query(self):
        """Test that the owner can delete their saved query."""
        response = self.client.post(
            reverse("saved_query_delete", args=[self.saved_query.pk])
        )

        self.assertRedirects(response, reverse("saved_query_list"))
        self.assertFalse(SavedQuery.objects.filter(pk=self.saved_query.pk).exists())


class SqlSubmissionValidationTests(TestCase):
    """Test SQL submission validation."""

    def setUp(self):
        """Set up the test data."""
        self.learner = User.objects.create_user(
            username="learner1",
            email="learner1@example.com",
            password="Str0ngPass!234",
        )
        self.client.force_login(self.learner)

    def test_sandbox_escapes_html_in_sql_and_error_text(self):
        """Test that the sandbox escapes html in sql and error text."""
        sql = 'SELECT * FROM "<script>alert(1)</script>"'

        response = self.client.post(
            reverse("sandbox_execute"), {"sql": sql}, follow=True
        )

        result = response.context["last_result"]
        self.assertIn("<script>", result["error"])
        self.assertContains(response, "&lt;script&gt;alert(1)&lt;/script&gt;")
        self.assertNotContains(response, "<script>alert(1)</script>")

    def test_sandbox_reports_overlength_sql_with_stable_message(self):
        """Test that the sandbox reports overlength sql with stable message."""
        sql = "SELECT " + "x" * (MAXIMUM_SQL_LENGTH - len("SELECT ") + 1)

        response = self.client.post(
            reverse("sandbox_execute"), {"sql": sql}, follow=True
        )

        result = response.context["last_result"]
        self.assertEqual(result["error"], TOO_LONG_SQL_MESSAGE)
        self.assertContains(response, TOO_LONG_SQL_MESSAGE)
        history = QueryHistory.objects.get(user=self.learner)
        self.assertEqual(history.error_message, TOO_LONG_SQL_MESSAGE)

    def test_saved_query_create_rejects_invalid_sql(self):
        """Test that the saved query create rejects invalid sql."""
        response = self.client.post(
            reverse("saved_query_create"),
            {"title": "Bad SQL", "sql": "DELETE FROM students"},
        )

        self.assertRedirects(response, reverse("saved_query_list"))
        self.assertFalse(SavedQuery.objects.filter(title="Bad SQL").exists())


class SandboxWriteRejectionTests(TestCase):
    """Test sandbox write rejection."""

    def setUp(self):
        """Set up the test data."""
        self.learner = User.objects.create_user(
            username="learner1",
            email="learner1@example.com",
            password="Str0ngPass!234",
        )
        self.client.force_login(self.learner)

    def test_direct_write_verbs_are_rejected_by_sandbox_view(self):
        """Test that the direct write verbs are rejected by sandbox view."""
        for sql in DIRECT_WRITE_STATEMENTS:
            with self.subTest(sql=sql):
                QueryHistory.objects.all().delete()

                response = self.client.post(
                    reverse("sandbox_execute"),
                    {"sql": sql},
                    follow=True,
                )

                result = response.context["last_result"]
                self.assertFalse(result["success"])
                self.assertEqual(result["error"], STABLE_REJECTION)
                self.assertContains(response, STABLE_REJECTION)

                history = QueryHistory.objects.get(user=self.learner)
                self.assertEqual(history.status, "error")
                self.assertEqual(history.error_message, STABLE_REJECTION)

    def test_cte_wrapped_writes_are_rejected_by_sandbox_view(self):
        """Test that the cte wrapped writes are rejected by sandbox view."""
        for sql in CTE_WRITE_STATEMENTS:
            with self.subTest(sql=sql):
                QueryHistory.objects.all().delete()

                response = self.client.post(
                    reverse("sandbox_execute"),
                    {"sql": sql},
                    follow=True,
                )

                result = response.context["last_result"]
                self.assertFalse(result["success"])
                self.assertEqual(result["error"], AUTHORIZER_REJECTION)
                self.assertContains(response, AUTHORIZER_REJECTION)

                history = QueryHistory.objects.get(user=self.learner)
                self.assertEqual(history.status, "error")
                self.assertEqual(history.error_message, AUTHORIZER_REJECTION)

    def test_rejected_sql_is_escaped_in_sandbox_response(self):
        """Test that the rejected sql is escaped in sandbox response."""
        sql = TRIGGER_SQL + " <script>alert(1)</script>"
        QueryHistory.objects.all().delete()

        response = self.client.post(
            reverse("sandbox_execute"),
            {"sql": sql},
            follow=True,
        )

        result = response.context["last_result"]
        self.assertEqual(result["error"], STABLE_REJECTION)
        self.assertContains(response, "&lt;script&gt;alert(1)&lt;/script&gt;")
        self.assertNotContains(response, "<script>alert(1)</script>")


class SandboxCsrfTests(TestCase):
    """Test sandbox CSRF."""

    def setUp(self):
        """Set up the test data."""
        self.client = Client(enforce_csrf_checks=True)
        self.learner = User.objects.create_user(
            username="learner1",
            email="learner1@example.com",
            password="Str0ngPass!234",
        )
        self.client.force_login(self.learner)
        self.sql = "SELECT first_name FROM students;"

    def test_execute_rejects_post_without_token(self):
        """Test that the execute rejects post without token."""
        response = self.client.post(reverse("sandbox_execute"), {"sql": self.sql})

        self.assertEqual(response.status_code, 403)
        self.assertFalse(QueryHistory.objects.exists())

    def test_execute_rejects_invalid_token(self):
        """Test that the execute rejects invalid token."""
        token = csrf_token_from_response(
            self.client.get(reverse("sandbox")), reverse("sandbox_execute")
        )
        response = self.client.post(
            reverse("sandbox_execute"),
            {"sql": self.sql, "csrfmiddlewaretoken": f"invalid-{token}"},
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(QueryHistory.objects.exists())

    def test_execute_accepts_valid_token(self):
        """Test that the execute accepts valid token."""
        response = post_with_csrf_token(
            self.client,
            reverse("sandbox"),
            reverse("sandbox_execute"),
            {"sql": self.sql},
        )

        self.assertRedirects(response, reverse("sandbox"))
        history = QueryHistory.objects.get(user=self.learner)
        self.assertEqual(history.status, "success")
        self.assertEqual(QueryHistory.objects.count(), 1)


class SandboxTransactionTests(TestCase):
    """Test sandbox transaction."""

    def setUp(self):
        """Set up the test data."""
        self.learner = User.objects.create_user(
            username="sandbox-tx",
            email="sandbox-tx@example.com",
            password="Str0ngPass!234",
        )
        self.client.force_login(self.learner)

    def test_history_failure_does_not_store_result_in_session(self):
        """Test that the history failure does not store result in session."""
        with (
            patch(
                "dashboard.views.QueryHistory.objects.create",
                side_effect=RuntimeError("boom"),
            ),
            self.assertRaises(RuntimeError),
        ):
            self.client.post(
                reverse("sandbox_execute"),
                {"sql": "SELECT first_name FROM students;"},
            )

        self.assertNotIn("sandbox_result", self.client.session)
        self.assertFalse(QueryHistory.objects.exists())

    def test_successful_execute_redirects_and_get_does_not_repeat(self):
        """Test that the successful execute redirects and get does not repeat."""
        response = self.client.post(
            reverse("sandbox_execute"),
            {"sql": "SELECT first_name FROM students;"},
        )

        self.assertRedirects(response, reverse("sandbox"))
        self.client.get(reverse("sandbox"))
        self.assertEqual(QueryHistory.objects.count(), 1)
