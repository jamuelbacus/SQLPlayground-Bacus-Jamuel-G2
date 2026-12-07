import time

from django.contrib import messages
from django.db import transaction
from django.db.models import F
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils import timezone

from accounts.decorators import role_required
from accounts.models import CustomUser
from dashboard.forms import SqlSubmissionForm

from .curriculum import (
    LESSONS,
    LESSONS_BY_SLUG,
    LEVEL_SUMMARIES,
    LEVELS,
    lessons_for_level,
    next_lesson,
    previous_lesson,
)
from .engine import QueryError, results_match, run_query, schema_tables
from .models import LessonProgress


def _lesson_access(user):
    """Return completed, attempted, and unlocked lesson slugs."""
    rows = list(
        LessonProgress.objects.filter(user=user).values(
            "lesson_slug", "completed_at", "attempts"
        )
    )
    completed = {row["lesson_slug"] for row in rows if row["completed_at"]}
    attempted = {row["lesson_slug"] for row in rows if row["attempts"]}
    unlocked = set(completed)
    for lesson in LESSONS:
        if lesson.slug not in completed:
            unlocked.add(lesson.slug)
            break
    return completed, attempted, unlocked


def _progress_state(user):
    """Return the learner's lesson progress summary."""
    completed, attempted, unlocked = _lesson_access(user)
    total = len(LESSONS)
    completed_count = len(completed)
    percent = round((completed_count / total) * 100) if total else 0
    current = next((lesson for lesson in LESSONS if lesson.slug not in completed), None)
    return completed, attempted, unlocked, completed_count, total, percent, current


@role_required(CustomUser.Role.LEARNER)
def lesson_index(request):
    """Show all lessons grouped by level."""
    (
        completed,
        attempted,
        unlocked,
        completed_count,
        total,
        percent,
        current,
    ) = _progress_state(request.user)
    levels = []
    for level in LEVELS:
        levels.append(
            {
                "name": level,
                "description": LEVEL_SUMMARIES[level],
                "lessons": [
                    {
                        "lesson": lesson,
                        "completed": lesson.slug in completed,
                        "current": current is not None and lesson.slug == current.slug,
                        "locked": lesson.slug not in unlocked,
                        "in_progress": lesson.slug not in completed
                        and lesson.slug in unlocked
                        and (
                            lesson.slug in attempted
                            or (current is not None and lesson.slug == current.slug)
                        ),
                    }
                    for lesson in lessons_for_level(level)
                ],
            }
        )

    return render(
        request,
        "lessons/index.html",
        {
            "levels": levels,
            "completed_count": completed_count,
            "total_lessons": total,
            "progress_percent": percent,
            "current_lesson": current,
        },
    )


@role_required(CustomUser.Role.LEARNER)
def lesson_detail(request, slug):
    """Show one lesson, its saved SQL, and its last result."""
    lesson = LESSONS_BY_SLUG.get(slug)
    if lesson is None:
        raise Http404("Lesson not found")

    _, _, unlocked = _lesson_access(request.user)
    if slug not in unlocked:
        messages.info(request, "Finish the previous lesson first.")
        return redirect("lesson_index")

    if request.GET.get("reset"):
        request.session.pop(f"lesson_sql_{slug}", None)
        request.session.pop(f"lesson_result_{slug}", None)
        return redirect("lesson_detail", slug=slug)

    progress = LessonProgress.objects.filter(
        user=request.user, lesson_slug=slug
    ).first()
    up_next = next_lesson(lesson)
    down_previous = previous_lesson(lesson)

    return render(
        request,
        "lessons/detail.html",
        {
            "lesson": lesson,
            "editor_sql": request.session.get(f"lesson_sql_{slug}", lesson.starter_sql),
            "result": request.session.get(f"lesson_result_{slug}")
            or _empty_lesson_result(),
            "completed": bool(progress and progress.completed_at),
            "attempts": progress.attempts if progress else 0,
            "next_lesson": up_next,
            "previous_lesson": down_previous,
            "next_locked": up_next is not None and up_next.slug not in unlocked,
            "previous_locked": down_previous is not None
            and down_previous.slug not in unlocked,
            "lesson_number": lesson.order,
            "total_lessons": len(LESSONS),
            "database_schema": schema_tables(),
        },
    )


def _empty_lesson_result():
    """Return a lesson result with no rows and no error."""
    return {
        "passed": False,
        "message": "",
        "columns": [],
        "rows": [],
        "row_count": 0,
        "truncated": False,
        "error": "",
        "elapsed_ms": 0,
        "status": "",
        "status_label": "",
    }


def _record_lesson_attempt(user, slug):
    """Create or update the lesson progress and count one attempt."""
    progress, _ = LessonProgress.objects.get_or_create(user=user, lesson_slug=slug)
    LessonProgress.objects.filter(pk=progress.pk).update(
        attempts=F("attempts") + 1,
        updated_at=timezone.now(),
    )
    progress.refresh_from_db()
    return progress


def _result_from_query(actual, expected, lesson, elapsed_ms):
    """Return a lesson result that compares the learner and reference rows."""
    passed = results_match(actual, expected, lesson.ordered)
    if passed:
        message = lesson.success_message
        status = "success"
        status_label = "Passed"
    else:
        message = "Not quite yet. Compare your rows with the task and try again."
        status = "warning"
        status_label = "Try again"
    return {
        "passed": passed,
        "message": message,
        "columns": actual.columns,
        "rows": actual.rows,
        "row_count": len(actual.rows),
        "truncated": actual.truncated,
        "error": "",
        "elapsed_ms": elapsed_ms,
        "status": status,
        "status_label": status_label,
    }


def _mark_lesson_complete(progress):
    """Set the lesson completion time and refresh the progress row."""
    now = timezone.now()
    LessonProgress.objects.filter(pk=progress.pk).update(
        completed_at=now,
        updated_at=now,
    )
    progress.refresh_from_db()


@role_required(CustomUser.Role.LEARNER)
def lesson_check(request, slug):
    """Check one submitted SQL answer and save the result."""
    lesson = LESSONS_BY_SLUG.get(slug)
    if lesson is None:
        raise Http404("Lesson not found")
    if request.method != "POST":
        return redirect("lesson_detail", slug=slug)

    _, _, unlocked = _lesson_access(request.user)
    if slug not in unlocked:
        messages.info(request, "Finish the previous lesson first.")
        return redirect("lesson_index")

    sql = (request.POST.get("sql") or "").strip()
    form = SqlSubmissionForm({"sql": sql})

    with transaction.atomic():
        progress = _record_lesson_attempt(request.user, slug)
        result = _empty_lesson_result()

        if not form.is_valid():
            result["error"] = form.errors["sql"][0]
            result["message"] = "Your query could not run."
            result["status"] = "danger"
            result["status_label"] = "Error"
        else:
            started = time.perf_counter()
            try:
                actual = run_query(form.cleaned_data["sql"])
                expected = run_query(lesson.reference_sql)
                elapsed_ms = max(1, round((time.perf_counter() - started) * 1000))
                result = _result_from_query(actual, expected, lesson, elapsed_ms)
                if result["passed"] and progress.completed_at is None:
                    _mark_lesson_complete(progress)
            except QueryError as exception:
                elapsed_ms = max(1, round((time.perf_counter() - started) * 1000))
                result["message"] = "Your query could not run."
                result["error"] = str(exception)
                result["elapsed_ms"] = elapsed_ms
                result["status"] = "danger"
                result["status_label"] = "Error"

    request.session[f"lesson_sql_{slug}"] = sql
    request.session[f"lesson_result_{slug}"] = result
    return redirect("lesson_detail", slug=slug)
