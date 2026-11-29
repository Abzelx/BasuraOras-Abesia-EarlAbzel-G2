from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from accounts.decorators import role_required
from accounts.models import User

from . import utils
from .forms_review import StaffReviewForm
from .models import MissedReport

STAFF = User.Role.STAFF


def _barangay_reports(staff_user):
    """BR-25: staff see only reports for streets in their own barangay."""
    return MissedReport.objects.filter(schedule__street__barangay=staff_user.barangay).select_related(
        "user", "schedule__street", "handled_by"
    )


@role_required(STAFF)
def staff_report_list(request):
    reports = _barangay_reports(request.user)
    status = request.GET.get("status", "")
    if status in MissedReport.Status.values:
        reports = reports.filter(status=status)
    page_obj = utils.paginate(request, reports.order_by("-reported_at", "-id"))
    return render(request, "pickups/staff_report_list.html", {
        "page_obj": page_obj, "status": status, "statuses": MissedReport.Status.choices,
    })


@role_required(STAFF)
def staff_report_review(request, pk):
    if request.method == "POST":
        with transaction.atomic():
            # Lock the report row while we check and change it, so two staff members can't both
            # apply a status change at the same moment (the second one sees the new status).
            report = get_object_or_404(_barangay_reports(request.user).select_for_update(of=("self",)), pk=pk)
            if report.is_final:
                messages.error(request, "This report is already closed and can't be changed.")
                return redirect("pickups:staff_report_review", pk=report.pk)
            form = StaffReviewForm(request.POST, report=report)
            if form.is_valid():
                report.status = form.cleaned_data["status"]
                report.staff_response = form.cleaned_data["staff_response"].strip()
                report.handled_by = request.user
                if report.is_final:
                    report.resolved_at = timezone.now()
                report.save()  # status, handler and time are saved together
                messages.success(request, f"Report #{report.pk} marked as {report.get_status_display()}.")
                return redirect("pickups:staff_report_list")
        messages.error(request, "Please fix the errors below.")
        return render(request, "pickups/staff_report_review.html", {"report": report, "form": form})

    report = get_object_or_404(_barangay_reports(request.user), pk=pk)
    form = None if report.is_final else StaffReviewForm(report=report)
    return render(request, "pickups/staff_report_review.html", {"report": report, "form": form})
