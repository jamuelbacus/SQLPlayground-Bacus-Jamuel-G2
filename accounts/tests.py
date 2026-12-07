import re
import shutil
import tempfile
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth import HASH_SESSION_KEY, get_user_model
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, connection, transaction
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.decorators import INACTIVE_ACCOUNT_MESSAGE
from accounts.forms import (
    AccountPasswordResetForm,
    AccountSetPasswordForm,
    ProfileForm,
)
from dashboard.models import QueryHistory, SavedQuery
from lessons.models import LessonProgress
from sqlplayground.test_helpers import post_with_csrf_token

User = get_user_model()
# A valid 1x1 transparent GIF, used to test profile photo uploads.
GIF_1X1 = (
    b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!"
    b"\xf9\x04\x01\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00"
    b"\x00\x02\x02D\x01\x00;"
)


class SignUpTests(TestCase):
    """Test sign up."""

    def setUp(self):
        """Set up the test data."""
        self.url = reverse("signup")
        self.valid_data = {
            "first_name": "Jamuel",
            "last_name": "Bacus",
            "username": "jamuel",
            "email": "jamuel@example.com",
            "password1": "Str0ngPass!234",
            "password2": "Str0ngPass!234",
        }

    def test_signup_page_loads(self):
        """Test that the signup page loads."""
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "accounts/signup.html")

    def test_valid_signup_creates_learner_with_hashed_password(self):
        """Test that the valid signup creates learner with hashed password."""
        response = self.client.post(self.url, self.valid_data)

        self.assertRedirects(response, reverse("login"))
        user = User.objects.get(username="jamuel")
        self.assertEqual(user.role, User.Role.LEARNER)
        self.assertTrue(user.check_password("Str0ngPass!234"))
        self.assertNotEqual(user.password, "Str0ngPass!234")
        self.assertFalse(self.client.session.get("_auth_user_id"))

    def test_password_confirmation_must_match(self):
        """Test that the password confirmation must match."""
        data = {**self.valid_data, "password2": "DifferentPass!234"}

        response = self.client.post(self.url, data)

        self.assertEqual(response.status_code, 200)
        self.assertIn("password2", response.context["form"].errors)
        self.assertFalse(User.objects.filter(username="jamuel").exists())

    def test_duplicate_email_is_rejected_case_insensitively(self):
        """Test that the duplicate email is rejected case insensitively."""
        User.objects.create_user(
            username="existing",
            email="jamuel@example.com",
            password="Str0ngPass!234",
        )
        data = {**self.valid_data, "username": "another"}

        response = self.client.post(self.url, data)

        self.assertIn("email", response.context["form"].errors)
        self.assertEqual(User.objects.count(), 1)

    def test_duplicate_username_is_rejected(self):
        """Test that the duplicate username is rejected."""
        User.objects.create_user(
            username="jamuel",
            email="other@example.com",
            password="Str0ngPass!234",
        )

        response = self.client.post(self.url, self.valid_data)

        self.assertIn("username", response.context["form"].errors)

    def test_invalid_email_format_is_rejected(self):
        """Test that the invalid email format is rejected."""
        data = {**self.valid_data, "email": "not-an-email"}

        response = self.client.post(self.url, data)

        self.assertIn("email", response.context["form"].errors)

    def test_required_fields_are_enforced(self):
        """Test that the required fields are enforced."""
        response = self.client.post(self.url, {})

        form = response.context["form"]
        for field in (
            "first_name",
            "last_name",
            "username",
            "email",
            "password1",
            "password2",
        ):
            self.assertIn(field, form.errors)

    def test_logged_in_user_is_redirected_away_from_signup(self):
        """Test that the logged in user is redirected away from signup."""
        user = User.objects.create_user(
            username="existing",
            email="existing@example.com",
            password="Str0ngPass!234",
        )
        self.client.force_login(user)

        response = self.client.get(self.url)

        self.assertRedirects(
            response,
            reverse("dashboard"),
            fetch_redirect_response=False,
        )


class LoginLogoutTests(TestCase):
    """Test login logout."""

    def setUp(self):
        """Set up the test data."""
        self.user = User.objects.create_user(
            username="learner1",
            email="learner1@example.com",
            password="Str0ngPass!234",
        )
        self.login_url = reverse("login")

    def test_login_page_loads(self):
        """Test that the login page loads."""
        response = self.client.get(self.login_url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "accounts/login.html")

    def test_valid_credentials_log_the_user_in(self):
        """Test that the valid credentials log the user in."""
        response = self.client.post(
            self.login_url,
            {"username": "learner1", "password": "Str0ngPass!234"},
        )

        self.assertRedirects(
            response,
            reverse("dashboard"),
            fetch_redirect_response=False,
        )
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)

    def test_invalid_credentials_show_an_error_message(self):
        """Test that the invalid credentials show an error message."""
        response = self.client.post(
            self.login_url,
            {"username": "learner1", "password": "wrong-password"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Invalid username or password")

    def test_logout_ends_the_session(self):
        """Test that the logout ends the session."""
        self.client.force_login(self.user)

        response = self.client.post(reverse("logout"))

        self.assertRedirects(response, reverse("login"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_profile_page_requires_login(self):
        """Test that the profile page requires login."""
        response = self.client.get(reverse("profile"))

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(reverse("login")))

    def test_login_accepts_email_address(self):
        """Test that the login accepts email address."""
        response = self.client.post(
            self.login_url,
            {"username": "learner1@example.com", "password": "Str0ngPass!234"},
        )

        self.assertRedirects(
            response,
            reverse("dashboard"),
            fetch_redirect_response=False,
        )
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)

    def test_login_accepts_email_case_insensitively(self):
        """Test that the login accepts email case insensitively."""
        response = self.client.post(
            self.login_url,
            {"username": "Learner1@Example.com", "password": "Str0ngPass!234"},
        )

        self.assertRedirects(
            response,
            reverse("dashboard"),
            fetch_redirect_response=False,
        )
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)

    def test_login_prefers_exact_username_over_email_match(self):
        """Test that the login prefers exact username over email match."""
        username_owner = User.objects.create_user(
            username="shared@example.com",
            email="username-owner@example.com",
            password="Str0ngPass!234",
        )
        User.objects.create_user(
            username="email-owner",
            email="shared@example.com",
            password="DifferentPass!234",
        )

        response = self.client.post(
            self.login_url,
            {"username": "shared@example.com", "password": "Str0ngPass!234"},
        )

        self.assertRedirects(
            response,
            reverse("dashboard"),
            fetch_redirect_response=False,
        )
        self.assertEqual(int(self.client.session["_auth_user_id"]), username_owner.pk)

    def test_login_rejects_ambiguous_email_match(self):
        """Test that the login rejects ambiguous email match."""
        User.objects.create_user(
            username="case-a",
            email="Case@example.com",
            password="Str0ngPass!234",
        )
        User.objects.create_user(
            username="case-b",
            email="case@example.com",
            password="DifferentPass!234",
        )

        response = self.client.post(
            self.login_url,
            {"username": "case@example.com", "password": "Str0ngPass!234"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertContains(response, "Invalid username or password")

    def test_remember_me_unchecked_expires_at_browser_close(self):
        """Test that the remember me unchecked expires at browser close."""
        self.client.post(
            self.login_url,
            {"username": "learner1", "password": "Str0ngPass!234"},
        )

        self.assertTrue(self.client.session.get_expire_at_browser_close())

    def test_remember_me_checked_expires_in_30_days(self):
        """Test that the remember me checked expires in 30 days."""
        self.client.post(
            self.login_url,
            {
                "username": "learner1",
                "password": "Str0ngPass!234",
                "remember_me": "on",
            },
        )

        self.assertGreater(
            self.client.session.get_expiry_age(),
            60 * 60 * 24 * 29,
        )

    def test_login_form_uses_username_or_email_label(self):
        """Test that the login form uses username or email label."""
        response = self.client.get(self.login_url)

        self.assertContains(response, "Username or email")


class ProfileTests(TestCase):
    """Test profile."""

    def setUp(self):
        """Set up the test data."""
        self.media_root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media_root, ignore_errors=True)
        self.settings_override = override_settings(MEDIA_ROOT=self.media_root)
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)

        self.user = User.objects.create_user(
            username="jamuel",
            email="jamuel@example.com",
            password="Str0ngPass!234",
            first_name="Jamuel",
            last_name="Bacus",
        )
        self.other_user = User.objects.create_user(
            username="other",
            email="other@example.com",
            password="Str0ngPass!234",
            first_name="Other",
            last_name="Learner",
        )
        self.client.force_login(self.user)

    def _upload_first_photo(self):
        """Upload a first photo and return its stored name and storage."""
        photo = SimpleUploadedFile("first.gif", GIF_1X1, content_type="image/gif")
        response = self.client.post(
            reverse("profile_edit"),
            {
                "first_name": "Jamuel",
                "last_name": "Bacus",
                "email": "jamuel@example.com",
                "profile_photo": photo,
            },
        )
        self.assertRedirects(response, reverse("profile"))
        self.user.refresh_from_db()
        name = self.user.profile_photo.name
        storage = self.user.profile_photo.storage
        self.assertTrue(storage.exists(name))
        return name, storage

    def test_profile_shows_only_the_logged_in_users_information(self):
        """Test that the profile shows only the logged in users information."""
        response = self.client.get(reverse("profile"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "jamuel@example.com")
        self.assertNotContains(response, "other@example.com")

    def test_profile_update_changes_only_the_logged_in_user(self):
        """Test that the profile update changes only the logged in user."""
        response = self.client.post(
            reverse("profile_edit"),
            {
                "first_name": "Jamuel",
                "last_name": "Bacus",
                "email": "new-email@example.com",
            },
        )

        self.assertRedirects(response, reverse("profile"))
        self.user.refresh_from_db()
        self.other_user.refresh_from_db()
        self.assertEqual(self.user.email, "new-email@example.com")
        self.assertEqual(self.other_user.email, "other@example.com")

    def test_profile_update_rejects_another_users_email(self):
        """Test that the profile update rejects another users email."""
        response = self.client.post(
            reverse("profile_edit"),
            {
                "first_name": "Jamuel",
                "last_name": "Bacus",
                "email": "other@example.com",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("email", response.context["form"].errors)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "jamuel@example.com")

    def test_profile_photo_can_be_uploaded(self):
        """Test that the profile photo can be uploaded."""
        photo = SimpleUploadedFile("avatar.gif", GIF_1X1, content_type="image/gif")

        response = self.client.post(
            reverse("profile_edit"),
            {
                "first_name": "Jamuel",
                "last_name": "Bacus",
                "email": "jamuel@example.com",
                "profile_photo": photo,
            },
        )

        self.assertRedirects(response, reverse("profile"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.profile_photo.name.endswith("avatar.gif"))

    def test_profile_update_requires_login(self):
        """Test that the profile update requires login."""
        self.client.logout()

        response = self.client.get(reverse("profile_edit"))

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(reverse("login")))

    def test_replacing_profile_photo_deletes_the_previous_file(self):
        """Test that the replacing profile photo deletes the previous file."""
        photo = SimpleUploadedFile("first.gif", GIF_1X1, content_type="image/gif")
        response = self.client.post(
            reverse("profile_edit"),
            {
                "first_name": "Jamuel",
                "last_name": "Bacus",
                "email": "jamuel@example.com",
                "profile_photo": photo,
            },
        )
        self.assertRedirects(response, reverse("profile"))
        self.user.refresh_from_db()
        old_name = self.user.profile_photo.name
        storage = self.user.profile_photo.storage
        self.assertTrue(storage.exists(old_name))

        replacement = SimpleUploadedFile(
            "second.gif", GIF_1X1, content_type="image/gif"
        )
        response = self.client.post(
            reverse("profile_edit"),
            {
                "first_name": "Jamuel",
                "last_name": "Bacus",
                "email": "jamuel@example.com",
                "profile_photo": replacement,
            },
        )
        self.assertRedirects(response, reverse("profile"))
        self.user.refresh_from_db()
        new_name = self.user.profile_photo.name

        self.assertNotEqual(new_name, old_name)
        self.assertFalse(storage.exists(old_name))
        self.assertTrue(storage.exists(new_name))

    def test_clearing_profile_photo_deletes_the_stored_file(self):
        """Test that the clearing profile photo deletes the stored file."""
        photo = SimpleUploadedFile("avatar.gif", GIF_1X1, content_type="image/gif")
        response = self.client.post(
            reverse("profile_edit"),
            {
                "first_name": "Jamuel",
                "last_name": "Bacus",
                "email": "jamuel@example.com",
                "profile_photo": photo,
            },
        )
        self.assertRedirects(response, reverse("profile"))
        self.user.refresh_from_db()
        old_name = self.user.profile_photo.name
        storage = self.user.profile_photo.storage
        self.assertTrue(storage.exists(old_name))

        response = self.client.post(
            reverse("profile_edit"),
            {
                "first_name": "Jamuel",
                "last_name": "Bacus",
                "email": "jamuel@example.com",
                "profile_photo-clear": "on",
            },
        )
        self.assertRedirects(response, reverse("profile"))
        self.user.refresh_from_db()

        self.assertFalse(self.user.profile_photo)
        self.assertFalse(storage.exists(old_name))

    def test_deleting_user_removes_the_profile_photo_file(self):
        """Test that the deleting user removes the profile photo file."""
        photo = SimpleUploadedFile("avatar.gif", GIF_1X1, content_type="image/gif")
        response = self.client.post(
            reverse("profile_edit"),
            {
                "first_name": "Jamuel",
                "last_name": "Bacus",
                "email": "jamuel@example.com",
                "profile_photo": photo,
            },
        )
        self.assertRedirects(response, reverse("profile"))
        self.user.refresh_from_db()
        photo_name = self.user.profile_photo.name
        storage = self.user.profile_photo.storage
        self.assertTrue(storage.exists(photo_name))

        self.user.delete()

        self.assertFalse(storage.exists(photo_name))

    def test_failed_save_keeps_the_existing_photo_file(self):
        """Test that the failed save keeps the existing photo file."""
        old_name, storage = self._upload_first_photo()

        replacement = SimpleUploadedFile(
            "second.gif", GIF_1X1, content_type="image/gif"
        )
        form = ProfileForm(
            {
                "first_name": "Jamuel",
                "last_name": "Bacus",
                "email": "jamuel@example.com",
            },
            {"profile_photo": replacement},
            instance=self.user,
        )
        self.assertTrue(form.is_valid())

        with (
            patch.object(
                User, "save", side_effect=RuntimeError("database unavailable")
            ),
            self.assertRaises(RuntimeError),
        ):
            form.save()

        self.assertTrue(storage.exists(old_name))

    def test_profile_edit_without_new_photo_keeps_the_existing_file(self):
        """Test that the profile edit without new photo keeps the existing file."""
        photo = SimpleUploadedFile("avatar.gif", GIF_1X1, content_type="image/gif")
        response = self.client.post(
            reverse("profile_edit"),
            {
                "first_name": "Jamuel",
                "last_name": "Bacus",
                "email": "jamuel@example.com",
                "profile_photo": photo,
            },
        )
        self.assertRedirects(response, reverse("profile"))
        self.user.refresh_from_db()
        photo_name = self.user.profile_photo.name
        storage = self.user.profile_photo.storage
        self.assertTrue(storage.exists(photo_name))

        response = self.client.post(
            reverse("profile_edit"),
            {
                "first_name": "Jamuel",
                "last_name": "Updated",
                "email": "jamuel@example.com",
            },
        )
        self.assertRedirects(response, reverse("profile"))
        self.user.refresh_from_db()

        self.assertEqual(self.user.profile_photo.name, photo_name)
        self.assertTrue(storage.exists(photo_name))


class ContactNumberValidationTests(TestCase):
    """Test contact number validation."""

    def setUp(self):
        """Set up the test data."""
        self.user = User.objects.create_user(
            username="jamuel",
            email="jamuel@example.com",
            password="Str0ngPass!234",
        )
        self.client.force_login(self.user)

    def test_profile_form_saves_a_valid_contact_number(self):
        """Test that the profile form saves a valid contact number."""
        form = ProfileForm(
            {
                "first_name": "Jamuel",
                "last_name": "Bacus",
                "email": "jamuel@example.com",
                "contact_number": "+639171234567",
            },
            instance=self.user,
        )

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().contact_number, "+639171234567")

    def test_profile_form_rejects_an_invalid_contact_number(self):
        """Test that the profile form rejects an invalid contact number."""
        form = ProfileForm(
            {
                "first_name": "Jamuel",
                "last_name": "Bacus",
                "email": "jamuel@example.com",
                "contact_number": "abc123",
            },
            instance=self.user,
        )

        self.assertFalse(form.is_valid())
        self.assertEqual(
            form.errors["contact_number"],
            ["Enter a valid contact number (7-15 digits, optional leading +)."],
        )

    def test_profile_view_rejects_invalid_contact_number_without_saving(self):
        """Test that the profile view rejects invalid contact number without saving."""
        response = self.client.post(
            reverse("profile_edit"),
            {
                "first_name": "Jamuel",
                "last_name": "Bacus",
                "email": "jamuel@example.com",
                "contact_number": "123",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("contact_number", response.context["form"].errors)
        self.user.refresh_from_db()
        self.assertEqual(self.user.contact_number, "")

    def test_profile_update_ignores_privilege_fields(self):
        """Test that the profile update ignores privilege fields."""
        response = self.client.post(
            reverse("profile_edit"),
            {
                "first_name": "Jamuel",
                "last_name": "Bacus",
                "email": "jamuel@example.com",
                "contact_number": "+639171234567",
                "role": User.Role.ADMINISTRATOR,
                "is_staff": "on",
                "is_superuser": "on",
                "is_active": "",
            },
        )

        self.assertRedirects(response, reverse("profile"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.role, User.Role.LEARNER)
        self.assertFalse(self.user.is_staff)
        self.assertFalse(self.user.is_superuser)
        self.assertTrue(self.user.is_active)
        self.assertEqual(self.user.contact_number, "+639171234567")


class ProfilePhotoValidationTests(TestCase):
    """Test profile photo validation."""

    def setUp(self):
        """Set up the test data."""
        self.media_root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media_root, ignore_errors=True)
        self.settings_override = override_settings(MEDIA_ROOT=self.media_root)
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)

        self.user = User.objects.create_user(
            username="jamuel",
            email="jamuel@example.com",
            password="Str0ngPass!234",
        )

    @staticmethod
    def png_bytes(size):
        """Return PNG bytes for a test image."""
        buffer = BytesIO()
        Image.new("RGB", size, "white").save(buffer, format="PNG")
        return buffer.getvalue()

    def photo_form(self, photo):
        """Build a profile photo form for a test."""
        return ProfileForm(
            {
                "first_name": "Jamuel",
                "last_name": "Bacus",
                "email": "jamuel@example.com",
                "contact_number": "+639171234567",
            },
            {"profile_photo": photo},
            instance=self.user,
        )

    def test_valid_profile_photo_is_accepted(self):
        """Test that the valid profile photo is accepted."""
        form = self.photo_form(
            SimpleUploadedFile("avatar.gif", GIF_1X1, content_type="image/gif")
        )

        self.assertTrue(form.is_valid(), form.errors)
        self.assertTrue(form.save().profile_photo.name.endswith("avatar.gif"))

    def test_corrupt_image_shows_an_inline_error(self):
        """Test that the corrupt image shows an inline error."""
        form = self.photo_form(
            SimpleUploadedFile("broken.png", b"not an image", content_type="image/png")
        )

        self.assertFalse(form.is_valid())
        self.assertIn("profile_photo", form.errors)

    def test_oversized_file_is_rejected(self):
        """Test that the oversized file is rejected."""
        payload = self.png_bytes((10, 10)) + b"x" * (2 * 1024 * 1024 + 1)
        form = self.photo_form(
            SimpleUploadedFile("big.png", payload, content_type="image/png")
        )

        self.assertFalse(form.is_valid())
        self.assertEqual(
            form.errors["profile_photo"], ["Profile photo must be 2 MB or smaller."]
        )
        self.user.refresh_from_db()
        self.assertFalse(self.user.profile_photo)

    def test_oversized_dimensions_are_rejected(self):
        """Test that the oversized dimensions are rejected."""
        form = self.photo_form(
            SimpleUploadedFile(
                "wide.png", self.png_bytes((2001, 10)), content_type="image/png"
            )
        )

        self.assertFalse(form.is_valid())
        self.assertEqual(
            form.errors["profile_photo"],
            ["Profile photo dimensions must not exceed 2000 pixels."],
        )
        self.user.refresh_from_db()
        self.assertFalse(self.user.profile_photo)

    def test_existing_oversized_photo_does_not_block_profile_update(self):
        """Test that the existing oversized photo does not block profile update."""
        self.user.profile_photo.save(
            "legacy.png",
            SimpleUploadedFile(
                "legacy.png", self.png_bytes((2001, 10)), content_type="image/png"
            ),
            save=True,
        )
        form = ProfileForm(
            {
                "first_name": "Jamuel",
                "last_name": "Bacus",
                "email": "jamuel@example.com",
                "contact_number": "+639171234567",
            },
            instance=self.user,
        )

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(
            form.cleaned_data["profile_photo"].name, "profile_photos/legacy.png"
        )

    def test_existing_corrupt_photo_does_not_block_profile_update(self):
        """Test that the existing corrupt photo does not block profile update."""
        self.user.profile_photo.save(
            "broken-stored.png",
            SimpleUploadedFile(
                "broken-stored.png", b"not an image", content_type="image/png"
            ),
            save=True,
        )
        form = ProfileForm(
            {
                "first_name": "Jamuel",
                "last_name": "Bacus",
                "email": "jamuel@example.com",
                "contact_number": "+639171234567",
            },
            instance=self.user,
        )

        self.assertTrue(form.is_valid(), form.errors)

    def test_photo_at_the_size_limit_is_accepted(self):
        """Test that the photo at the size limit is accepted."""
        payload = self.png_bytes((10, 10))
        payload += b"x" * (2 * 1024 * 1024 - len(payload))
        form = self.photo_form(
            SimpleUploadedFile("limit.png", payload, content_type="image/png")
        )

        self.assertTrue(form.is_valid(), form.errors)

    def test_photo_at_the_dimension_limit_is_accepted(self):
        """Test that the photo at the dimension limit is accepted."""
        form = self.photo_form(
            SimpleUploadedFile(
                "limit.png", self.png_bytes((2000, 10)), content_type="image/png"
            )
        )

        self.assertTrue(form.is_valid(), form.errors)


class PasswordChangeTests(TestCase):
    """Test password change."""

    def setUp(self):
        """Set up the test data."""
        self.change_url = reverse("password_change")
        self.user = User.objects.create_user(
            username="jamuel",
            email="jamuel@example.com",
            password="Str0ngPass!234",
            first_name="Jamuel",
            last_name="Bacus",
        )
        self.client.force_login(self.user)

    def test_valid_password_change_updates_the_password(self):
        """Test that the valid password change updates the password."""
        response = self.client.post(
            self.change_url,
            {
                "old_password": "Str0ngPass!234",
                "new_password1": "An0ther!Pass456",
                "new_password2": "An0ther!Pass456",
            },
        )

        self.assertRedirects(response, reverse("profile"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("An0ther!Pass456"))
        self.assertFalse(self.user.check_password("Str0ngPass!234"))

    def test_wrong_current_password_is_rejected(self):
        """Test that the wrong current password is rejected."""
        response = self.client.post(
            self.change_url,
            {
                "old_password": "WrongCurrent!1",
                "new_password1": "An0ther!Pass456",
                "new_password2": "An0ther!Pass456",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("old_password", response.context["form"].errors)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Str0ngPass!234"))

    def test_weak_new_password_is_rejected(self):
        """Test that the weak new password is rejected."""
        response = self.client.post(
            self.change_url,
            {
                "old_password": "Str0ngPass!234",
                "new_password1": "123456789",
                "new_password2": "123456789",
            },
        )

        self.assertEqual(response.status_code, 200)
        form = response.context["form"]
        self.assertIn("new_password2", form.errors)
        self.assertTrue(
            any(
                "entirely numeric" in message
                for message in form.errors["new_password2"]
            ),
            form.errors["new_password2"],
        )
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Str0ngPass!234"))

    def test_new_password_confirmation_must_match(self):
        """Test that the new password confirmation must match."""
        response = self.client.post(
            self.change_url,
            {
                "old_password": "Str0ngPass!234",
                "new_password1": "An0ther!Pass456",
                "new_password2": "D1fferent!Pass789",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("new_password2", response.context["form"].errors)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Str0ngPass!234"))

    def test_anonymous_user_is_redirected_to_login(self):
        """Test that the anonymous user is redirected to login."""
        self.client.logout()

        response = self.client.get(self.change_url)

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(reverse("login")))

    def test_profile_page_links_to_password_change(self):
        """Test that the profile page links to password change."""
        response = self.client.get(reverse("profile"))

        self.assertContains(response, reverse("password_change"))
        self.assertContains(response, "Change Password")

    def test_get_password_change_page_renders_the_form(self):
        """Test that the get password change page renders the form."""
        response = self.client.get(self.change_url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "accounts/password_change.html")
        self.assertContains(response, "old_password")
        self.assertContains(response, "new_password1")
        self.assertContains(response, "new_password2")

    def test_session_stays_authenticated_after_password_change(self):
        """Test that the session stays authenticated after password change."""
        original_hash = self.client.session[HASH_SESSION_KEY]

        response = self.client.post(
            self.change_url,
            {
                "old_password": "Str0ngPass!234",
                "new_password1": "An0ther!Pass456",
                "new_password2": "An0ther!Pass456",
            },
        )

        self.assertRedirects(response, reverse("profile"))
        self.assertNotEqual(self.client.session[HASH_SESSION_KEY], original_hash)
        self.assertEqual(self.client.get(reverse("profile")).status_code, 200)

    def test_anonymous_user_cannot_post_a_password_change(self):
        """Test that the anonymous user cannot post a password change."""
        self.client.logout()

        response = self.client.post(
            self.change_url,
            {
                "old_password": "Str0ngPass!234",
                "new_password1": "An0ther!Pass456",
                "new_password2": "An0ther!Pass456",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(reverse("login")))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Str0ngPass!234"))

    def test_successful_change_shows_a_confirmation_message(self):
        """Test that the successful change shows a confirmation message."""
        response = self.client.post(
            self.change_url,
            {
                "old_password": "Str0ngPass!234",
                "new_password1": "An0ther!Pass456",
                "new_password2": "An0ther!Pass456",
            },
        )

        self.assertRedirects(
            response, reverse("profile"), fetch_redirect_response=False
        )
        self.assertContains(
            self.client.get(reverse("profile")),
            "Your password was changed successfully.",
        )


class InactiveSessionAccessTests(TestCase):
    """Test inactive session access."""

    def setUp(self):
        """Set up the test data."""
        self.login_url = reverse("login")
        self.learner = User.objects.create_user(
            username="inactive-learner",
            email="inactive-learner@example.com",
            password="Str0ngPass!234",
        )
        self.administrator = User.objects.create_user(
            username="inactive-admin",
            email="inactive-admin@example.com",
            password="Str0ngPass!234",
            role=User.Role.ADMINISTRATOR,
        )
        self.target = User.objects.create_user(
            username="target",
            email="target@example.com",
            password="Str0ngPass!234",
        )
        self.saved_query = SavedQuery.objects.create(
            user=self.learner,
            title="All students",
            sql="SELECT * FROM students",
        )

    def assert_inactive_redirect(self, url, user):
        """Assert that an inactive session is redirected to login."""
        self.client.force_login(user)
        User.objects.filter(pk=user.pk).update(is_active=False)

        response = self.client.get(url, follow=True)

        self.assertEqual(response.redirect_chain[0][0], self.login_url)
        self.assertContains(response, INACTIVE_ACCOUNT_MESSAGE)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_deactivated_learner_is_redirected_from_role_protected_pages(self):
        """Test that the deactivated learner is redirected from role protected pages."""
        for url in (
            reverse("learner_dashboard"),
            reverse("sandbox"),
            reverse("saved_query_list"),
            reverse("saved_query_create"),
            reverse("saved_query_detail", args=[self.saved_query.pk]),
            reverse("saved_query_edit", args=[self.saved_query.pk]),
            reverse("saved_query_delete", args=[self.saved_query.pk]),
            reverse("lesson_index"),
            reverse("lesson_detail", args=["select-columns"]),
        ):
            with self.subTest(url=url):
                self.assert_inactive_redirect(url, self.learner)

    def test_deactivated_administrator_is_redirected_from_user_management(self):
        """Test that the deactivated administrator is redirected from user management."""
        for url in (
            reverse("administrator_dashboard"),
            reverse("manage_users"),
            reverse("user_create"),
            reverse("user_edit", args=[self.target.pk]),
            reverse("user_password", args=[self.target.pk]),
            reverse("user_delete", args=[self.target.pk]),
        ):
            with self.subTest(url=url):
                self.assert_inactive_redirect(url, self.administrator)

    def test_active_users_keep_their_existing_access(self):
        """Test that the active users keep their existing access."""
        self.client.force_login(self.learner)
        self.assertEqual(self.client.get(reverse("sandbox")).status_code, 200)

        self.client.force_login(self.administrator)
        self.assertEqual(self.client.get(reverse("manage_users")).status_code, 200)

    def test_deactivated_user_is_redirected_from_direct_login_pages(self):
        """Test that the deactivated user is redirected from direct login pages."""
        for url in (
            reverse("dashboard"),
            reverse("profile"),
            reverse("profile_edit"),
        ):
            with self.subTest(url=url):
                self.assert_inactive_redirect(url, self.learner)

    def test_deactivated_learner_cannot_post_to_sandbox_or_lesson_check(self):
        """Test that the deactivated learner cannot post to sandbox or lesson check."""
        for url, data in (
            (reverse("sandbox_execute"), {"sql": "SELECT 1"}),
            (reverse("lesson_check", args=["select-columns"]), {"sql": "SELECT 1"}),
        ):
            with self.subTest(url=url):
                self.client.force_login(self.learner)
                User.objects.filter(pk=self.learner.pk).update(is_active=False)

                response = self.client.post(url, data, follow=True)

                self.assertEqual(response.redirect_chain[0][0], self.login_url)
                self.assertContains(response, INACTIVE_ACCOUNT_MESSAGE)
                self.assertNotIn("_auth_user_id", self.client.session)

        self.assertFalse(QueryHistory.objects.exists())
        self.assertFalse(LessonProgress.objects.exists())


class AccountCsrfTests(TestCase):
    """Test account CSRF."""

    def setUp(self):
        """Set up the test data."""
        self.client = Client(enforce_csrf_checks=True)
        self.user = User.objects.create_user(
            username="csrf-learner",
            email="csrf-learner@example.com",
            password="Str0ngPass!234",
            first_name="Learner",
            last_name="One",
        )
        self.signup_data = {
            "first_name": "Jamuel",
            "last_name": "Bacus",
            "username": "jamuel",
            "email": "jamuel@example.com",
            "password1": "Str0ngPass!234",
            "password2": "Str0ngPass!234",
        }
        self.login_data = {
            "username": "csrf-learner",
            "password": "Str0ngPass!234",
        }
        self.profile_data = {
            "first_name": "Jamuel",
            "last_name": "Bacus",
            "email": "changed@example.com",
        }

    def test_signup_rejects_post_without_token(self):
        """Test that the signup rejects post without token."""
        response = self.client.post(reverse("signup"), self.signup_data)

        self.assertEqual(response.status_code, 403)
        self.assertFalse(User.objects.filter(username="jamuel").exists())

    def test_signup_rejects_invalid_token(self):
        """Test that the signup rejects invalid token."""
        response = self.client.post(
            reverse("signup"),
            {**self.signup_data, "csrfmiddlewaretoken": "not-a-valid-token"},
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(User.objects.filter(username="jamuel").exists())

    def test_signup_accepts_valid_token(self):
        """Test that the signup accepts valid token."""
        url = reverse("signup")
        response = post_with_csrf_token(self.client, url, url, self.signup_data)

        self.assertRedirects(response, reverse("login"))
        user = User.objects.get(username="jamuel")
        self.assertEqual(user.role, User.Role.LEARNER)

    def test_login_rejects_post_without_token(self):
        """Test that the login rejects post without token."""
        response = self.client.post(reverse("login"), self.login_data)

        self.assertEqual(response.status_code, 403)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.user.refresh_from_db()
        self.assertIsNone(self.user.last_login)

    def test_login_accepts_valid_token(self):
        """Test that the login accepts valid token."""
        response = post_with_csrf_token(
            self.client,
            reverse("login"),
            reverse("login"),
            self.login_data,
        )

        self.assertRedirects(
            response,
            reverse("dashboard"),
            fetch_redirect_response=False,
        )
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)

    def test_logout_rejects_post_without_token(self):
        """Test that the logout rejects post without token."""
        self.client.force_login(self.user)

        response = self.client.post(reverse("logout"))

        self.assertEqual(response.status_code, 403)
        self.assertIn("_auth_user_id", self.client.session)

    def test_logout_accepts_valid_token(self):
        """Test that the logout accepts valid token."""
        self.client.force_login(self.user)
        response = post_with_csrf_token(
            self.client,
            reverse("profile"),
            reverse("logout"),
            {},
        )

        self.assertRedirects(response, reverse("login"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_profile_edit_rejects_post_without_token(self):
        """Test that the profile edit rejects post without token."""
        self.client.force_login(self.user)

        response = self.client.post(reverse("profile_edit"), self.profile_data)

        self.assertEqual(response.status_code, 403)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "csrf-learner@example.com")
        self.assertEqual(self.user.first_name, "Learner")
        self.assertEqual(self.user.last_name, "One")

    def test_profile_edit_rejects_invalid_token(self):
        """Test that the profile edit rejects invalid token."""
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("profile_edit"),
            {**self.profile_data, "csrfmiddlewaretoken": "not-a-valid-token"},
        )

        self.assertEqual(response.status_code, 403)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "csrf-learner@example.com")
        self.assertEqual(self.user.first_name, "Learner")
        self.assertEqual(self.user.last_name, "One")

    def test_profile_edit_accepts_valid_token(self):
        """Test that the profile edit accepts valid token."""
        self.client.force_login(self.user)
        response = post_with_csrf_token(
            self.client,
            reverse("profile_edit"),
            reverse("profile_edit"),
            self.profile_data,
        )

        self.assertRedirects(response, reverse("profile"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "changed@example.com")


class UserRoleConstraintTests(TestCase):
    """Test user role constraint."""

    def test_invalid_role_is_rejected_at_database_level(self):
        """Test that the invalid role is rejected at database level."""
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user(
                username="invalid-role",
                email="invalid-role@example.com",
                password="Str0ngPass!234",
                role="GUEST",
            )

    def test_allowed_roles_are_accepted(self):
        """Test that the allowed roles are accepted."""
        for role in User.Role.values:
            with self.subTest(role=role):
                User.objects.create_user(
                    username=f"role-{role.lower()}",
                    email=f"{role.lower()}@example.com",
                    password="Str0ngPass!234",
                    role=role,
                )

    def test_role_and_active_index_is_declared(self):
        """Test that the role and active index is declared."""
        index = next(
            index
            for index in User._meta.indexes
            if index.name == "customuser_role_active_idx"
        )

        self.assertEqual(index.fields, ["role", "is_active"])
        with connection.cursor() as cursor:
            constraints = connection.introspection.get_constraints(
                cursor, User._meta.db_table
            )
        self.assertIn("customuser_role_active_idx", constraints)


class PasswordResetFormTests(TestCase):
    """Test the password reset forms."""

    def test_reset_request_form_styles_the_email_field(self):
        """Test that the reset request form styles the email field."""
        form = AccountPasswordResetForm()
        email = form.fields["email"]

        self.assertEqual(email.label, "Email address")
        self.assertEqual(email.widget.attrs["placeholder"], "Email address")
        self.assertEqual(email.widget.attrs["class"], "form-input")
        self.assertEqual(email.widget.attrs["autocomplete"], "email")

    def test_set_password_form_styles_both_fields(self):
        """Test that the set password form styles both fields."""
        user = User.objects.create_user(
            username="jamuel",
            email="jamuel@example.com",
            password="Str0ngPass!234",
        )
        form = AccountSetPasswordForm(user)
        first = form.fields["new_password1"]
        second = form.fields["new_password2"]

        self.assertEqual(first.label, "New password")
        self.assertEqual(second.label, "Confirm new password")
        self.assertEqual(first.widget.attrs["placeholder"], "New password")
        self.assertEqual(second.widget.attrs["placeholder"], "Confirm new password")
        self.assertEqual(first.widget.attrs["autocomplete"], "new-password")
        self.assertEqual(second.widget.attrs["autocomplete"], "new-password")
        self.assertEqual(first.widget.attrs["class"], "form-input")
        self.assertEqual(second.widget.attrs["class"], "form-input")


class PasswordResetTests(TestCase):
    """Test the password reset flow."""

    def setUp(self):
        """Set up a learner account and the reset URL."""
        self.reset_url = reverse("password_reset")
        self.user = User.objects.create_user(
            username="jamuel",
            email="jamuel@example.com",
            password="Str0ngPass!234",
            first_name="Jamuel",
            last_name="Bacus",
        )

    def request_reset(self, email):
        """Post an email address to the reset request form."""
        return self.client.post(self.reset_url, {"email": email})

    def reset_link(self):
        """Return the reset path from the most recent email."""
        response = self.request_reset(self.user.email)
        self.assertEqual(response.status_code, 302)
        match = re.search(r"https?://testserver(?P<path>[^\s]+)", mail.outbox[-1].body)
        return match.group("path")

    def test_reset_request_page_loads(self):
        """Test that the reset request page loads."""
        response = self.client.get(self.reset_url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "accounts/password_reset_form.html")
        self.assertContains(response, "Reset your password")
        self.assertContains(response, 'placeholder="Email address"')
        self.assertContains(response, "Send reset link")

    def test_known_email_sends_a_reset_link(self):
        """Test that a known email address gets a reset link."""
        response = self.request_reset(self.user.email)

        self.assertRedirects(response, reverse("password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.user.email])
        self.assertIn("/password-reset/", mail.outbox[0].body)
        self.assertIn("Jamuel Bacus", mail.outbox[0].body)
        self.assertNotIn("\n", mail.outbox[0].subject)

    def test_email_lookup_ignores_case(self):
        """Test that the reset email lookup ignores case."""
        response = self.request_reset("Jamuel@Example.com")

        self.assertRedirects(response, reverse("password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)

    def test_unknown_email_sends_nothing(self):
        """Test that an unknown email address gets no email."""
        response = self.request_reset("nobody@example.com")

        self.assertRedirects(response, reverse("password_reset_done"))
        self.assertEqual(len(mail.outbox), 0)

    def test_inactive_user_gets_no_email(self):
        """Test that an inactive account gets no email."""
        self.user.is_active = False
        self.user.save()

        self.request_reset(self.user.email)

        self.assertEqual(len(mail.outbox), 0)

    def test_reset_done_page_does_not_reveal_accounts(self):
        """Test that the done page says the same thing for every address."""
        response = self.client.get(reverse("password_reset_done"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "accounts/password_reset_done.html")
        self.assertContains(response, "Check your email")
        self.assertContains(response, "If an account exists for that address")

    def test_reset_confirm_page_shows_two_password_fields(self):
        """Test that the reset confirm page asks for the password twice."""
        form_path = self.client.get(self.reset_link()).url

        response = self.client.get(form_path)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "accounts/password_reset_confirm.html")
        self.assertContains(response, 'id="id_new_password1"')
        self.assertContains(response, 'id="id_new_password2"')
        self.assertContains(response, "Confirm new password")
        self.assertContains(response, "password-rules")

    def test_reset_link_sets_a_new_password(self):
        """Test that a valid reset link saves the new password."""
        form_path = self.client.get(self.reset_link()).url

        response = self.client.post(
            form_path,
            {
                "new_password1": "An0ther!Pass456",
                "new_password2": "An0ther!Pass456",
            },
        )

        self.assertRedirects(response, reverse("password_reset_complete"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("An0ther!Pass456"))

    def test_new_passwords_must_match(self):
        """Test that the two new passwords must match."""
        form_path = self.client.get(self.reset_link()).url

        response = self.client.post(
            form_path,
            {
                "new_password1": "An0ther!Pass456",
                "new_password2": "D1fferent!Pass789",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("new_password2", response.context["form"].errors)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Str0ngPass!234"))

    def test_weak_new_password_is_rejected(self):
        """Test that a weak new password is rejected."""
        form_path = self.client.get(self.reset_link()).url

        response = self.client.post(
            form_path,
            {
                "new_password1": "123456789",
                "new_password2": "123456789",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("new_password2", response.context["form"].errors)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Str0ngPass!234"))

    def test_invalid_token_shows_an_expired_message(self):
        """Test that an invalid token shows the expired message."""
        path = self.reset_link()
        uidb64 = path.strip("/").split("/")[1]
        bad_path = reverse(
            "password_reset_confirm",
            kwargs={"uidb64": uidb64, "token": "bad-token"},
        )

        response = self.client.get(bad_path)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "This link has expired")
        self.assertContains(response, "Request a new link")

    def test_used_link_cannot_be_used_twice(self):
        """Test that a used reset link cannot be used again."""
        form_path = self.client.get(self.reset_link()).url
        payload = {
            "new_password1": "An0ther!Pass456",
            "new_password2": "An0ther!Pass456",
        }
        self.client.post(form_path, payload)

        response = self.client.post(
            form_path,
            {
                "new_password1": "Th1rd!Pass789",
                "new_password2": "Th1rd!Pass789",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "This link has expired")
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("An0ther!Pass456"))

    def test_email_greeting_keeps_name_characters(self):
        """Test that the email greeting is not HTML escaped."""
        self.user.first_name = "O'Brien"
        self.user.last_name = "Smith & Co"
        self.user.save()

        self.request_reset(self.user.email)

        self.assertIn("Hello O'Brien Smith & Co,", mail.outbox[0].body)
        self.assertNotIn("&#x27;", mail.outbox[0].body)

    def test_reset_complete_page_loads(self):
        """Test that the complete page links to login."""
        response = self.client.get(reverse("password_reset_complete"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "accounts/password_reset_complete.html")
        self.assertContains(response, "Password changed")
        self.assertContains(response, reverse("login"))

    def test_login_works_with_the_new_password(self):
        """Test that the user can log in with the new password."""
        form_path = self.client.get(self.reset_link()).url
        self.client.post(
            form_path,
            {
                "new_password1": "An0ther!Pass456",
                "new_password2": "An0ther!Pass456",
            },
        )

        self.assertTrue(
            self.client.login(username="jamuel", password="An0ther!Pass456")
        )
        self.assertFalse(
            self.client.login(username="jamuel", password="Str0ngPass!234")
        )
