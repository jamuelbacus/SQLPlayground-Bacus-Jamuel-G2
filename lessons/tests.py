import sqlite3
import time
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction
from django.test import Client, SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape

from lessons.curriculum import (
    LESSONS,
    LESSONS_BY_SLUG,
    LEVEL_SUMMARIES,
    LEVELS,
    lessons_for_level,
    next_lesson,
    previous_lesson,
)
from lessons.engine import (
    MAXIMUM_ROWS,
    QueryError,
    QueryResult,
    _authorizer,
    results_match,
    run_query,
    schema_tables,
)
from lessons.models import LessonProgress
from sqlplayground.test_helpers import csrf_token_from_response, post_with_csrf_token

User = get_user_model()


class SeedSchemaTests(SimpleTestCase):
    """Test seed schema."""

    def test_schema_lists_three_tables_with_columns_and_rows(self):
        """Test that the schema lists three tables with columns and rows."""
        tables = schema_tables()

        self.assertEqual(
            [table["name"] for table in tables],
            ["students", "courses", "enrollments"],
        )
        student_table = tables[0]
        self.assertIn("student_id", student_table["columns"])
        self.assertIn("enrollment_year", student_table["columns"])
        self.assertEqual(len(student_table["rows"]), 5)

    def test_seed_keeps_edge_cases_for_joins(self):
        """Test that the seed keeps edge cases for joins."""
        student_rows = run_query("SELECT student_id FROM students")
        enrollment_rows = run_query("SELECT DISTINCT student_id FROM enrollments")
        enrolled_ids = {row[0] for row in enrollment_rows.rows}
        student_ids = {row[0] for row in student_rows.rows}

        self.assertTrue(student_ids - enrolled_ids)

        course_rows = run_query("SELECT course_id FROM courses")
        enrolled_course_rows = run_query("SELECT DISTINCT course_id FROM enrollments")
        self.assertTrue(
            {row[0] for row in course_rows.rows}
            - {row[0] for row in enrolled_course_rows.rows}
        )


class RunQueryTests(SimpleTestCase):
    """Test run query."""

    def test_select_returns_columns_and_rows(self):
        """Test that the select returns columns and rows."""
        result = run_query(
            "SELECT first_name, last_name FROM students WHERE student_id = 1"
        )

        self.assertEqual(result.columns, ["first_name", "last_name"])
        self.assertEqual(result.rows, [("Alice", "Smith")])
        self.assertFalse(result.truncated)

    def test_with_clause_is_allowed(self):
        """Test that the with clause is allowed."""
        result = run_query(
            "WITH names AS (SELECT first_name FROM students) "
            "SELECT first_name FROM names WHERE first_name = 'Bob'"
        )

        self.assertEqual(result.rows, [("Bob",)])

    def test_blank_input_is_rejected(self):
        """Test that the blank input is rejected."""
        with self.assertRaisesMessage(QueryError, "Please enter a SQL statement"):
            run_query("   ")

    def test_non_select_statement_is_rejected(self):
        """Test that the non select statement is rejected."""
        with self.assertRaisesMessage(QueryError, "Only SELECT queries"):
            run_query("DELETE FROM students")

    def test_multiple_statements_are_rejected(self):
        """Test that the multiple statements are rejected."""
        with self.assertRaisesMessage(QueryError, "one SQL statement"):
            run_query("SELECT 1; SELECT 2;")

    def test_write_through_cte_is_denied(self):
        """Test that the write through cte is denied."""
        with self.assertRaises(QueryError):
            run_query(
                "WITH chosen AS (SELECT 1) DELETE FROM students WHERE student_id = 1"
            )

    def test_application_tables_are_not_reachable(self):
        """Test that the application tables are not reachable."""
        with self.assertRaises(QueryError):
            run_query("SELECT * FROM accounts_customuser")

    def test_results_are_capped(self):
        """Test that the results are capped."""
        result = run_query(
            "WITH RECURSIVE nums(n) AS ("
            "SELECT 1 UNION ALL SELECT n + 1 FROM nums WHERE n < 250"
            ") SELECT n FROM nums"
        )

        self.assertEqual(len(result.rows), MAXIMUM_ROWS)
        self.assertTrue(result.truncated)

    @patch("lessons.engine.MAXIMUM_SECONDS", 0.01)
    def test_slow_query_times_out(self):
        """Test that the slow query times out."""
        with self.assertRaisesMessage(QueryError, "took too long"):
            run_query(
                "WITH RECURSIVE nums(n) AS ("
                "SELECT 1 UNION ALL SELECT n + 1 FROM nums"
                ") SELECT COUNT(*) FROM nums"
            )

    def test_database_error_is_reported(self):
        """Test that the database error is reported."""
        with self.assertRaisesMessage(QueryError, "SQL error"):
            run_query("SELECT missing_column FROM students")

    def test_disallowed_function_is_denied(self):
        """Test that the disallowed function is denied."""
        with self.assertRaisesMessage(QueryError, "not authorized"):
            run_query("SELECT sqlite_version()")

    def test_lesson_aggregate_functions_remain_available(self):
        """Test that the lesson aggregate functions remain available."""
        result = run_query("SELECT COUNT(*), SUM(credits) FROM courses")

        self.assertEqual(result.rows, [(5, 15)])

    def test_like_operator_still_works(self):
        """Test that the like operator still works."""
        result = run_query("SELECT first_name FROM students WHERE first_name LIKE 'A%'")

        self.assertEqual(result.rows, [("Alice",)])

    def test_glob_operator_still_works(self):
        """Test that the glob operator still works."""
        result = run_query("SELECT first_name FROM students WHERE first_name GLOB 'A*'")

        self.assertEqual(result.rows, [("Alice",)])

    def test_attach_statement_is_rejected(self):
        """Test that the attach statement is rejected."""
        with self.assertRaises(QueryError):
            run_query("ATTACH DATABASE ':memory:' AS other")

    def test_detach_statement_is_rejected(self):
        """Test that the detach statement is rejected."""
        with self.assertRaises(QueryError):
            run_query("DETACH DATABASE other")

    def test_progress_handler_does_not_interrupt_single_function_call(self):
        """SQLite checks progress between VM steps, not inside a function call.

        This is why the function allowlist matters: one expensive C-level
        helper would keep running even after the guard would trip.
        """
        connection = sqlite3.connect(":memory:")
        progress_calls = []

        def observe_progress():
            """Record a progress handler call."""
            progress_calls.append(1)
            return 0

        def long_call():
            """Run a long SQL function for the timeout test."""
            calls_before = len(progress_calls)
            deadline = time.monotonic() + 0.01
            while time.monotonic() < deadline:
                pass
            self.assertEqual(len(progress_calls), calls_before)
            return "done"

        connection.create_function("long_call", 0, long_call)
        connection.set_progress_handler(observe_progress, 1)

        self.assertEqual(connection.execute("SELECT long_call()").fetchone(), ("done",))
        self.assertTrue(progress_calls)


class ResultsMatchTests(SimpleTestCase):
    """Test results match."""

    def test_ordered_results_must_match_sequence(self):
        """Test that the ordered results must match sequence."""
        actual = QueryResult(["n"], [(2,), (1,)])
        expected = QueryResult(["n"], [(1,), (2,)])

        self.assertFalse(results_match(actual, expected, ordered=True))

    def test_unordered_results_ignore_sequence(self):
        """Test that the unordered results ignore sequence."""
        actual = QueryResult(["n"], [(2,), (1,)])
        expected = QueryResult(["n"], [(1,), (2,)])

        self.assertTrue(results_match(actual, expected, ordered=False))

    def test_column_alias_is_ignored(self):
        """Test that the column alias is ignored."""
        actual = QueryResult(["total"], [(3,)])
        expected = QueryResult(["count"], [(3,)])

        self.assertTrue(results_match(actual, expected, ordered=True))

    def test_column_count_must_match(self):
        """Test that the column count must match."""
        actual = QueryResult(["a", "b"], [(1, 2)])
        expected = QueryResult(["a"], [(1,)])

        self.assertFalse(results_match(actual, expected, ordered=True))

    def test_numbers_compare_with_tolerance(self):
        """Test that the numbers compare with tolerance."""
        actual = QueryResult(["average"], [(2.5000001,)])
        expected = QueryResult(["average"], [(2.5,)])

        self.assertTrue(results_match(actual, expected, ordered=True))

    def test_row_count_must_match(self):
        """Test that the row count must match."""
        actual = QueryResult(["n"], [(1,)])
        expected = QueryResult(["n"], [(1,), (2,)])

        self.assertFalse(results_match(actual, expected, ordered=True))


class CurriculumTests(SimpleTestCase):
    """Test curriculum."""

    def test_curriculum_has_eight_lessons_in_order(self):
        """Test that the curriculum has eight lessons in order."""
        self.assertEqual(len(LESSONS), 8)
        self.assertEqual([lesson.order for lesson in LESSONS], list(range(1, 9)))
        self.assertEqual(len({lesson.slug for lesson in LESSONS}), 8)
        self.assertEqual(set(LESSONS_BY_SLUG), {lesson.slug for lesson in LESSONS})

    def test_levels_are_grouped_in_teaching_order(self):
        """Test that the levels are grouped in teaching order."""
        beginner = lessons_for_level("Beginner")
        intermediate = lessons_for_level("Intermediate")
        advanced = lessons_for_level("Advanced")

        self.assertEqual(len(beginner), 3)
        self.assertEqual(len(intermediate), 3)
        self.assertEqual(len(advanced), 2)
        self.assertEqual(
            [lesson.order for lesson in beginner + intermediate + advanced],
            list(range(1, 9)),
        )

    def test_every_reference_query_runs_and_returns_rows(self):
        """Test that the every reference query runs and returns rows."""
        for lesson in LESSONS:
            with self.subTest(lesson=lesson.slug):
                result = run_query(lesson.reference_sql)
                self.assertTrue(result.columns)
                self.assertTrue(result.rows)

    def test_next_lesson_follows_curriculum_order(self):
        """Test that the next lesson follows curriculum order."""
        self.assertEqual(next_lesson(LESSONS[0]), LESSONS[1])
        self.assertIsNone(next_lesson(LESSONS[-1]))

    def test_previous_lesson_follows_curriculum_order(self):
        """Test that the previous lesson follows curriculum order."""
        self.assertEqual(previous_lesson(LESSONS[1]), LESSONS[0])
        self.assertIsNone(previous_lesson(LESSONS[0]))

    def test_level_summaries_cover_every_level(self):
        """Test that every level has a short summary."""
        self.assertEqual(set(LEVEL_SUMMARIES), set(LEVELS))
        for summary in LEVEL_SUMMARIES.values():
            self.assertTrue(summary.strip())


class LessonProgressTests(TestCase):
    """Test lesson progress."""

    def setUp(self):
        """Set up the test data."""
        self.user = User.objects.create_user(
            username="learner",
            email="learner@example.com",
            password="Str0ngPass!234",
        )

    def test_progress_starts_empty(self):
        """Test that the progress starts empty."""
        progress = LessonProgress.objects.create(
            user=self.user, lesson_slug="select-columns"
        )

        self.assertEqual(progress.attempts, 0)
        self.assertIsNone(progress.completed_at)

    def test_one_progress_row_per_lesson(self):
        """Test that the one progress row per lesson."""
        LessonProgress.objects.create(user=self.user, lesson_slug="select-columns")

        with self.assertRaises(IntegrityError):
            LessonProgress.objects.create(user=self.user, lesson_slug="select-columns")


class LessonViewTests(TestCase):
    """Test lesson view."""

    def setUp(self):
        """Set up the test data."""
        self.learner = User.objects.create_user(
            username="learner",
            email="learner@example.com",
            password="Str0ngPass!234",
        )
        self.administrator = User.objects.create_user(
            username="admin1",
            email="admin1@example.com",
            password="Str0ngPass!234",
            role=User.Role.ADMINISTRATOR,
        )
        self.client.force_login(self.learner)

    def test_anonymous_user_is_sent_to_login(self):
        """Test that the anonymous user is sent to login."""
        self.client.logout()

        response = self.client.get(reverse("lesson_index"))

        self.assertRedirects(
            response, f"{reverse('login')}?next={reverse('lesson_index')}"
        )

    def test_administrator_cannot_open_lessons(self):
        """Test that the administrator cannot open lessons."""
        self.client.force_login(self.administrator)

        self.assertEqual(self.client.get(reverse("lesson_index")).status_code, 403)
        self.assertEqual(
            self.client.get(
                reverse("lesson_detail", args=["select-columns"])
            ).status_code,
            403,
        )

    def test_index_lists_all_lessons_and_levels(self):
        """Test that the index lists all lessons and levels."""
        response = self.client.get(reverse("lesson_index"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_lessons"], 8)
        self.assertEqual(response.context["completed_count"], 0)
        self.assertContains(response, "Beginner")
        self.assertContains(response, "Intermediate")
        self.assertContains(response, "Advanced")
        for lesson in LESSONS:
            self.assertContains(response, lesson.title)

    def test_index_marks_completed_and_current_lesson(self):
        """Test that the index marks completed and current lesson."""
        LessonProgress.objects.create(
            user=self.learner,
            lesson_slug="select-columns",
            completed_at=timezone.now(),
        )

        response = self.client.get(reverse("lesson_index"))

        self.assertEqual(response.context["completed_count"], 1)
        self.assertContains(response, "Completed")
        self.assertContains(response, "Next up")
        self.assertContains(response, "In progress")

    def test_index_has_lesson_search(self):
        """Test that the index has a lesson search field."""
        response = self.client.get(reverse("lesson_index"))

        self.assertContains(response, "Search lessons...")
        self.assertContains(response, "data-lesson-search")
        self.assertContains(response, "data-lesson-card")

    def test_index_marks_later_lessons_as_locked(self):
        """Test that later lessons are locked until prerequisites are done."""
        response = self.client.get(reverse("lesson_index"))

        self.assertContains(response, "Locked")
        self.assertContains(response, 'aria-disabled="true"')
        self.assertNotContains(
            response,
            f'href="{reverse("lesson_detail", args=["filter-rows"])}"',
        )

    def test_locked_lesson_detail_redirects_to_index(self):
        """Test that a locked lesson detail redirects to the index."""
        response = self.client.get(reverse("lesson_detail", args=["filter-rows"]))

        self.assertRedirects(response, reverse("lesson_index"))

    def test_locked_lesson_check_records_no_attempt(self):
        """Test that a locked lesson check records no attempt."""
        response = self.client.post(
            reverse("lesson_check", args=["filter-rows"]),
            {"sql": "SELECT first_name, last_name FROM students;"},
        )

        self.assertRedirects(response, reverse("lesson_index"))
        self.assertFalse(
            LessonProgress.objects.filter(
                user=self.learner, lesson_slug="filter-rows"
            ).exists()
        )

    def test_completing_a_lesson_unlocks_the_next(self):
        """Test that completing a lesson unlocks the next lesson."""
        LessonProgress.objects.create(
            user=self.learner,
            lesson_slug="select-columns",
            completed_at=timezone.now(),
        )

        response = self.client.get(reverse("lesson_detail", args=["filter-rows"]))

        self.assertEqual(response.status_code, 200)

    def test_detail_shows_task_starter_and_hint(self):
        """Test that the detail shows task starter and hint."""
        lesson = LESSONS_BY_SLUG["select-columns"]

        response = self.client.get(reverse("lesson_detail", args=[lesson.slug]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, escape(lesson.task))
        self.assertContains(response, escape(lesson.starter_sql))
        self.assertContains(response, escape(lesson.hint))

    def test_index_shows_progress_panel_legend_and_level_summaries(self):
        """Test that the index explains progress and levels."""
        response = self.client.get(reverse("lesson_index"))

        self.assertContains(response, "Lesson progress")
        self.assertContains(response, "Next up")
        self.assertContains(response, "Choose columns with SELECT")
        for label in ("In progress", "Locked"):
            self.assertContains(response, label)
        for summary in LEVEL_SUMMARIES.values():
            self.assertContains(response, summary)

    def test_detail_shows_position_attempts_and_schema(self):
        """Test that the detail shows position, attempts, and tables."""
        LessonProgress.objects.create(
            user=self.learner,
            lesson_slug="select-columns",
            completed_at=timezone.now(),
        )
        LessonProgress.objects.create(
            user=self.learner,
            lesson_slug="filter-rows",
            attempts=2,
        )

        response = self.client.get(reverse("lesson_detail", args=["filter-rows"]))

        self.assertContains(response, "Lesson 2 of 8")
        self.assertContains(response, "2 attempts")
        self.assertContains(response, "Tables you can use")
        self.assertContains(response, "students")
        self.assertContains(response, ">Previous</a>")
        self.assertContains(response, 'aria-disabled="true">Next</span>')
        self.assertNotContains(response, "Previous:")
        self.assertNotContains(response, "Next:")
        self.assertEqual(response.context["lesson_number"], 2)
        self.assertEqual(response.context["total_lessons"], 8)
        self.assertEqual(response.context["previous_lesson"], LESSONS[0])
        self.assertEqual(response.context["next_lesson"], LESSONS[2])
        self.assertEqual(len(response.context["database_schema"]), 3)

    def test_detail_has_editor_line_numbers_and_result_tabs(self):
        """Test that the lesson answer workspace has the shared controls."""
        LessonProgress.objects.create(
            user=self.learner,
            lesson_slug="select-columns",
            completed_at=timezone.now(),
        )

        response = self.client.get(reverse("lesson_detail", args=["filter-rows"]))

        self.assertContains(response, "data-sql-editor")
        self.assertContains(response, "data-sql-gutter")
        self.assertContains(response, "data-sql-highlight")
        self.assertContains(response, "data-result-tabs")
        self.assertContains(response, 'data-result-tab="results"')
        self.assertContains(response, 'data-result-tab="messages"')

    def test_lesson_result_reports_elapsed_time(self):
        """Test that a checked lesson stores elapsed time."""
        self.client.post(
            reverse("lesson_check", args=["select-columns"]),
            {"sql": "SELECT first_name, last_name FROM students;"},
        )

        detail = self.client.get(reverse("lesson_detail", args=["select-columns"]))
        result = detail.context["result"]

        self.assertIsInstance(result["elapsed_ms"], int)
        self.assertGreater(result["elapsed_ms"], 0)

    def test_reset_restores_the_starter_sql(self):
        """Test that reset clears the saved editor state."""
        detail_url = reverse("lesson_detail", args=["select-columns"])
        lesson = LESSONS_BY_SLUG["select-columns"]
        self.client.post(
            reverse("lesson_check", args=["select-columns"]),
            {"sql": "SELECT 1;"},
        )
        self.assertIn("lesson_sql_select-columns", self.client.session)

        response = self.client.get(f"{detail_url}?reset=1")

        self.assertRedirects(response, detail_url)
        self.assertNotIn("lesson_sql_select-columns", self.client.session)
        page = self.client.get(detail_url)
        self.assertContains(page, escape(lesson.starter_sql))

    def test_unknown_lesson_returns_404(self):
        """Test that the unknown lesson returns 404."""
        response = self.client.get(reverse("lesson_detail", args=["missing"]))

        self.assertEqual(response.status_code, 404)

    def test_get_check_redirects_without_attempt(self):
        """Test that the get check redirects without attempt."""
        response = self.client.get(reverse("lesson_check", args=["select-columns"]))

        self.assertRedirects(
            response, reverse("lesson_detail", args=["select-columns"])
        )
        self.assertFalse(LessonProgress.objects.exists())

    def test_correct_query_completes_lesson(self):
        """Test that the correct query completes lesson."""
        response = self.client.post(
            reverse("lesson_check", args=["select-columns"]),
            {"sql": "SELECT first_name, last_name FROM students;"},
        )

        self.assertRedirects(
            response, reverse("lesson_detail", args=["select-columns"])
        )
        progress = LessonProgress.objects.get(
            user=self.learner, lesson_slug="select-columns"
        )
        self.assertEqual(progress.attempts, 1)
        self.assertIsNotNone(progress.completed_at)

        detail = self.client.get(reverse("lesson_detail", args=["select-columns"]))
        self.assertContains(detail, "Completed")

    def test_unordered_lesson_accepts_a_different_row_order(self):
        """Test that the unordered lesson accepts a different row order."""
        response = self.client.post(
            reverse("lesson_check", args=["select-columns"]),
            {"sql": ("SELECT first_name, last_name FROM students ORDER BY last_name;")},
        )

        self.assertRedirects(
            response, reverse("lesson_detail", args=["select-columns"])
        )
        progress = LessonProgress.objects.get(
            user=self.learner, lesson_slug="select-columns"
        )
        self.assertIsNotNone(progress.completed_at)

    def test_wrong_query_does_not_complete(self):
        """Test that the wrong query does not complete."""
        response = self.client.post(
            reverse("lesson_check", args=["select-columns"]),
            {"sql": "SELECT first_name FROM students;"},
        )

        self.assertRedirects(
            response, reverse("lesson_detail", args=["select-columns"])
        )
        progress = LessonProgress.objects.get(
            user=self.learner, lesson_slug="select-columns"
        )
        self.assertEqual(progress.attempts, 1)
        self.assertIsNone(progress.completed_at)

        detail = self.client.get(reverse("lesson_detail", args=["select-columns"]))
        self.assertContains(detail, "Not quite yet")

    def test_attempts_increment_on_every_check(self):
        """Test that the attempts increment on every check."""
        url = reverse("lesson_check", args=["select-columns"])

        self.client.post(url, {"sql": "SELECT first_name FROM students;"})
        self.client.post(url, {"sql": "SELECT first_name FROM students;"})

        progress = LessonProgress.objects.get(
            user=self.learner, lesson_slug="select-columns"
        )
        self.assertEqual(progress.attempts, 2)

    def test_completion_timestamp_is_stable(self):
        """Test that the completion timestamp is stable."""
        url = reverse("lesson_check", args=["select-columns"])
        sql = "SELECT first_name, last_name FROM students;"

        self.client.post(url, {"sql": sql})
        progress = LessonProgress.objects.get(
            user=self.learner, lesson_slug="select-columns"
        )
        first_completion = progress.completed_at

        self.client.post(url, {"sql": sql})
        progress.refresh_from_db()

        self.assertEqual(progress.completed_at, first_completion)
        self.assertEqual(progress.attempts, 2)

    def test_invalid_sql_reports_error_without_completing(self):
        """Test that the invalid sql reports error without completing."""
        response = self.client.post(
            reverse("lesson_check", args=["select-columns"]),
            {"sql": "SELEC first_name FROM students;"},
            follow=True,
        )

        self.assertContains(response, "Only SELECT queries")
        progress = LessonProgress.objects.get(
            user=self.learner, lesson_slug="select-columns"
        )
        self.assertEqual(progress.attempts, 1)
        self.assertIsNone(progress.completed_at)

    def test_lesson_check_escapes_html_in_sql_and_error_text(self):
        """Test that the lesson check escapes html in sql and error text."""
        response = self.client.post(
            reverse("lesson_check", args=["select-columns"]),
            {"sql": 'SELECT * FROM "<script>alert(1)</script>"'},
            follow=True,
        )

        self.assertContains(response, "&lt;script&gt;alert(1)&lt;/script&gt;")
        self.assertNotContains(response, "<script>alert(1)</script>")
        progress = LessonProgress.objects.get(
            user=self.learner, lesson_slug="select-columns"
        )
        self.assertEqual(progress.attempts, 1)
        self.assertIsNone(progress.completed_at)


class AuthorizerTests(SimpleTestCase):
    """Test authorizer."""

    def test_attach_action_is_denied(self):
        """Test that the attach action is denied."""
        self.assertEqual(
            _authorizer(sqlite3.SQLITE_ATTACH, None, None, "other", None),
            sqlite3.SQLITE_DENY,
        )

    def test_detach_action_is_denied(self):
        """Test that the detach action is denied."""
        self.assertEqual(
            _authorizer(sqlite3.SQLITE_DETACH, None, None, "other", None),
            sqlite3.SQLITE_DENY,
        )

    def test_function_names_are_matched_case_insensitively(self):
        """Test that the function names are matched case insensitively."""
        self.assertEqual(
            _authorizer(sqlite3.SQLITE_FUNCTION, None, "COUNT", None, None),
            sqlite3.SQLITE_OK,
        )

    def test_missing_function_name_is_denied(self):
        """Test that the missing function name is denied."""
        self.assertEqual(
            _authorizer(sqlite3.SQLITE_FUNCTION, None, None, None, None),
            sqlite3.SQLITE_DENY,
        )


class LessonCheckCsrfTests(TestCase):
    """Test lesson check CSRF."""

    def setUp(self):
        """Set up the test data."""
        self.client = Client(enforce_csrf_checks=True)
        self.learner = User.objects.create_user(
            username="learner",
            email="learner@example.com",
            password="Str0ngPass!234",
        )
        self.client.force_login(self.learner)
        self.slug = "select-columns"
        self.sql = "SELECT first_name, last_name FROM students;"

    def test_check_rejects_post_without_token(self):
        """Test that the check rejects post without token."""
        response = self.client.post(
            reverse("lesson_check", args=[self.slug]), {"sql": self.sql}
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(LessonProgress.objects.exists())

    def test_check_rejects_invalid_token(self):
        """Test that the check rejects invalid token."""
        token = csrf_token_from_response(
            self.client.get(reverse("lesson_detail", args=[self.slug])),
            reverse("lesson_check", args=[self.slug]),
        )
        response = self.client.post(
            reverse("lesson_check", args=[self.slug]),
            {"sql": self.sql, "csrfmiddlewaretoken": f"invalid-{token}"},
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(LessonProgress.objects.exists())

    def test_check_accepts_valid_token(self):
        """Test that the check accepts valid token."""
        response = post_with_csrf_token(
            self.client,
            reverse("lesson_detail", args=[self.slug]),
            reverse("lesson_check", args=[self.slug]),
            {"sql": self.sql},
        )

        self.assertRedirects(response, reverse("lesson_detail", args=[self.slug]))
        progress = LessonProgress.objects.get(user=self.learner, lesson_slug=self.slug)
        self.assertEqual(progress.attempts, 1)
        self.assertIsNotNone(progress.completed_at)


class LessonProgressIntegrityTests(TestCase):
    """Test lesson progress integrity."""

    def setUp(self):
        """Set up the test data."""
        self.user = User.objects.create_user(
            username="integrity-learner",
            email="integrity-learner@example.com",
            password="Str0ngPass!234",
        )

    def test_unknown_lesson_slug_is_rejected_at_database_level(self):
        """Test that the unknown lesson slug is rejected at database level."""
        with self.assertRaises(IntegrityError), transaction.atomic():
            LessonProgress.objects.create(
                user=self.user,
                lesson_slug="not-a-lesson",
            )

    def test_every_curriculum_slug_is_accepted(self):
        """Test that the every curriculum slug is accepted."""
        for lesson in LESSONS:
            with self.subTest(lesson=lesson.slug):
                LessonProgress.objects.create(
                    user=self.user,
                    lesson_slug=lesson.slug,
                )

        self.assertEqual(
            LessonProgress.objects.filter(user=self.user).count(), len(LESSONS)
        )

    def test_completed_progress_index_is_declared(self):
        """Test that the completed progress index is declared."""
        index = next(
            index
            for index in LessonProgress._meta.indexes
            if index.name == "lessonprogress_done_idx"
        )

        self.assertEqual(index.fields, ["user", "completed_at"])
        with connection.cursor() as cursor:
            constraints = connection.introspection.get_constraints(
                cursor, LessonProgress._meta.db_table
            )
        self.assertIn("lessonprogress_done_idx", constraints)
