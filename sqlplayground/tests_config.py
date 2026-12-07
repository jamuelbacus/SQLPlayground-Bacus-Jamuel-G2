import os
from unittest.mock import patch

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase

import sqlplayground.settings as project_settings


class ConfigurationValidationTests(SimpleTestCase):
    """Test configuration validation."""

    def test_missing_secret_key_is_reported(self):
        """Test that the missing secret key is reported."""
        required = project_settings.REQUIRED_ENV_VARS
        values = {name: "value" for name in required if name != "SECRET_KEY"}

        with (
            patch.dict(os.environ, values, clear=True),
            self.assertRaises(ImproperlyConfigured) as caught,
        ):
            project_settings.validate_required_config()

        self.assertIn("SECRET_KEY", str(caught.exception))
        self.assertIn(".env.example", str(caught.exception))

    def test_missing_database_values_are_reported_together(self):
        """Test that the missing database values are reported together."""
        with (
            patch.dict(os.environ, {"SECRET_KEY": "test-secret"}, clear=True),
            self.assertRaises(ImproperlyConfigured) as caught,
        ):
            project_settings.validate_required_config()

        message = str(caught.exception)
        for name in ("DB_USER", "DB_PASSWORD", "DB_HOST"):
            self.assertIn(name, message)

    def test_valid_configuration_passes(self):
        """Test that the valid configuration passes."""
        values = {name: "value" for name in project_settings.REQUIRED_ENV_VARS}

        with patch.dict(os.environ, values, clear=True):
            project_settings.validate_required_config()

    def test_validation_mode_depends_on_settings_module(self):
        """Test that the validation mode depends on settings module."""
        with patch.dict(
            os.environ, {"DJANGO_SETTINGS_MODULE": "sqlplayground.settings_test"}
        ):
            self.assertTrue(project_settings.uses_test_settings())

        with patch.dict(
            os.environ, {"DJANGO_SETTINGS_MODULE": "sqlplayground.settings"}
        ):
            self.assertFalse(project_settings.uses_test_settings())

    def test_env_example_lists_all_supported_variables_without_secrets(self):
        """Test that the env example lists all supported variables without secrets."""
        example = (project_settings.BASE_DIR / ".env.example").read_text()

        for name in (
            "SECRET_KEY",
            "DEBUG",
            "ALLOWED_HOSTS",
            "CSRF_TRUSTED_ORIGINS",
            "DB_NAME",
            "DB_USER",
            "DB_PASSWORD",
            "DB_HOST",
            "DB_PORT",
            "EMAIL_HOST",
            "EMAIL_PORT",
            "EMAIL_HOST_USER",
            "EMAIL_HOST_PASSWORD",
            "EMAIL_USE_TLS",
            "DEFAULT_FROM_EMAIL",
        ):
            self.assertIn(f"{name}=", example)
        self.assertIn("SECRET_KEY=replace-with-a-generated-secret-key", example)
        self.assertIn("DB_PASSWORD=replace-with-database-password", example)

    def test_gitignore_keeps_env_untracked(self):
        """Test that the gitignore keeps env untracked."""
        ignored = [
            line.strip()
            for line in (project_settings.BASE_DIR / ".gitignore")
            .read_text()
            .splitlines()
        ]

        self.assertIn(".env", ignored)


class MailerConfigurationTests(SimpleTestCase):
    """Test the mailer configuration."""

    def test_empty_email_host_uses_the_console_backend(self):
        """Test that an empty email host prints mail to the console."""
        with patch.dict(os.environ, {}, clear=True):
            mailers = project_settings.build_mailers()

        self.assertEqual(
            mailers["default"]["BACKEND"],
            "django.core.mail.backends.console.EmailBackend",
        )

    def test_email_settings_build_the_smtp_backend(self):
        """Test that the email settings build the SMTP backend."""
        values = {
            "EMAIL_HOST": "smtp.example.com",
            "EMAIL_PORT": "2525",
            "EMAIL_HOST_USER": "mailer",
            "EMAIL_HOST_PASSWORD": "secret",
            "EMAIL_USE_TLS": "False",
        }

        with patch.dict(os.environ, values, clear=True):
            mailers = project_settings.build_mailers()

        self.assertEqual(
            mailers["default"]["BACKEND"],
            "django.core.mail.backends.smtp.EmailBackend",
        )
        self.assertEqual(
            mailers["default"]["OPTIONS"],
            {
                "host": "smtp.example.com",
                "port": 2525,
                "username": "mailer",
                "password": "secret",
                "use_tls": False,
            },
        )
