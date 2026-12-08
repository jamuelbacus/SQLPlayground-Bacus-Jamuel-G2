from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

User = get_user_model()


class PublicChromeTests(TestCase):
    """Test public chrome."""

    def test_home_contains_public_navigation(self):
        """Test that the home contains public navigation."""
        response = self.client.get(reverse("home"))

        for label in ("Home", "Features", "About", "FAQ"):
            self.assertContains(response, label)
        self.assertContains(response, "#features")

    def test_home_uses_light_and_dark_logo_assets(self):
        """Test that the home uses light and dark logo assets."""
        response = self.client.get(reverse("home"))

        self.assertContains(response, "img/logo-light.svg")
        self.assertContains(response, "img/logo-dark.svg")

    def test_guest_header_has_login_and_create_account(self):
        """Test that the guest header has login and create account."""
        response = self.client.get(reverse("home"))

        self.assertContains(response, "Log in")
        self.assertContains(response, "Create account")

    def test_authenticated_header_has_account_actions(self):
        """Test that the authenticated header has account actions."""
        user = User.objects.create_user(
            username="learner",
            email="learner@example.com",
            password="Str0ngPass!234",
        )
        self.client.force_login(user)

        response = self.client.get(reverse("learner_dashboard"))

        for label in ("Dashboard", "Lessons", "Sandbox", "Profile", "Log out"):
            self.assertContains(response, label)

    def test_theme_toggle_and_site_script_are_present(self):
        """Test that the theme toggle and site script are present."""
        response = self.client.get(reverse("home"))

        self.assertContains(response, "data-theme-toggle")
        self.assertContains(response, "js/site.js")

    def test_layout_has_skip_link_and_mobile_menu(self):
        """Test that the layout has skip link and mobile menu."""
        response = self.client.get(reverse("home"))

        self.assertContains(response, "Skip to content")
        self.assertContains(response, 'id="main-content"')
        self.assertContains(response, "data-menu-toggle")
        self.assertContains(response, "data-mobile-menu")
        self.assertContains(response, 'id="site-mobile-menu"')

    def test_home_has_full_landing_sections(self):
        """Test that the home has full landing sections."""
        response = self.client.get(reverse("home"))

        self.assertContains(response, "Master SQL one query at a time.")
        self.assertContains(response, "Start Practicing")
        self.assertContains(response, 'id="features"')
        self.assertContains(response, 'id="about"')
        self.assertContains(response, 'id="faq"')
        self.assertContains(response, "Ready to write your first query?")
        self.assertContains(
            response,
            "Practice real SQL, see results instantly, and learn from clear feedback.",
        )
        self.assertNotContains(
            response,
            "Practice real queries against sample databases",
        )

    def test_product_preview_runs_on_click(self):
        """Test that the product preview runs on click."""
        response = self.client.get(reverse("home"))

        self.assertContains(response, "Preview of the SQL Playground editor")
        self.assertContains(response, "data-preview-run")
        self.assertContains(response, "Run the query to see the results.")
        self.assertNotContains(response, "preview-float")

    def test_home_omits_internal_project_copy(self):
        """Test that the home omits internal project copy."""
        response = self.client.get(reverse("home"))

        self.assertNotContains(response, "Built for IT students")
        self.assertNotContains(response, "IT317")
        self.assertNotContains(response, "Cebu Institute")
        self.assertNotContains(response, "Sample databases, query feedback")
        self.assertNotContains(response, "Browser-based, student-focused")


class AuthScreenTests(TestCase):
    """Test auth screen."""

    def test_login_screen_has_expected_controls(self):
        """Test that the login screen has expected controls."""
        response = self.client.get(reverse("login"))

        for text in (
            "Welcome Back!",
            "Username or email",
            "Remember me",
            "Create account",
        ):
            self.assertContains(response, text)
        self.assertContains(response, "data-password-toggle")
        self.assertNotContains(response, "Forgot password?")
        self.assertNotContains(response, "Continue with Google")

    def test_signup_screen_has_expected_controls(self):
        """Test that the signup screen has expected controls."""
        response = self.client.get(reverse("signup"))

        for text in (
            "Create Your Account",
            "Set up your account to get started.",
            "Full Name",
            "First name",
            "Last name",
            "Username",
            "Email address",
            "Create account",
            "Log in",
        ):
            self.assertContains(response, text)
        self.assertContains(response, "data-password-toggle")
        self.assertNotContains(response, "Continue with Google")
        self.assertNotContains(response, "Contact number")

    def test_signup_placeholders_match_the_labels(self):
        """Test that each signup placeholder matches its label."""
        response = self.client.get(reverse("signup"))

        for placeholder in (
            "First name",
            "Last name",
            "Username",
            "Email address",
            "Password",
            "Confirm password",
        ):
            with self.subTest(placeholder=placeholder):
                self.assertContains(response, f'placeholder="{placeholder}"')
        self.assertNotContains(response, "Jamuel")
        self.assertNotContains(response, "Bacus")

    def test_signup_username_help_reveals_on_focus(self):
        """Test that the username help is progressive."""
        response = self.client.get(reverse("signup"))

        self.assertContains(response, "help-text help-text--reveal")
        self.assertContains(response, 'aria-describedby="id_username_helptext"')

    def test_signup_confirm_password_has_no_redundant_help(self):
        """Test that the confirm password has no repeated help text."""
        response = self.client.get(reverse("signup"))

        self.assertNotContains(response, "Enter the same password as before")

    def test_login_placeholders_match_the_labels(self):
        """Test that each login placeholder matches its label."""
        response = self.client.get(reverse("login"))

        self.assertContains(response, 'placeholder="Username or email"')
        self.assertContains(response, 'placeholder="Password"')

    def test_signup_has_live_password_rules(self):
        """Test that the signup has live password rules."""
        response = self.client.get(reverse("signup"))

        for text in (
            "Your password must contain at least 8 characters.",
            "Your password can\u2019t be a commonly used password.",
            "Your password can\u2019t be entirely numeric.",
            "Your password can\u2019t be too similar to your other personal information.",
        ):
            self.assertContains(response, text)
        self.assertContains(response, "data-pw-rules")
        self.assertContains(response, "data-pw-match")


class AppChromeTests(TestCase):
    """Test app chrome."""

    def setUp(self):
        """Set up the test data."""
        self.user = User.objects.create_user(
            username="learner",
            email="learner@example.com",
            password="Str0ngPass!234",
        )
        self.client.force_login(self.user)

    def test_dashboard_uses_app_header(self):
        """Test that the dashboard uses app header."""
        response = self.client.get(reverse("learner_dashboard"))

        self.assertContains(response, "data-app-header")
        self.assertContains(response, "Log out")
        self.assertNotContains(response, "FAQ")
        for label in ("Dashboard", "Lessons", "Sandbox", "Profile"):
            self.assertContains(response, label)
        self.assertNotContains(response, ">Learning<")

    def test_lesson_and_sandbox_headers_mark_the_active_section(self):
        """Test that the lesson and sandbox headers mark the active section."""
        lesson_response = self.client.get(reverse("lesson_index"))
        self.assertContains(lesson_response, 'class="nav-link active" href="/lessons/"')

        sandbox_response = self.client.get(reverse("sandbox"))
        self.assertContains(
            sandbox_response, 'class="nav-link active" href="/sandbox/"'
        )

    def test_profile_uses_app_header(self):
        """Test that the profile uses app header."""
        response = self.client.get(reverse("profile"))

        self.assertContains(response, "data-app-header")
        self.assertContains(response, "Log out")
        self.assertNotContains(response, "Contact number")

    def test_sandbox_has_mobile_tabs_and_save_query_link(self):
        """Test that the sandbox has tabs and a save query link."""
        response = self.client.get(reverse("sandbox"))

        self.assertContains(response, "data-sandbox-tabs")
        for tab in ("editor", "results", "schema"):
            self.assertContains(response, f'data-sandbox-tab="{tab}"')
            self.assertContains(response, f'data-sandbox-panel="{tab}"')
        self.assertContains(response, "data-save-query")

    def test_app_header_uses_the_shared_mobile_menu_id(self):
        """Test that the app header uses the shared mobile menu id."""
        response = self.client.get(reverse("learner_dashboard"))

        self.assertContains(response, 'id="site-mobile-menu"')
        self.assertContains(response, "data-menu-toggle")

    def test_brand_link_goes_to_the_dashboard(self):
        """Test that the brand link goes to the dashboard."""
        response = self.client.get(reverse("learner_dashboard"))

        self.assertContains(response, 'class="brand" href="/dashboard/"')
