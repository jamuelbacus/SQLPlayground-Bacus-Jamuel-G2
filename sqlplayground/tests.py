import os
import sys
from unittest import mock

from django.test import SimpleTestCase

import manage
import sqlplayground.settings as production_settings
import sqlplayground.settings_test as isolated_settings


class ManageCommandSettingsTests(SimpleTestCase):
    """Test manage command settings."""

    def run_main_and_capture_settings(self, argv, environ):
        """Run the command and return the selected settings module."""
        with (
            mock.patch.object(sys, "argv", argv),
            mock.patch.dict(os.environ, environ, clear=True),
            mock.patch("django.core.management.execute_from_command_line"),
        ):
            manage.main()
            return os.environ.get("DJANGO_SETTINGS_MODULE")

    def test_test_command_defaults_to_sqlite_settings(self):
        """Test that the test command defaults to sqlite settings."""
        actual = self.run_main_and_capture_settings(["manage.py", "test"], {})

        self.assertEqual(actual, "sqlplayground.settings_test")

    def test_non_test_command_keeps_production_settings(self):
        """Test that the non test command keeps production settings."""
        actual = self.run_main_and_capture_settings(["manage.py", "check"], {})

        self.assertEqual(actual, "sqlplayground.settings")

    def test_explicit_settings_option_is_not_overridden(self):
        """Test that the explicit settings option is not overridden."""
        actual = self.run_main_and_capture_settings(
            ["manage.py", "test", "--settings=custom.settings"], {}
        )

        self.assertIsNone(actual)

    def test_existing_settings_environment_is_respected(self):
        """Test that the existing settings environment is respected."""
        actual = self.run_main_and_capture_settings(
            ["manage.py", "test"],
            {"DJANGO_SETTINGS_MODULE": "custom.settings"},
        )

        self.assertEqual(actual, "custom.settings")


class TestSettingsDatabaseTests(SimpleTestCase):
    """Test test settings database."""

    def test_test_settings_use_in_memory_sqlite(self):
        """Test that the test settings use in memory sqlite."""
        database = isolated_settings.DATABASES["default"]

        self.assertEqual(database["ENGINE"], "django.db.backends.sqlite3")
        self.assertTrue(
            database["NAME"] == ":memory:"
            or str(database["NAME"]).startswith("file:memorydb_"),
            f"expected an in-memory SQLite name, got {database['NAME']!r}",
        )

    def test_production_settings_keep_postgresql(self):
        """Test that the production settings keep postgresql."""
        database = production_settings.DATABASES["default"]

        self.assertEqual(database["ENGINE"], "django.db.backends.postgresql")
