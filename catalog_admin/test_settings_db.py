import importlib.util
import os
from pathlib import Path
from unittest.mock import patch

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase

SETTINGS = Path(__file__).resolve().parent.parent / "config" / "settings.py"


def load_settings(env):
    """Читает config/settings.py заново с заданным окружением, не трогая настройки запущенных тестов."""
    spec = importlib.util.spec_from_file_location("settings_under_test", SETTINGS)
    module = importlib.util.module_from_spec(spec)
    with patch.dict(os.environ, {"DJANGO_DEBUG": "1", **env}, clear=False):
        os.environ.pop("ADMIN_DB_PATH", None) if "ADMIN_DB_PATH" not in env else None
        spec.loader.exec_module(module)
    return module


class DatabaseSettingsTests(SimpleTestCase):
    def test_sqlite_file_next_to_project_by_default(self):
        db = load_settings({}).DATABASES["default"]
        self.assertEqual(db["ENGINE"], "django.db.backends.sqlite3")
        self.assertTrue(str(db["NAME"]).endswith("db.sqlite3"))

    def test_path_can_point_to_docker_volume(self):
        db = load_settings({"ADMIN_DB_PATH": "/data/db.sqlite3"}).DATABASES["default"]
        self.assertEqual(db["ENGINE"], "django.db.backends.sqlite3")
        self.assertEqual(db["NAME"], "/data/db.sqlite3")

    def test_empty_path_falls_back_to_default(self):
        db = load_settings({"ADMIN_DB_PATH": ""}).DATABASES["default"]
        self.assertTrue(str(db["NAME"]).endswith("db.sqlite3"))


class ServerSettingsTests(SimpleTestCase):
    def test_debug_is_off_unless_asked(self):
        self.assertFalse(load_settings({"DJANGO_DEBUG": "", "DJANGO_SECRET_KEY": "x" * 50}).DEBUG)

    def test_server_does_not_start_with_missing_or_example_key(self):
        for key in ("", "change-me", "dev-only-secret-key"):
            with self.subTest(key=key), self.assertRaises(ImproperlyConfigured):
                load_settings({"DJANGO_DEBUG": "0", "DJANGO_SECRET_KEY": key})
