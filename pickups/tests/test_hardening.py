"""PD3 hardening tests: access control, bad IDs, CSRF, pagination, duplicates, error pages."""
from datetime import timedelta
from unittest.mock import patch

from django.db import IntegrityError
from django.test import Client, RequestFactory
from django.urls import reverse
from django.utils import timezone
from django.views.defaults import server_error

from pickups.models import MissedReport

from .base import YESTERDAY, FAKE_TODAY, PickupTestCase

STAFF_ONLY = [
    ("schedule_list", []), ("schedule_create", []), ("schedule_edit", [1]), ("schedule_delete", [1]),
    ("staff_report_list", []), ("staff_report_review", [1]),
]
RESIDENT_ONLY = [("report_list", []), ("report_create", []), ("report_detail", [1]), ("report_edit", [1])]


class LoginAndRoleTests(PickupTestCase):
    def test_every_core_page_requires_login(self):
        for name, args in STAFF_ONLY + RESIDENT_ONLY:
            url = reverse(f"pickups:{name}", args=args)
            response = self.client.get(url)
            self.assertRedirects(response, f"{reverse('accounts:login')}?next={url}", msg_prefix=name)

    def test_anonymous_post_is_redirected_not_executed(self):
        response = self.client.post(reverse("pickups:schedule_delete", args=[self.monday.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(type(self.monday).objects.filter(pk=self.monday.pk).exists())

    def test_resident_blocked_from_every_staff_page_in_the_view(self):
        self.client.force_login(self.juan)
        for name, args in STAFF_ONLY:
            self.assertEqual(self.client.get(reverse(f"pickups:{name}", args=args)).status_code, 403, name)

    def test_staff_blocked_from_every_resident_page_in_the_view(self):
        self.client.force_login(self.staff)
        for name, args in RESIDENT_ONLY:
            self.assertEqual(self.client.get(reverse(f"pickups:{name}", args=args)).status_code, 403, name)

    def test_resident_cannot_post_a_status_change(self):
        report = self.make_report()
        self.client.force_login(self.juan)
        response = self.client.post(reverse("pickups:staff_report_review", args=[report.pk]),
                                    {"status": "RESOLVED", "staff_response": "self-approved"})
        self.assertEqual(response.status_code, 403)
        report.refresh_from_db()
        self.assertEqual(report.status, MissedReport.Status.SUBMITTED)

    def test_resident_cannot_create_schedule_by_post(self):
        self.client.force_login(self.juan)
        response = self.client.post(reverse("pickups:schedule_create"), {
            "street": self.street.pk, "day_of_week": 3, "start_time": "08:00", "end_time": "09:00"})
        self.assertEqual(response.status_code, 403)


class BadIdTests(PickupTestCase):
    def test_unknown_ids_return_404_not_a_crash(self):
        self.client.force_login(self.juan)
        for name in ("report_detail", "report_edit"):
            self.assertEqual(self.client.get(reverse(f"pickups:{name}", args=[999999])).status_code, 404)
        self.client.force_login(self.staff)
        for name in ("schedule_edit", "schedule_delete", "staff_report_review"):
            self.assertEqual(self.client.get(reverse(f"pickups:{name}", args=[999999])).status_code, 404)

    def test_non_numeric_id_is_404(self):
        self.client.force_login(self.juan)
        self.assertEqual(self.client.get("/reports/abc/").status_code, 404)

    def test_unknown_status_filter_is_ignored(self):
        self.client.force_login(self.juan)
        self.make_report()
        self.assertEqual(self.client.get(reverse("pickups:report_list"), {"status": "<script>"}).status_code, 200)


class CsrfTests(PickupTestCase):
    def test_post_without_csrf_token_is_rejected(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.juan)
        response = client.post(reverse("pickups:report_create"), {
            "schedule": self.sunday.pk, "collection_date": YESTERDAY.isoformat(), "description": "No token sent here."})
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, "could not be verified", status_code=403)
        self.assertEqual(MissedReport.objects.count(), 0)

    def test_forms_contain_csrf_token(self):
        self.client.force_login(self.juan)
        self.assertContains(self.client.get(reverse("pickups:report_create")), "csrfmiddlewaretoken")
        self.client.force_login(self.staff)
        self.assertContains(self.client.get(reverse("pickups:schedule_create")), "csrfmiddlewaretoken")
        self.assertContains(self.client.get(reverse("pickups:schedule_delete", args=[self.monday.pk])), "csrfmiddlewaretoken")


class ValidationTests(PickupTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.juan)

    def test_description_over_500_characters_rejected(self):
        response = self.client.post(reverse("pickups:report_create"), {
            "schedule": self.sunday.pk, "collection_date": YESTERDAY.isoformat(), "description": "x" * 501})
        self.assertIn("description", response.context["form"].errors)

    def test_description_of_only_spaces_rejected(self):
        response = self.client.post(reverse("pickups:report_create"), {
            "schedule": self.sunday.pk, "collection_date": YESTERDAY.isoformat(), "description": " " * 20})
        self.assertIn("description", response.context["form"].errors)

    def test_html_in_description_is_escaped_on_the_page(self):
        report = self.make_report()
        report.description = "<script>alert(1)</script>"
        report.save()
        response = self.client.get(reverse("pickups:report_detail", args=[report.pk]))
        self.assertNotContains(response, "<script>alert(1)</script>")
        self.assertContains(response, "&lt;script&gt;")

    def test_garbage_date_rejected(self):
        response = self.client.post(reverse("pickups:report_create"), {
            "schedule": self.sunday.pk, "collection_date": "not-a-date", "description": "The truck never came."})
        self.assertIn("collection_date", response.context["form"].errors)


class DuplicateSubmissionTests(PickupTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.juan)
        self.data = {"schedule": self.sunday.pk, "collection_date": YESTERDAY.isoformat(),
                     "description": "The truck never came to our street."}

    def test_submitting_twice_saves_only_one_report(self):
        self.client.post(reverse("pickups:report_create"), self.data)
        response = self.client.post(reverse("pickups:report_create"), self.data)
        self.assertContains(response, "already reported this collection")
        self.assertEqual(MissedReport.objects.count(), 1)

    def test_success_redirects_so_refresh_cannot_resubmit(self):
        response = self.client.post(reverse("pickups:report_create"), self.data)
        self.assertEqual(response.status_code, 302)

    def test_database_duplicate_error_is_handled_gracefully(self):
        with patch.object(MissedReport, "save", side_effect=IntegrityError("duplicate key")):
            response = self.client.post(reverse("pickups:report_create"), self.data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "already reported this collection")


class PaginationTests(PickupTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.juan)
        for i in range(12):  # 12 reports on 12 different dates
            self.make_report(when=FAKE_TODAY - timedelta(days=30 + i))

    def test_first_page_has_ten_and_second_has_two(self):
        url = reverse("pickups:report_list")
        self.assertEqual(len(self.client.get(url).context["page_obj"]), 10)
        self.assertEqual(len(self.client.get(url, {"page": 2}).context["page_obj"]), 2)

    def test_bad_page_numbers_do_not_crash(self):
        url = reverse("pickups:report_list")
        for page in ("abc", "0", "-3", "999"):
            self.assertEqual(self.client.get(url, {"page": page}).status_code, 200, page)

    def test_pagination_links_keep_the_status_filter(self):
        response = self.client.get(reverse("pickups:report_list"), {"status": "SUBMITTED"})
        self.assertContains(response, "status=SUBMITTED&amp;page=2")

    def test_staff_list_and_schedule_list_paginate(self):
        self.client.force_login(self.staff)
        self.assertEqual(len(self.client.get(reverse("pickups:staff_report_list")).context["page_obj"]), 10)
        self.assertEqual(self.client.get(reverse("pickups:schedule_list"), {"page": "x"}).status_code, 200)


class ReviewHardeningTests(PickupTestCase):
    def test_status_change_is_rejected_if_report_was_closed_meanwhile(self):
        report = self.make_report()
        self.client.force_login(self.staff)
        # another staff member closes the report after this one opened the page
        MissedReport.objects.filter(pk=report.pk).update(
            status="DISMISSED", staff_response="Duplicate.", handled_by=self.staff, resolved_at=timezone.now())
        response = self.client.post(reverse("pickups:staff_report_review", args=[report.pk]),
                                    {"status": "ACKNOWLEDGED", "staff_response": "late"}, follow=True)
        self.assertContains(response, "already closed")
        report.refresh_from_db()
        self.assertEqual(report.status, "DISMISSED")

    def test_review_form_offers_only_allowed_statuses(self):
        report = self.make_report()
        self.client.force_login(self.staff)
        form = self.client.get(reverse("pickups:staff_report_review", args=[report.pk])).context["form"]
        self.assertEqual([c[0] for c in form.fields["status"].choices], ["ACKNOWLEDGED", "DISMISSED"])


class ErrorPageTests(PickupTestCase):
    def test_unknown_url_shows_custom_404(self):
        response = self.client.get("/this/page/does/not/exist/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "Page not found", status_code=404)
        self.assertNotContains(response, "Traceback", status_code=404)

    def test_custom_500_page_has_no_debug_details(self):
        response = server_error(RequestFactory().get("/"))
        self.assertEqual(response.status_code, 500)
        self.assertIn(b"Something went wrong", response.content)
        self.assertNotIn(b"Traceback", response.content)

    def test_403_page_is_custom(self):
        self.client.force_login(self.juan)
        response = self.client.get(reverse("pickups:schedule_list"))
        self.assertContains(response, "Access denied", status_code=403)
