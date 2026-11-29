from datetime import timedelta

from django.core.paginator import Paginator
from django.utils import timezone

PAGE_SIZE = 10


def now_local():
    """Current time in the project time zone (Asia/Manila). Tests replace this to 'freeze' time."""
    return timezone.localtime()


def next_collection(schedules, today):
    """Return (date, schedule) for the soonest upcoming collection, or None."""
    best = None
    for schedule in schedules:
        days_ahead = (schedule.day_of_week - today.isoweekday()) % 7
        when = today + timedelta(days=days_ahead)
        if best is None or when < best[0]:
            best = (when, schedule)
    return best


def paginate(request, queryset, per_page=PAGE_SIZE):
    """One page of `queryset`, chosen by ?page=N.
    get_page() never crashes: ?page=abc gives page 1 and ?page=999 gives the last page."""
    return Paginator(queryset, per_page).get_page(request.GET.get("page"))
