from datetime import timedelta
from typing import ClassVar
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db.models import PositiveIntegerField
from django.db.models.query import QuerySet
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from dashboard.forms import AdminUserCreateForm, AdminUserEditForm
from dashboard.models import QueryHistory, SavedQuery
from dashboard.views import _is_last_active_administrator
from lessons.curriculum import LESSONS
from lessons.models import LessonProgress
from sqlplayground.test_helpers import csrf_token_from_response, post_with_csrf_token

User = get_user_model()


class DashboardAccessTests(TestCase):
    """Test dashboard access."""

    def setUp(self):
        """Set up the test data."""
        self.learner = User.objects.create_user(
            username="learner1",
            email="learner1@example.com",
            password="Str0ngPass!234",
            first_name="Learner",
            last_name="One",
        )
        self.administrator = User.objects.create_user(
            username="admin1",
            email="admin1@example.com",
            password="Str0ngPass!234",
            first_name="Admin",
            last_name="One",
            role=User.Role.ADMINISTRATOR,
        )

    def test_anonymous_user_is_sent_to_login_from_learner_dashboard(self):
        """Test that the anonymous user is sent to login from learner dashboard."""
        response = self.client.get(reverse("learner_dashboard"))

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(reverse("login")))

    def test_anonymous_user_is_sent_to_login_from_administrator_dashboard(self):
        """Test that the anonymous user is sent to login from administrator dashboard."""
        response = self.client.get(reverse("administrator_dashboard"))

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(reverse("login")))

    def test_learner_can_open_learner_dashboard(self):
        """Test that the learner can open learner dashboard."""
        self.client.force_login(self.learner)

        response = self.client.get(reverse("learner_dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "dashboard/learner_dashboard.html")

    def test_learner_cannot_open_administrator_dashboard(self):
        """Test that the learner cannot open administrator dashboard."""
        self.client.force_login(self.learner)

        response = self.client.get(reverse("administrator_dashboard"))

        self.assertEqual(response.status_code, 403)
        self.assertTemplateUsed(response, "403.html")

    def test_administrator_can_open_administrator_dashboard(self):
        """Test that the administrator can open administrator dashboard."""
        self.client.force_login(self.administrator)

        response = self.client.get(reverse("administrator_dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "dashboard/administrator_dashboard.html")

    def test_administrator_cannot_open_learner_dashboard(self):
        """Test that the administrator cannot open learner dashboard."""
        self.client.force_login(self.administrator)

        response = self.client.get(reverse("learner_dashboard"))

        self.assertEqual(response.status_code, 403)

    def test_learner_dashboard_shows_one_progress_panel(self):
        """Test that the learner dashboard has one progress panel."""
        self.client.force_login(self.learner)

        response = self.client.get(reverse("learner_dashboard"))

        self.assertContains(response, "Welcome back, Learner One!")
        self.assertContains(response, "Lesson progress")
        self.assertContains(response, "0 of 8 lessons completed")
        self.assertContains(response, "Continue Lesson")
        self.assertContains(response, "progress-ring")
        self.assertContains(response, "Saved Queries")
        self.assertContains(response, "Queries Run")
        self.assertNotContains(response, "Learner Dashboard")
        self.assertNotContains(response, "Your progress")
        self.assertNotContains(response, "Overall lesson progress")
        self.assertNotContains(response, "Continue learning")
        self.assertNotContains(response, ">Open lessons<")
        self.assertNotIn("sample_database_count", response.context)

    def test_learner_dashboard_offers_the_sandbox_after_all_lessons(self):
        """Test that a finished learner is sent to the sandbox."""
        for lesson in LESSONS:
            LessonProgress.objects.create(
                user=self.learner,
                lesson_slug=lesson.slug,
                completed_at=timezone.now(),
            )
        self.client.force_login(self.learner)

        response = self.client.get(reverse("learner_dashboard"))

        self.assertContains(response, "Open sandbox")
        self.assertNotContains(response, "Continue lesson")

    def test_dashboard_redirect_sends_learner_to_learner_dashboard(self):
        """Test that the dashboard redirect sends learner to learner dashboard."""
        self.client.force_login(self.learner)

        response = self.client.get(reverse("dashboard"))

        self.assertRedirects(response, reverse("learner_dashboard"))

    def test_dashboard_redirect_sends_administrator_to_administrator_dashboard(self):
        """Test that the dashboard redirect sends administrator to administrator dashboard."""
        self.client.force_login(self.administrator)

        response = self.client.get(reverse("dashboard"))

        self.assertRedirects(response, reverse("administrator_dashboard"))

    def test_superuser_is_always_an_administrator(self):
        """Test that the superuser is always an administrator."""
        superuser = User.objects.create_superuser(
            username="root",
            email="root@example.com",
            password="Str0ngPass!234",
        )

        self.assertEqual(superuser.role, User.Role.ADMINISTRATOR)


class AdministratorDashboardContentTests(TestCase):
    """Test administrator dashboard content."""

    def setUp(self):
        """Set up the test data."""
        self.administrator = User.objects.create_user(
            username="admin1",
            email="admin1@example.com",
            password="Str0ngPass!234",
            role=User.Role.ADMINISTRATOR,
        )
        User.objects.create_user(
            username="learner1",
            email="learner1@example.com",
            password="Str0ngPass!234",
        )
        self.client.force_login(self.administrator)

    def test_dashboard_shows_active_account_totals(self):
        """Test that the dashboard shows active account totals."""
        response = self.client.get(reverse("administrator_dashboard"))

        self.assertEqual(response.context["total_learners"], 1)
        self.assertEqual(response.context["total_administrators"], 1)
        self.assertNotIn("total_users", response.context)
        self.assertContains(response, "Recent Registrations")
        self.assertContains(response, reverse("manage_users"))
        self.assertNotContains(response, "Total accounts")
        self.assertNotContains(response, "Administrator tools")
        self.assertNotContains(response, "Role reminder")
        self.assertNotContains(response, "Django admin")

    def test_dashboard_uses_shared_admin_page_head(self):
        """Test that the admin dashboard uses the shared page head style."""
        response = self.client.get(reverse("administrator_dashboard"))

        self.assertContains(response, "Administration")
        self.assertContains(response, "System overview")
        self.assertContains(response, "Manage Users")
        self.assertContains(response, "Recent Registrations")


class UserManagementAccessTests(TestCase):
    """Test user management access."""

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

    def test_anonymous_user_is_sent_to_login_from_manage_users(self):
        """Test that the anonymous user is sent to login from manage users."""
        response = self.client.get(reverse("manage_users"))

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(reverse("login")))

    def test_learner_cannot_open_manage_users(self):
        """Test that the learner cannot open manage users."""
        self.client.force_login(self.learner)

        response = self.client.get(reverse("manage_users"))

        self.assertEqual(response.status_code, 403)

    def test_administrator_can_open_manage_users(self):
        """Test that the administrator can open manage users."""
        self.client.force_login(self.administrator)

        response = self.client.get(reverse("manage_users"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "dashboard/manage_users.html")
        self.assertContains(response, "Manage Users")
        self.assertContains(response, "Create User")


class UserManagementTests(TestCase):
    """Test user management."""

    def setUp(self):
        """Set up the test data."""
        self.administrator = User.objects.create_user(
            username="admin1",
            email="admin1@example.com",
            password="Str0ngPass!234",
            role=User.Role.ADMINISTRATOR,
        )
        self.learner = User.objects.create_user(
            username="learner1",
            email="learner1@example.com",
            password="Str0ngPass!234",
            first_name="Learner",
            last_name="One",
        )
        self.client.force_login(self.administrator)

    def test_manage_users_lists_accounts(self):
        """Test that the manage users lists accounts."""
        response = self.client.get(reverse("manage_users"))

        self.assertContains(response, "admin1@example.com")
        self.assertContains(response, "learner1@example.com")
        self.assertContains(response, "learner1")
        self.assertContains(response, "2 accounts")

    def test_search_filters_accounts(self):
        """Test that the search filters accounts."""
        response = self.client.get(reverse("manage_users"), {"q": "learner1"})

        self.assertContains(response, "learner1@example.com")
        self.assertNotContains(response, "admin1@example.com")
        self.assertContains(response, "1 account")

    def test_role_filter_limits_accounts(self):
        """Test that the role filter limits accounts."""
        response = self.client.get(reverse("manage_users"), {"role": "LEARNER"})

        self.assertContains(response, "learner1@example.com")
        self.assertNotContains(response, "admin1@example.com")

    def test_status_filter_limits_accounts(self):
        """Test that the status filter limits accounts."""
        User.objects.create_user(
            username="inactive1",
            email="inactive1@example.com",
            password="Str0ngPass!234",
            is_active=False,
        )

        response = self.client.get(reverse("manage_users"), {"status": "inactive"})

        self.assertContains(response, "inactive1@example.com")
        self.assertNotContains(response, "learner1@example.com")
        self.assertNotContains(response, "admin1@example.com")

    def test_create_user_creates_an_account(self):
        """Test that the create user creates an account."""
        response = self.client.post(
            reverse("user_create"),
            {
                "username": "newuser",
                "first_name": "New",
                "last_name": "User",
                "email": "newuser@example.com",
                "role": User.Role.LEARNER,
                "is_active": "on",
                "password1": "Str0ngPass!234",
                "password2": "Str0ngPass!234",
            },
        )

        self.assertRedirects(response, reverse("manage_users"))
        account = User.objects.get(username="newuser")
        self.assertEqual(account.email, "newuser@example.com")
        self.assertTrue(account.check_password("Str0ngPass!234"))

    def test_edit_user_updates_role_and_status(self):
        """Test that the edit user updates role and status."""
        response = self.client.post(
            reverse("user_edit", args=[self.learner.pk]),
            {
                "username": "learner1",
                "first_name": "Learner",
                "last_name": "One",
                "email": "learner1@example.com",
                "role": User.Role.ADMINISTRATOR,
            },
        )

        self.assertRedirects(response, reverse("manage_users"))
        self.learner.refresh_from_db()
        self.assertEqual(self.learner.role, User.Role.ADMINISTRATOR)
        self.assertFalse(self.learner.is_active)

    def test_self_edit_cannot_demote_or_deactivate_own_account(self):
        """Test that the self edit cannot demote or deactivate own account."""
        response = self.client.post(
            reverse("user_edit", args=[self.administrator.pk]),
            {
                "username": "admin1",
                "first_name": "Admin",
                "last_name": "One",
                "email": "admin1@example.com",
                "role": User.Role.LEARNER,
            },
        )

        self.assertRedirects(response, reverse("manage_users"))
        self.administrator.refresh_from_db()
        self.assertEqual(self.administrator.role, User.Role.ADMINISTRATOR)
        self.assertTrue(self.administrator.is_active)

    def test_password_change_updates_the_account_password(self):
        """Test that the password change updates the account password."""
        response = self.client.post(
            reverse("user_password", args=[self.learner.pk]),
            {
                "password1": "N3wStr0ngPass!",
                "password2": "N3wStr0ngPass!",
            },
        )

        self.assertRedirects(response, reverse("user_edit", args=[self.learner.pk]))
        self.learner.refresh_from_db()
        self.assertTrue(self.learner.check_password("N3wStr0ngPass!"))

    def test_delete_user_removes_the_account(self):
        """Test that the delete user removes the account."""
        response = self.client.post(reverse("user_delete", args=[self.learner.pk]))

        self.assertRedirects(response, reverse("manage_users"))
        self.assertFalse(User.objects.filter(pk=self.learner.pk).exists())

    def test_administrator_cannot_delete_own_account(self):
        """Test that the administrator cannot delete own account."""
        response = self.client.post(
            reverse("user_delete", args=[self.administrator.pk])
        )

        self.assertRedirects(response, reverse("manage_users"))
        self.assertTrue(User.objects.filter(pk=self.administrator.pk).exists())

    def test_create_user_rejects_case_variant_username(self):
        """Test that the create user rejects case variant username."""
        response = self.client.post(
            reverse("user_create"),
            {
                "username": "LEARNER1",
                "first_name": "New",
                "last_name": "User",
                "email": "newuser@example.com",
                "role": User.Role.LEARNER,
                "is_active": "on",
                "password1": "Str0ngPass!234",
                "password2": "Str0ngPass!234",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("username", response.context["form"].errors)
        self.assertFalse(User.objects.filter(email="newuser@example.com").exists())

    def test_create_user_rejects_case_variant_email(self):
        """Test that the create user rejects case variant email."""
        response = self.client.post(
            reverse("user_create"),
            {
                "username": "newuser",
                "first_name": "New",
                "last_name": "User",
                "email": "LEARNER1@example.com",
                "role": User.Role.LEARNER,
                "is_active": "on",
                "password1": "Str0ngPass!234",
                "password2": "Str0ngPass!234",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "An account already uses this email.")
        self.assertFalse(User.objects.filter(username="newuser").exists())

    def test_edit_user_rejects_case_variant_username(self):
        """Test that the edit user rejects case variant username."""
        response = self.client.post(
            reverse("user_edit", args=[self.learner.pk]),
            {
                "username": "ADMIN1",
                "first_name": "Learner",
                "last_name": "One",
                "email": "learner1@example.com",
                "role": User.Role.LEARNER,
                "is_active": "on",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("username", response.context["form"].errors)
        self.learner.refresh_from_db()
        self.assertEqual(self.learner.username, "learner1")

    def test_edit_user_rejects_case_variant_email(self):
        """Test that the edit user rejects case variant email."""
        response = self.client.post(
            reverse("user_edit", args=[self.learner.pk]),
            {
                "username": "learner1",
                "first_name": "Learner",
                "last_name": "One",
                "email": "ADMIN1@example.com",
                "role": User.Role.LEARNER,
                "is_active": "on",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "An account already uses this email.")
        self.learner.refresh_from_db()
        self.assertEqual(self.learner.email, "learner1@example.com")

    def test_edit_user_accepts_own_case_variant_identifiers(self):
        """Test that the edit user accepts own case variant identifiers."""
        response = self.client.post(
            reverse("user_edit", args=[self.learner.pk]),
            {
                "username": "LEARNER1",
                "first_name": "Learner",
                "last_name": "One",
                "email": "LEARNER1@example.com",
                "role": User.Role.LEARNER,
                "is_active": "on",
            },
        )

        self.assertRedirects(response, reverse("manage_users"))
        self.learner.refresh_from_db()
        self.assertEqual(self.learner.username, "LEARNER1")
        self.assertEqual(self.learner.email, "learner1@example.com")


class PaginationTests(TestCase):
    """Test pagination."""

    def setUp(self):
        """Set up the test data."""
        self.learner = User.objects.create_user(
            username="learner",
            email="learner@example.com",
            password="Str0ngPass!234",
        )
        self.other = User.objects.create_user(
            username="other",
            email="other@example.com",
            password="Str0ngPass!234",
        )
        self.administrator = User.objects.create_user(
            username="admin",
            email="admin@example.com",
            password="Str0ngPass!234",
            role=User.Role.ADMINISTRATOR,
        )
        for index in range(3):
            SavedQuery.objects.create(
                user=self.other, title=f"Theirs {index}", sql="SELECT 2;"
            )
            QueryHistory.objects.create(user=self.other, sql="SELECT 999;")
        for index in range(25):
            SavedQuery.objects.create(
                user=self.learner, title=f"Mine {index}", sql="SELECT 1;"
            )
            QueryHistory.objects.create(user=self.learner, sql=f"SELECT {index};")
        self.client.force_login(self.learner)

    def test_saved_query_list_pages_are_boundary_correct_and_user_scoped(self):
        """Test that the saved query list pages are boundary correct and user scoped."""
        first = self.client.get(reverse("saved_query_list"))
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.context["page_obj"].paginator.count, 25)
        self.assertEqual(len(first.context["page_obj"].object_list), 10)
        self.assertTrue(first.context["page_obj"].has_next())
        self.assertNotContains(first, "Theirs 0")

        second = self.client.get(reverse("saved_query_list"), {"page": 2})
        self.assertEqual(second.context["page_obj"].number, 2)
        self.assertEqual(len(second.context["page_obj"].object_list), 10)
        self.assertNotContains(second, "Theirs 0")

        third = self.client.get(reverse("saved_query_list"), {"page": 3})
        self.assertEqual(len(third.context["page_obj"].object_list), 5)
        self.assertFalse(third.context["page_obj"].has_next())
        self.assertNotContains(third, "Theirs 0")

    def test_saved_query_list_handles_invalid_page_numbers(self):
        """Test that the saved query list handles invalid page numbers."""
        out_of_range = self.client.get(reverse("saved_query_list"), {"page": 999})
        self.assertEqual(out_of_range.status_code, 200)
        self.assertEqual(out_of_range.context["page_obj"].number, 3)
        self.assertEqual(len(out_of_range.context["page_obj"].object_list), 5)

        malformed = self.client.get(reverse("saved_query_list"), {"page": "abc"})
        self.assertEqual(malformed.status_code, 200)
        self.assertEqual(malformed.context["page_obj"].number, 1)

    def test_saved_query_list_preserves_query_parameters(self):
        """Test that the saved query list preserves query parameters."""
        response = self.client.get(
            reverse("saved_query_list"), {"view": "compact", "page": 2}
        )

        self.assertEqual(response.context["querystring"], "view=compact")
        self.assertContains(response, "view=compact")
        self.assertEqual(len(response.context["saved_queries"].object_list), 10)

    def test_query_history_page_is_paginated_and_user_scoped(self):
        """Test that the query history page is paginated and user scoped."""
        first = self.client.get(reverse("query_history_list"))
        self.assertEqual(first.status_code, 200)
        self.assertTemplateUsed(first, "dashboard/history.html")
        self.assertEqual(first.context["page_obj"].paginator.count, 25)
        self.assertEqual(len(first.context["page_obj"].object_list), 10)
        self.assertNotContains(first, "SELECT 999;")

        last = self.client.get(reverse("query_history_list"), {"page": 3})
        self.assertEqual(len(last.context["page_obj"].object_list), 5)
        self.assertFalse(last.context["page_obj"].has_next())
        self.assertNotContains(last, "SELECT 999;")

    def test_query_history_page_handles_invalid_page_numbers(self):
        """Test that the query history page handles invalid page numbers."""
        out_of_range = self.client.get(reverse("query_history_list"), {"page": 999})
        self.assertEqual(out_of_range.status_code, 200)
        self.assertEqual(out_of_range.context["page_obj"].number, 3)

        malformed = self.client.get(reverse("query_history_list"), {"page": "abc"})
        self.assertEqual(malformed.status_code, 200)
        self.assertEqual(malformed.context["page_obj"].number, 1)

    def test_query_history_page_shows_empty_state(self):
        """Test that the query history page shows empty state."""
        empty_user = User.objects.create_user(
            username="empty",
            email="empty@example.com",
            password="Str0ngPass!234",
        )
        self.client.force_login(empty_user)

        response = self.client.get(reverse("query_history_list"))

        self.assertEqual(response.context["page_obj"].paginator.count, 0)
        self.assertContains(response, "No query history yet.")

    def test_manage_users_ordering_breaks_date_ties_by_pk(self):
        """Test that the manage users ordering breaks date ties by pk."""
        shared_date = timezone.now()
        for index in range(1, 4):
            User.objects.create_user(
                username=f"tie{index}",
                email=f"tie{index}@example.com",
                password="Str0ngPass!234",
                date_joined=shared_date,
            )
        self.client.force_login(self.administrator)

        response = self.client.get(reverse("manage_users"))
        usernames = [user.username for user in response.context["page_obj"].object_list]

        self.assertLess(usernames.index("tie3"), usernames.index("tie2"))
        self.assertLess(usernames.index("tie2"), usernames.index("tie1"))

    def test_manage_users_preserves_filters_across_pages(self):
        """Test that the manage users preserves filters across pages."""
        self.client.force_login(self.administrator)
        for index in range(25):
            User.objects.create_user(
                username=f"filtered{index}",
                email=f"filtered{index}@example.com",
                password="Str0ngPass!234",
            )

        response = self.client.get(
            reverse("manage_users"),
            {"q": "filtered", "role": "LEARNER", "page": 2},
        )

        self.assertEqual(response.context["page_obj"].number, 2)
        self.assertIn("q=filtered", response.context["querystring"])
        self.assertIn("role=LEARNER", response.context["querystring"])
        self.assertNotIn("page=", response.context["querystring"])
        self.assertContains(response, "q=filtered")


class QueryCountRegressionTests(TestCase):
    """Test query count regression."""

    def setUp(self):
        """Set up the test data."""
        self.learner = User.objects.create_user(
            username="learner",
            email="learner@example.com",
            password="Str0ngPass!234",
        )
        self.administrator = User.objects.create_user(
            username="admin",
            email="admin@example.com",
            password="Str0ngPass!234",
            role=User.Role.ADMINISTRATOR,
        )
        for index in range(5):
            SavedQuery.objects.create(
                user=self.learner, title=f"Query {index}", sql="SELECT 1;"
            )
            QueryHistory.objects.create(
                user=self.learner, sql="SELECT 1;", status="success"
            )
            User.objects.create_user(
                username=f"user{index}",
                email=f"user{index}@example.com",
                password="Str0ngPass!234",
            )

    def test_learner_dashboard_query_count(self):
        """Test that the learner dashboard query count."""
        self.client.force_login(self.learner)

        with self.assertNumQueries(5):
            response = self.client.get(reverse("learner_dashboard"))

        self.assertEqual(response.status_code, 200)

    def test_administrator_dashboard_query_count(self):
        """Test that the administrator dashboard query count."""
        self.client.force_login(self.administrator)

        with self.assertNumQueries(4):
            response = self.client.get(reverse("administrator_dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_learners"], 6)
        self.assertEqual(response.context["total_administrators"], 1)

    def test_saved_query_list_query_count(self):
        """Test that the saved query list query count."""
        self.client.force_login(self.learner)

        with self.assertNumQueries(4):
            response = self.client.get(reverse("saved_query_list"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["saved_queries"]), 5)

    def test_sandbox_query_history_query_count(self):
        """Test that the sandbox query history query count."""
        self.client.force_login(self.learner)

        with self.assertNumQueries(4):
            response = self.client.get(reverse("sandbox"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["query_history"]), 5)

    def test_sandbox_history_user_is_already_loaded(self):
        """Test that the sandbox history user is already loaded."""
        self.client.force_login(self.learner)
        response = self.client.get(reverse("sandbox"))
        histories = list(response.context["query_history"])

        with self.assertNumQueries(0):
            rendered = [str(item) for item in histories]

        self.assertTrue(all(text.startswith("learner: ") for text in rendered))

    def test_manage_users_query_count(self):
        """Test that the manage users query count."""
        self.client.force_login(self.administrator)

        with self.assertNumQueries(4):
            response = self.client.get(reverse("manage_users"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_count"], 7)
        self.assertEqual(len(response.context["page_obj"].object_list), 7)


class AdminContactNumberFormTests(TestCase):
    """Test admin contact number form."""

    CONTACT_ERROR = "Enter a valid contact number (7-15 digits, optional leading +)."

    def setUp(self):
        """Set up the test data."""
        self.target = User.objects.create_user(
            username="learner1",
            email="learner1@example.com",
            password="Str0ngPass!234",
        )
        self.create_data = {
            "username": "newuser",
            "first_name": "New",
            "last_name": "User",
            "email": "newuser@example.com",
            "contact_number": "+639171234567",
            "role": User.Role.LEARNER,
            "is_active": "on",
            "password1": "Str0ngPass!234",
            "password2": "Str0ngPass!234",
        }
        self.edit_data = {
            "username": "learner1",
            "first_name": "Learner",
            "last_name": "One",
            "email": "learner1@example.com",
            "contact_number": "+639171234567",
            "role": User.Role.LEARNER,
            "is_active": "on",
        }

    def test_create_form_accepts_a_valid_contact_number(self):
        """Test that the create form accepts a valid contact number."""
        form = AdminUserCreateForm(self.create_data)

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["contact_number"], "+639171234567")

    def test_create_form_rejects_an_invalid_contact_number(self):
        """Test that the create form rejects an invalid contact number."""
        form = AdminUserCreateForm({**self.create_data, "contact_number": "abc123"})

        self.assertFalse(form.is_valid())
        self.assertEqual(form.errors["contact_number"], [self.CONTACT_ERROR])

    def test_edit_form_accepts_a_valid_contact_number(self):
        """Test that the edit form accepts a valid contact number."""
        form = AdminUserEditForm(self.edit_data, instance=self.target)

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().contact_number, "+639171234567")

    def test_edit_form_rejects_an_invalid_contact_number(self):
        """Test that the edit form rejects an invalid contact number."""
        form = AdminUserEditForm(
            {**self.edit_data, "contact_number": "123"}, instance=self.target
        )

        self.assertFalse(form.is_valid())
        self.assertEqual(form.errors["contact_number"], [self.CONTACT_ERROR])


class AdminUserFormUniquenessTests(TestCase):
    """Test admin user form uniqueness."""

    def setUp(self):
        """Set up the test data."""
        self.target = User.objects.create_user(
            username="learner1",
            email="learner1@example.com",
            password="Str0ngPass!234",
        )
        self.other = User.objects.create_user(
            username="admin1",
            email="admin1@example.com",
            password="Str0ngPass!234",
            role=User.Role.ADMINISTRATOR,
        )
        self.create_data = {
            "username": "newuser",
            "first_name": "New",
            "last_name": "User",
            "email": "newuser@example.com",
            "role": User.Role.LEARNER,
            "is_active": "on",
            "password1": "Str0ngPass!234",
            "password2": "Str0ngPass!234",
        }
        self.edit_data = {
            "username": "learner1",
            "first_name": "Learner",
            "last_name": "One",
            "email": "learner1@example.com",
            "role": User.Role.LEARNER,
            "is_active": "on",
        }

    def test_create_form_rejects_case_variant_username(self):
        """Test that the create form rejects case variant username."""
        form = AdminUserCreateForm({**self.create_data, "username": "ADMIN1"})

        self.assertFalse(form.is_valid())
        self.assertEqual(form.errors["username"], ["This username is already taken."])

    def test_create_form_rejects_case_variant_email(self):
        """Test that the create form rejects case variant email."""
        form = AdminUserCreateForm({**self.create_data, "email": "ADMIN1@example.com"})

        self.assertFalse(form.is_valid())
        self.assertEqual(
            form.errors["email"],
            ["An account already uses this email."],
        )

    def test_create_form_accepts_a_new_email(self):
        """Test that the create form accepts a new email."""
        form = AdminUserCreateForm(self.create_data)

        self.assertTrue(form.is_valid(), form.errors)

    def test_edit_form_rejects_case_variant_username(self):
        """Test that the edit form rejects case variant username."""
        form = AdminUserEditForm(
            {**self.edit_data, "username": "ADMIN1"}, instance=self.target
        )

        self.assertFalse(form.is_valid())
        self.assertEqual(form.errors["username"], ["This username is already taken."])

    def test_edit_form_rejects_case_variant_email(self):
        """Test that the edit form rejects case variant email."""
        form = AdminUserEditForm(
            {**self.edit_data, "email": "ADMIN1@example.com"},
            instance=self.target,
        )

        self.assertFalse(form.is_valid())
        self.assertEqual(
            form.errors["email"],
            ["An account already uses this email."],
        )

    def test_edit_form_allows_the_accounts_own_case_variant_identifiers(self):
        """Test that the edit form allows the accounts own case variant identifiers."""
        form = AdminUserEditForm(
            {
                **self.edit_data,
                "username": "LEARNER1",
                "email": "LEARNER1@example.com",
            },
            instance=self.target,
        )

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["email"], "learner1@example.com")


class AdminUserFormNormalizationTests(TestCase):
    """Test admin user form normalization."""

    def setUp(self):
        """Set up the test data."""
        self.target = User.objects.create_user(
            username="learner1",
            email="learner1@example.com",
            password="Str0ngPass!234",
        )

    def test_create_form_strips_whitespace_and_preserves_username_case(self):
        """Test that the create form strips whitespace and preserves username case."""
        form = AdminUserCreateForm(
            {
                "username": "  NewUser  ",
                "first_name": "New",
                "last_name": "User",
                "email": "  New.User@Example.com  ",
                "role": User.Role.LEARNER,
                "is_active": "on",
                "password1": "Str0ngPass!234",
                "password2": "Str0ngPass!234",
            }
        )

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["username"], "NewUser")
        self.assertEqual(form.cleaned_data["email"], "new.user@example.com")

    def test_edit_form_strips_whitespace_and_preserves_username_case(self):
        """Test that the edit form strips whitespace and preserves username case."""
        form = AdminUserEditForm(
            {
                "username": "  LEARNER1  ",
                "first_name": "Learner",
                "last_name": "One",
                "email": "  LEARNER1@EXAMPLE.COM  ",
                "role": User.Role.LEARNER,
                "is_active": "on",
            },
            instance=self.target,
        )

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["username"], "LEARNER1")
        self.assertEqual(form.cleaned_data["email"], "learner1@example.com")


class SavedQueryFormPrefillTests(TestCase):
    """Test that the save query form accepts SQL from the sandbox."""

    def setUp(self):
        """Set up the test data."""
        self.learner = User.objects.create_user(
            username="prefill",
            email="prefill@example.com",
            password="Str0ngPass!234",
        )
        self.client.force_login(self.learner)

    def test_create_form_prefills_sql_from_the_query_string(self):
        """Test that the SQL query string fills the form."""
        response = self.client.get(
            reverse("saved_query_create"),
            {"sql": "SELECT * FROM students;"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "SELECT * FROM students;")
        self.assertEqual(response.context["prefill_sql"], "SELECT * FROM students;")


class SavedQueryCsrfTests(TestCase):
    """Test saved query CSRF."""

    def setUp(self):
        """Set up the test data."""
        self.client = Client(enforce_csrf_checks=True)
        self.learner = User.objects.create_user(
            username="learner1",
            email="learner1@example.com",
            password="Str0ngPass!234",
        )
        self.client.force_login(self.learner)
        self.saved_query = SavedQuery.objects.create(
            user=self.learner,
            title="All students",
            sql="SELECT * FROM students;",
        )

    def test_create_rejects_post_without_token(self):
        """Test that the create rejects post without token."""
        response = self.client.post(
            reverse("saved_query_create"),
            {"title": "Courses", "sql": "SELECT * FROM courses;"},
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(SavedQuery.objects.filter(user=self.learner).count(), 1)

    def test_create_rejects_invalid_token(self):
        """Test that the create rejects invalid token."""
        url = reverse("saved_query_create")
        token = csrf_token_from_response(self.client.get(url), url)
        response = self.client.post(
            reverse("saved_query_create"),
            {
                "title": "Courses",
                "sql": "SELECT * FROM courses;",
                "csrfmiddlewaretoken": f"invalid-{token}",
            },
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(SavedQuery.objects.filter(user=self.learner).count(), 1)

    def test_create_accepts_valid_token(self):
        """Test that the create accepts valid token."""
        url = reverse("saved_query_create")
        response = post_with_csrf_token(
            self.client,
            url,
            url,
            {"title": "Courses", "sql": "SELECT * FROM courses;"},
        )

        created = SavedQuery.objects.get(user=self.learner, title="Courses")
        self.assertRedirects(response, reverse("saved_query_detail", args=[created.pk]))
        self.assertEqual(created.sql, "SELECT * FROM courses;")
        self.assertEqual(SavedQuery.objects.filter(user=self.learner).count(), 2)

    def test_edit_rejects_post_without_token(self):
        """Test that the edit rejects post without token."""
        response = self.client.post(
            reverse("saved_query_edit", args=[self.saved_query.pk]),
            {"title": "Renamed", "sql": "SELECT 1;"},
        )

        self.assertEqual(response.status_code, 403)
        self.saved_query.refresh_from_db()
        self.assertEqual(self.saved_query.title, "All students")
        self.assertEqual(self.saved_query.sql, "SELECT * FROM students;")

    def test_edit_accepts_valid_token(self):
        """Test that the edit accepts valid token."""
        url = reverse("saved_query_edit", args=[self.saved_query.pk])
        response = post_with_csrf_token(
            self.client,
            url,
            url,
            {"title": "Renamed", "sql": "SELECT 1;"},
        )

        self.assertRedirects(
            response, reverse("saved_query_detail", args=[self.saved_query.pk])
        )
        self.saved_query.refresh_from_db()
        self.assertEqual(self.saved_query.title, "Renamed")
        self.assertEqual(self.saved_query.sql, "SELECT 1;")

    def test_delete_rejects_post_without_token(self):
        """Test that the delete rejects post without token."""
        response = self.client.post(
            reverse("saved_query_delete", args=[self.saved_query.pk])
        )

        self.assertEqual(response.status_code, 403)
        self.assertTrue(SavedQuery.objects.filter(pk=self.saved_query.pk).exists())

    def test_delete_accepts_valid_token(self):
        """Test that the delete accepts valid token."""
        response = post_with_csrf_token(
            self.client,
            reverse("saved_query_detail", args=[self.saved_query.pk]),
            reverse("saved_query_delete", args=[self.saved_query.pk]),
            {},
        )

        self.assertRedirects(response, reverse("saved_query_list"))
        self.assertFalse(SavedQuery.objects.filter(pk=self.saved_query.pk).exists())


class UserManagementCsrfTests(TestCase):
    """Test user management CSRF."""

    def setUp(self):
        """Set up the test data."""
        self.client = Client(enforce_csrf_checks=True)
        self.administrator = User.objects.create_user(
            username="admin1",
            email="admin1@example.com",
            password="Str0ngPass!234",
            role=User.Role.ADMINISTRATOR,
        )
        self.learner = User.objects.create_user(
            username="learner1",
            email="learner1@example.com",
            password="Str0ngPass!234",
            first_name="Learner",
            last_name="One",
        )
        self.client.force_login(self.administrator)
        self.create_data = {
            "username": "newuser",
            "first_name": "New",
            "last_name": "User",
            "email": "newuser@example.com",
            "role": User.Role.LEARNER,
            "is_active": "on",
            "password1": "Str0ngPass!234",
            "password2": "Str0ngPass!234",
        }
        self.edit_data = {
            "username": "learner1",
            "first_name": "Learner",
            "last_name": "One",
            "email": "learner1@example.com",
            "role": User.Role.ADMINISTRATOR,
        }
        self.password_data = {
            "password1": "N3wStr0ngPass!",
            "password2": "N3wStr0ngPass!",
        }

    def test_user_create_rejects_post_without_token(self):
        """Test that the user create rejects post without token."""
        response = self.client.post(reverse("user_create"), self.create_data)

        self.assertEqual(response.status_code, 403)
        self.assertFalse(User.objects.filter(username="newuser").exists())

    def test_user_create_accepts_valid_token(self):
        """Test that the user create accepts valid token."""
        token_page = reverse("user_create")
        response = post_with_csrf_token(
            self.client, token_page, reverse("user_create"), self.create_data
        )

        self.assertRedirects(response, reverse("manage_users"))
        self.assertTrue(User.objects.filter(username="newuser").exists())

    def test_user_edit_rejects_post_without_token(self):
        """Test that the user edit rejects post without token."""
        response = self.client.post(
            reverse("user_edit", args=[self.learner.pk]), self.edit_data
        )

        self.assertEqual(response.status_code, 403)
        self.learner.refresh_from_db()
        self.assertEqual(self.learner.role, User.Role.LEARNER)
        self.assertTrue(self.learner.is_active)

    def test_user_edit_accepts_valid_token(self):
        """Test that the user edit accepts valid token."""
        url = reverse("user_edit", args=[self.learner.pk])
        response = post_with_csrf_token(self.client, url, url, self.edit_data)

        self.assertRedirects(response, reverse("manage_users"))
        self.learner.refresh_from_db()
        self.assertEqual(self.learner.role, User.Role.ADMINISTRATOR)

    def test_password_change_rejects_post_without_token(self):
        """Test that the password change rejects post without token."""
        response = self.client.post(
            reverse("user_password", args=[self.learner.pk]), self.password_data
        )

        self.assertEqual(response.status_code, 403)
        self.learner.refresh_from_db()
        self.assertTrue(self.learner.check_password("Str0ngPass!234"))
        self.assertFalse(self.learner.check_password("N3wStr0ngPass!"))

    def test_password_change_accepts_valid_token(self):
        """Test that the password change accepts valid token."""
        url = reverse("user_password", args=[self.learner.pk])
        response = post_with_csrf_token(self.client, url, url, self.password_data)

        self.assertRedirects(response, reverse("user_edit", args=[self.learner.pk]))
        self.learner.refresh_from_db()
        self.assertTrue(self.learner.check_password("N3wStr0ngPass!"))

    def test_user_delete_rejects_post_without_token(self):
        """Test that the user delete rejects post without token."""
        response = self.client.post(reverse("user_delete", args=[self.learner.pk]))

        self.assertEqual(response.status_code, 403)
        self.assertTrue(User.objects.filter(pk=self.learner.pk).exists())

    def test_user_delete_accepts_valid_token(self):
        """Test that the user delete accepts valid token."""
        url = reverse("user_delete", args=[self.learner.pk])
        response = post_with_csrf_token(self.client, url, url, {})

        self.assertRedirects(response, reverse("manage_users"))
        self.assertFalse(User.objects.filter(pk=self.learner.pk).exists())


class LastAdministratorGuardTests(TestCase):
    """Test last administrator guard."""

    def setUp(self):
        """Set up the test data."""
        self.first_admin = User.objects.create_user(
            username="guard-admin-1",
            email="guard-admin-1@example.com",
            password="Str0ngPass!234",
            role=User.Role.ADMINISTRATOR,
        )
        self.second_admin = User.objects.create_user(
            username="guard-admin-2",
            email="guard-admin-2@example.com",
            password="Str0ngPass!234",
            role=User.Role.ADMINISTRATOR,
        )
        self.client.force_login(self.first_admin)

    @staticmethod
    def _call_with_lock_spy(action):
        """Call the view while recording administrator lock calls."""
        original_select_for_update = QuerySet.select_for_update
        locked_querysets = []

        def record(queryset):
            """Record a lock call."""
            locked_queryset = original_select_for_update(queryset)
            locked_querysets.append(locked_queryset)
            return locked_queryset

        with patch.object(
            QuerySet,
            "select_for_update",
            autospec=True,
            side_effect=record,
        ):
            response = action()
        return response, locked_querysets

    def _assert_active_administrators_locked(self, locked_querysets):
        """Assert that the view locks all active administrators."""
        is_active_column = User._meta.get_field("is_active").column
        role_column = User._meta.get_field("role").column
        order_by = f'ORDER BY "{User._meta.db_table}"."{User._meta.pk.column}" ASC'
        locked_admin_querysets = []
        for queryset in locked_querysets:
            query = str(queryset.query)
            if (
                queryset.model is User
                and queryset.query.select_for_update
                and f'"{is_active_column}" = True' in query
                and f'"{role_column}" = ADMINISTRATOR' in query
                and order_by in query
            ):
                locked_admin_querysets.append(queryset)

        self.assertTrue(
            locked_admin_querysets,
            "Expected select_for_update() on the active-administrator queryset.",
        )

    def test_user_edit_locks_active_administrators_before_guard(self):
        """Test that the user edit locks active administrators before guard."""

        def edit_admin():
            """Send the edit request as an administrator."""
            return self.client.post(
                reverse("user_edit", args=[self.second_admin.pk]),
                {
                    "username": self.second_admin.username,
                    "first_name": "Second",
                    "last_name": "Admin",
                    "email": self.second_admin.email,
                    "role": User.Role.LEARNER,
                    "is_active": "on",
                },
            )

        response, locked_querysets = self._call_with_lock_spy(edit_admin)

        self.assertRedirects(response, reverse("manage_users"))
        self._assert_active_administrators_locked(locked_querysets)
        self.second_admin.refresh_from_db()
        self.assertEqual(self.second_admin.role, User.Role.LEARNER)

    def test_user_delete_locks_active_administrators_before_guard(self):
        """Test that the user delete locks active administrators before guard."""

        def delete_admin():
            """Send the delete request as an administrator."""
            return self.client.post(reverse("user_delete", args=[self.second_admin.pk]))

        response, locked_querysets = self._call_with_lock_spy(delete_admin)

        self.assertRedirects(response, reverse("manage_users"))
        self._assert_active_administrators_locked(locked_querysets)
        self.assertFalse(User.objects.filter(pk=self.second_admin.pk).exists())

    def test_edit_reports_error_when_locked_set_has_only_target(self):
        """Test that the edit reports error when locked set has only target."""
        with patch(
            "dashboard.views._locked_active_administrators",
            return_value=[self.second_admin],
        ):
            response = self.client.post(
                reverse("user_edit", args=[self.second_admin.pk]),
                {
                    "username": self.second_admin.username,
                    "first_name": "Second",
                    "last_name": "Admin",
                    "email": self.second_admin.email,
                    "role": User.Role.LEARNER,
                    "is_active": "on",
                },
            )

        self.assertContains(response, "At least one active administrator must remain.")
        self.second_admin.refresh_from_db()
        self.assertEqual(self.second_admin.role, User.Role.ADMINISTRATOR)

    def test_delete_reports_error_when_locked_set_has_only_target(self):
        """Test that the delete reports error when locked set has only target."""
        with patch(
            "dashboard.views._locked_active_administrators",
            return_value=[self.second_admin],
        ):
            response = self.client.post(
                reverse("user_delete", args=[self.second_admin.pk])
            )

        self.assertRedirects(
            response, reverse("user_delete", args=[self.second_admin.pk])
        )
        self.assertTrue(User.objects.filter(pk=self.second_admin.pk).exists())

    def test_guard_recognizes_last_active_administrator_from_locked_set(self):
        """Test that the guard recognizes last active administrator from locked set."""
        User.objects.filter(pk=self.second_admin.pk).update(is_active=False)

        self.assertTrue(
            _is_last_active_administrator(self.first_admin, [self.first_admin])
        )
        self.assertFalse(
            _is_last_active_administrator(self.second_admin, [self.first_admin])
        )


class SavedQueryTransactionTests(TestCase):
    """Test saved query transaction."""

    def setUp(self):
        """Set up the test data."""
        self.learner = User.objects.create_user(
            username="transaction-owner",
            email="transaction-owner@example.com",
            password="Str0ngPass!234",
        )
        self.client.force_login(self.learner)

    def test_create_failure_after_write_rolls_back(self):
        """Test that the create failure after write rolls back."""
        with (
            patch("dashboard.views.messages.success", side_effect=RuntimeError("boom")),
            self.assertRaises(RuntimeError),
        ):
            self.client.post(
                reverse("saved_query_create"),
                {"title": "Rollback", "sql": "SELECT 1;"},
            )

        self.assertFalse(
            SavedQuery.objects.filter(user=self.learner, title="Rollback").exists()
        )

    def test_edit_failure_after_write_rolls_back(self):
        """Test that the edit failure after write rolls back."""
        saved_query = SavedQuery.objects.create(
            user=self.learner,
            title="Original",
            sql="SELECT original;",
        )

        with (
            patch("dashboard.views.messages.success", side_effect=RuntimeError("boom")),
            self.assertRaises(RuntimeError),
        ):
            self.client.post(
                reverse("saved_query_edit", args=[saved_query.pk]),
                {"title": "Changed", "sql": "SELECT changed;"},
            )

        saved_query.refresh_from_db()
        self.assertEqual(saved_query.title, "Original")
        self.assertEqual(saved_query.sql, "SELECT original;")


class UserManagementTransactionTests(TestCase):
    """Test user management transaction."""

    def setUp(self):
        """Set up the test data."""
        self.administrator = User.objects.create_user(
            username="tx-admin",
            email="tx-admin@example.com",
            password="Str0ngPass!234",
            role=User.Role.ADMINISTRATOR,
        )
        self.learner = User.objects.create_user(
            username="tx-learner",
            email="tx-learner@example.com",
            password="Str0ngPass!234",
        )
        self.client.force_login(self.administrator)

    def test_edit_failure_after_save_rolls_back(self):
        """Test that the edit failure after save rolls back."""
        with (
            patch("dashboard.views.messages.success", side_effect=RuntimeError("boom")),
            self.assertRaises(RuntimeError),
        ):
            self.client.post(
                reverse("user_edit", args=[self.learner.pk]),
                {
                    "username": "tx-learner",
                    "first_name": "Changed",
                    "last_name": "User",
                    "email": "tx-learner@example.com",
                    "role": User.Role.ADMINISTRATOR,
                    "is_active": "on",
                },
            )

        self.learner.refresh_from_db()
        self.assertEqual(self.learner.role, User.Role.LEARNER)
        self.assertEqual(self.learner.first_name, "")

    def test_password_failure_after_save_rolls_back(self):
        """Test that the password failure after save rolls back."""
        with (
            patch("dashboard.views.messages.success", side_effect=RuntimeError("boom")),
            self.assertRaises(RuntimeError),
        ):
            self.client.post(
                reverse("user_password", args=[self.learner.pk]),
                {
                    "password1": "N3wStr0ngPass!",
                    "password2": "N3wStr0ngPass!",
                },
            )

        self.learner.refresh_from_db()
        self.assertTrue(self.learner.check_password("Str0ngPass!234"))

    def test_delete_failure_after_delete_rolls_back(self):
        """Test that the delete failure after delete rolls back."""
        with (
            patch("dashboard.views.messages.success", side_effect=RuntimeError("boom")),
            self.assertRaises(RuntimeError),
        ):
            self.client.post(reverse("user_delete", args=[self.learner.pk]))

        self.assertTrue(User.objects.filter(pk=self.learner.pk).exists())


class SavedQueryConstraintTests(TestCase):
    """Test saved query constraint."""

    def setUp(self):
        """Set up the test data."""
        self.user = User.objects.create_user(
            username="saved-owner",
            email="saved-owner@example.com",
            password="Str0ngPass!234",
        )
        self.other_user = User.objects.create_user(
            username="other-owner",
            email="other-owner@example.com",
            password="Str0ngPass!234",
        )

    def create_saved_query(self, user, title):
        """Create a saved query for the test user."""
        return SavedQuery.objects.create(user=user, title=title, sql="SELECT 1;")

    def test_exact_duplicate_title_for_same_user_is_rejected(self):
        """Test that the exact duplicate title for same user is rejected."""
        self.create_saved_query(self.user, "Top Students")

        with self.assertRaises(IntegrityError), transaction.atomic():
            self.create_saved_query(self.user, "Top Students")

    def test_case_variant_duplicate_title_for_same_user_is_rejected(self):
        """Test that the case variant duplicate title for same user is rejected."""
        self.create_saved_query(self.user, "Top Students")

        with self.assertRaises(IntegrityError), transaction.atomic():
            self.create_saved_query(self.user, "top students")

    def test_same_title_for_different_users_is_allowed(self):
        """Test that the same title for different users is allowed."""
        self.create_saved_query(self.user, "Top Students")
        self.create_saved_query(self.other_user, "Top Students")

        self.assertEqual(SavedQuery.objects.filter(title="Top Students").count(), 2)

    def test_saved_query_recent_index_is_declared(self):
        """Test that the saved query recent index is declared."""
        index = next(
            index
            for index in SavedQuery._meta.indexes
            if index.name == "savedquery_user_recent_idx"
        )

        self.assertEqual(index.fields, ["user", "-updated_at", "-created_at"])
        with connection.cursor() as cursor:
            constraints = connection.introspection.get_constraints(
                cursor, SavedQuery._meta.db_table
            )
        self.assertIn("savedquery_user_recent_idx", constraints)


class QueryHistoryConstraintTests(TestCase):
    """Test query history constraint."""

    def setUp(self):
        """Set up the test data."""
        self.user = User.objects.create_user(
            username="history-owner",
            email="history-owner@example.com",
            password="Str0ngPass!234",
        )

    def test_invalid_status_is_rejected_at_database_level(self):
        """Test that the invalid status is rejected at database level."""
        with self.assertRaises(IntegrityError), transaction.atomic():
            QueryHistory.objects.create(
                user=self.user,
                sql="SELECT 1;",
                status="pending",
            )

    def test_negative_row_count_is_rejected_at_database_level(self):
        """Test that the negative row count is rejected at database level."""
        with self.assertRaises(IntegrityError), transaction.atomic():
            QueryHistory.objects.create(
                user=self.user,
                sql="SELECT 1;",
                row_count=-1,
            )

    def test_zero_and_positive_row_counts_are_allowed(self):
        """Test that the zero and positive row counts are allowed."""
        zero = QueryHistory.objects.create(user=self.user, sql="SELECT 1;")
        positive = QueryHistory.objects.create(
            user=self.user,
            sql="SELECT 1;",
            row_count=12,
        )

        self.assertEqual(zero.row_count, 0)
        self.assertEqual(positive.row_count, 12)

    def test_row_count_uses_positive_integer_field(self):
        """Test that the row count uses positive integer field."""
        field = QueryHistory._meta.get_field("row_count")

        self.assertIsInstance(field, PositiveIntegerField)

    def test_query_history_recent_index_is_declared(self):
        """Test that the query history recent index is declared."""
        index = next(
            index
            for index in QueryHistory._meta.indexes
            if index.name == "queryhistory_user_recent_idx"
        )

        self.assertEqual(index.fields, ["user", "-executed_at"])
        with connection.cursor() as cursor:
            constraints = connection.introspection.get_constraints(
                cursor, QueryHistory._meta.db_table
            )
        self.assertIn("queryhistory_user_recent_idx", constraints)


class SavedQueryDuplicateHandlingTests(TestCase):
    """Test saved query duplicate handling."""

    def setUp(self):
        """Set up the test data."""
        self.user = User.objects.create_user(
            username="duplicate-owner",
            email="duplicate-owner@example.com",
            password="Str0ngPass!234",
        )
        self.existing = SavedQuery.objects.create(
            user=self.user,
            title="Top Students",
            sql="SELECT first_name FROM students;",
        )
        self.client.force_login(self.user)

    def message_texts(self, response):
        """Return the response messages as a list of strings."""
        return [str(message) for message in get_messages(response.wsgi_request)]

    def test_create_with_duplicate_title_shows_error_instead_of_crashing(self):
        """Test that the create with duplicate title shows error instead of crashing."""
        response = self.client.post(
            reverse("saved_query_create"),
            {"title": "top students", "sql": "SELECT last_name FROM students;"},
        )

        self.assertRedirects(response, reverse("saved_query_list"))
        self.assertTrue(
            any("already exists" in text for text in self.message_texts(response))
        )
        self.assertEqual(SavedQuery.objects.filter(user=self.user).count(), 1)

    def test_edit_to_duplicate_title_shows_error_and_keeps_original(self):
        """Test that the edit to duplicate title shows error and keeps original."""
        other = SavedQuery.objects.create(
            user=self.user,
            title="Other Query",
            sql="SELECT 1;",
        )

        response = self.client.post(
            reverse("saved_query_edit", args=[other.pk]),
            {"title": "TOP STUDENTS", "sql": "SELECT 2;"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            any("already exists" in text for text in self.message_texts(response))
        )
        other.refresh_from_db()
        self.assertEqual(other.title, "Other Query")
        self.assertEqual(other.sql, "SELECT 1;")
        self.existing.refresh_from_db()
        self.assertEqual(self.existing.title, "Top Students")


class SavedQueryMigrationIntegrityTests(TransactionTestCase):
    """Test saved query migration integrity."""

    migrate_from: ClassVar[list] = [("dashboard", "0001_initial")]
    migrate_to: ClassVar[list] = [
        ("dashboard", "0002_alter_queryhistory_row_count_and_more")
    ]

    def setUp(self):
        """Set up the test data."""
        executor = MigrationExecutor(connection)
        self.latest_nodes = executor.loader.graph.leaf_nodes()
        self.addCleanup(self.restore_latest_migrations)
        executor.migrate(self.migrate_from)
        self.apps_before = executor.loader.project_state(self.migrate_from).apps
        super().setUp()

    def restore_latest_migrations(self):
        """Restore the latest migration state."""
        MigrationExecutor(connection).migrate(self.latest_nodes)

    def test_deduplicates_existing_case_variant_titles(self):
        """Test that the deduplicates existing case variant titles."""
        User = self.apps_before.get_model("accounts", "CustomUser")
        SavedQuery = self.apps_before.get_model("dashboard", "SavedQuery")
        user = User.objects.create_user(
            username="legacy-owner",
            email="legacy-owner@example.com",
            password="Str0ngPass!234",
        )
        older = SavedQuery.objects.create(
            user=user, title="Top Students", sql="SELECT old;"
        )
        newer = SavedQuery.objects.create(
            user=user, title="top students", sql="SELECT new;"
        )
        SavedQuery.objects.filter(pk=older.pk).update(
            updated_at=timezone.now() - timedelta(minutes=5)
        )
        SavedQuery.objects.filter(pk=newer.pk).update(updated_at=timezone.now())

        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_to)

        SavedQueryAfter = executor.loader.project_state(self.migrate_to).apps.get_model(
            "dashboard", "SavedQuery"
        )
        rows = list(SavedQueryAfter.objects.filter(user_id=user.pk))

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].sql, "SELECT new;")
