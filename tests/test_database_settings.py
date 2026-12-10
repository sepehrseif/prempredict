import os
import runpy
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase


class DatabaseSettingsTests(SimpleTestCase):
    # Load settings separately without reading private credentials.
    def load_database_settings(self, environment):
        settings_path = (
            Path(__file__).resolve().parents[1]
            / "prempredict"
            / "settings.py"
        )

        # Use only the environment values supplied by the test.
        with patch.dict(os.environ, environment, clear=True):
            # Prevent the real .env file from affecting the test.
            with patch("dotenv.load_dotenv"):
                settings = runpy.run_path(str(settings_path))

        return settings["DATABASES"]["default"]

    # Local SQLite remains available without cloud configuration.
    def test_missing_cloud_settings_use_sqlite(self):
        database = self.load_database_settings({})

        self.assertEqual(
            database["ENGINE"],
            "django.db.backends.sqlite3",
        )
        self.assertEqual(database["NAME"].name, "db.sqlite3")

    # Cloud settings select PostgreSQL with an encrypted connection.
    def test_cloud_settings_use_postgresql(self):
        # Use fake values so no real credentials are needed.
        database = self.load_database_settings({
            "DB_HOST": "database.example.com",
            "DB_NAME": "test_database",
            "DB_USER": "test_user",
            "DB_PASSWORD": "fake-password",
        })

        # Check the backend and connection details.
        self.assertEqual(
            database["ENGINE"],
            "django.db.backends.postgresql",
        )
        self.assertEqual(database["HOST"], "database.example.com")
        self.assertEqual(database["NAME"], "test_database")
        self.assertEqual(database["USER"], "test_user")
        self.assertEqual(database["PASSWORD"], "fake-password")

        # Check the default port and connection protections.
        self.assertEqual(database["PORT"], "5432")
        self.assertEqual(database["OPTIONS"]["sslmode"], "require")
        self.assertEqual(database["OPTIONS"]["connect_timeout"], 10)