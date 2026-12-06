from pathlib import Path

from django.conf import settings
from django.test import TestCase
from django.urls import resolve

BASE = Path(settings.BASE_DIR)


class DeploymentSettingsTests(TestCase):
    def test_whitenoise_directly_after_security_middleware(self):
        mw = settings.MIDDLEWARE
        self.assertEqual(
            mw.index("whitenoise.middleware.WhiteNoiseMiddleware"),
            mw.index("django.middleware.security.SecurityMiddleware") + 1,
        )

    def test_static_files_use_whitenoise_storage(self):
        self.assertTrue(settings.STORAGES["staticfiles"]["BACKEND"].startswith("whitenoise."))

    def test_database_is_postgresql_not_sqlite(self):
        self.assertIn("postgresql", settings.DATABASES["default"]["ENGINE"])

    def test_requirements_include_production_packages(self):
        text = (BASE / "requirements.txt").read_text().lower()
        for package in ("gunicorn", "whitenoise", "psycopg", "dj-database-url", "django"):
            self.assertIn(package, text)

    def test_build_script_collects_static_and_migrates(self):
        script = (BASE / "build.sh").read_text()
        for command in ("pip install -r requirements.txt", "collectstatic", "migrate"):
            self.assertIn(command, script)

    def test_env_file_is_git_ignored(self):
        lines = (BASE / ".gitignore").read_text().splitlines()
        self.assertIn(".env", lines)
        self.assertIn("venv/", lines)

    def test_media_route_exists_for_profile_photos(self):
        self.assertEqual(resolve("/media/example.jpg").func.__name__, "serve")

    def test_unknown_url_shows_custom_404_not_debug_page(self):
        response = self.client.get("/definitely-not-a-page/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "Page not found", status_code=404)
        self.assertNotContains(response, "Traceback", status_code=404)
        self.assertNotContains(response, "DEBUG = True", status_code=404)
