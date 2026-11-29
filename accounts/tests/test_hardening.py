"""PD3 hardening tests for the standard features: profile photo, logout message, headers, error pages."""
import io
import os
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from PIL import Image

from accounts.models import User

from .test_accounts import GOOD_PASSWORD, BaseTestCase

TEMP_MEDIA = tempfile.mkdtemp(prefix="basuraoras_test_media_")


def tearDownModule():
    shutil.rmtree(TEMP_MEDIA, ignore_errors=True)


def image_file(name="me.png", fmt="PNG", size=(20, 20)):
    buf = io.BytesIO()
    Image.new("RGB", size, "green").save(buf, fmt)
    return SimpleUploadedFile(name, buf.getvalue(), content_type=f"image/{fmt.lower()}")


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class ProfilePhotoTests(BaseTestCase):
    def setUp(self):
        self.client.force_login(self.resident)
        self.url = reverse("accounts:profile_edit")

    def post(self, **extra):
        data = {"first_name": "Juan", "last_name": "Cruz", "email": "juan@example.com", "street": self.street.pk}
        data.update(extra)
        return self.client.post(self.url, data)

    def test_valid_photo_is_saved_and_shown(self):
        response = self.post(photo=image_file())
        self.assertRedirects(response, reverse("accounts:profile"))
        self.resident.refresh_from_db()
        self.assertTrue(self.resident.photo.name.startswith("profile_photos/"))
        self.assertContains(self.client.get(reverse("accounts:profile")), self.resident.photo.url)

    def test_non_image_file_rejected(self):
        bad = SimpleUploadedFile("evil.png", b"this is not an image", content_type="image/png")
        response = self.post(photo=bad)
        self.assertIn("photo", response.context["form"].errors)
        self.resident.refresh_from_db()
        self.assertFalse(self.resident.photo)

    def test_wrong_extension_rejected(self):
        response = self.post(photo=image_file(name="me.gif", fmt="GIF"))
        self.assertIn("photo", response.context["form"].errors)

    def test_photo_over_2mb_rejected(self):
        big = Image.frombytes("RGB", (1200, 1200), os.urandom(1200 * 1200 * 3))
        buf = io.BytesIO()
        big.save(buf, "PNG")
        self.assertGreater(len(buf.getvalue()), 2 * 1024 * 1024)
        response = self.post(photo=SimpleUploadedFile("big.png", buf.getvalue(), content_type="image/png"))
        self.assertContains(response, "2 MB or smaller")
        self.resident.refresh_from_db()
        self.assertFalse(self.resident.photo)

    def test_replacing_photo_deletes_the_old_file(self):
        self.post(photo=image_file("one.png"))
        self.resident.refresh_from_db()
        old_path = self.resident.photo.path
        self.assertTrue(os.path.exists(old_path))
        self.post(photo=image_file("two.png"))
        self.assertFalse(os.path.exists(old_path))

    def test_users_only_change_their_own_photo(self):
        self.post(photo=image_file())
        self.other_resident.refresh_from_db()
        self.assertFalse(self.other_resident.photo)


class StandardFeatureHardeningTests(BaseTestCase):
    def test_logout_shows_message_on_login_page(self):
        self.client.force_login(self.resident)
        response = self.client.post(reverse("accounts:logout"), follow=True)
        self.assertContains(response, "You have been logged out")

    def test_security_headers_present(self):
        response = self.client.get(reverse("accounts:login"))
        self.assertEqual(response["X-Frame-Options"], "DENY")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")

    def test_open_redirect_via_next_is_blocked(self):
        response = self.client.post(
            reverse("accounts:login") + "?next=https://evil.example.com/",
            {"username": "juan", "password": GOOD_PASSWORD, "next": "https://evil.example.com/"})
        self.assertNotIn("evil.example.com", response["Location"])

    def test_registration_form_has_csrf_token_and_validation_messages(self):
        page = self.client.get(reverse("accounts:register"))
        self.assertContains(page, "csrfmiddlewaretoken")
        response = self.client.post(reverse("accounts:register"), {})
        self.assertContains(response, "Please fix the errors below")

    def test_passwords_are_never_shown_or_stored_in_plain_text(self):
        self.client.post(reverse("accounts:register"), self.registration_data())
        user = User.objects.get(username="newuser")
        self.assertNotIn(GOOD_PASSWORD, user.password)
        self.assertTrue(user.password.startswith("pbkdf2_"))

    def test_staff_cannot_self_register_by_posting_role_or_barangay(self):
        self.client.post(reverse("accounts:register"), self.registration_data(role="STAFF", barangay=self.barangay.pk))
        user = User.objects.get(username="newuser")
        self.assertEqual(user.role, User.Role.RESIDENT)
        self.assertIsNone(user.barangay)

    def test_unknown_url_while_logged_in_shows_custom_404(self):
        self.client.force_login(self.resident)
        response = self.client.get("/nope/nope/")
        self.assertContains(response, "Page not found", status_code=404)
