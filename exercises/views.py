from datetime import date
from decimal import Decimal, InvalidOperation

from django.contrib.auth.decorators import login_required
from django.db.models import DecimalField, ExpressionWrapper, F, Prefetch, Q, Sum
from django.db.models.functions import TruncDate
from django.shortcuts import get_object_or_404, redirect, render

from .forms import AliasForm, ExerciseForm
from .models import Exercise, UserExerciseAlias


def visible_exercises(user):
    return Exercise.objects.filter(Q(owner__isnull=True) | Q(owner=user), is_active=True)


@login_required
def catalog(request):
    query = request.GET.get("q", "").strip()
    exercises = visible_exercises(request.user).prefetch_related(
        Prefetch(
            "aliases",
            queryset=UserExerciseAlias.objects.filter(user=request.user),
            to_attr="current_alias",
        )
    )
    if query:
        exercises = exercises.filter(
            Q(name__icontains=query)
            | Q(aliases__user=request.user, aliases__alias__icontains=query)
        ).distinct()
    if request.GET.get("load_kind"):
        exercises = exercises.filter(load_kind=request.GET["load_kind"])
    if request.GET.get("body_part"):
        exercises = exercises.filter(body_part=request.GET["body_part"])
    body_parts = (
        Exercise.objects.filter(owner__isnull=True)
        .exclude(body_part="")
        .values_list("body_part", flat=True)
        .distinct()
        .order_by("body_part")
    )
    return render(
        request,
        "exercises/catalog.html",
        {
            "exercises": exercises[:100],
            "query": query,
            "body_parts": body_parts,
        },
    )


@login_required
def detail(request, pk):
    exercise = get_object_or_404(visible_exercises(request.user), pk=pk)
    alias = UserExerciseAlias.objects.filter(user=request.user, exercise=exercise).first()
    from workouts.models import WorkoutSet

    completed_sets = WorkoutSet.objects.filter(
        workout_exercise__workout__user=request.user,
        workout_exercise__exercise=exercise,
        completed=True,
        workout_exercise__workout__status="completed",
    )
    date_options = list(
        completed_sets.annotate(
            performed_date=TruncDate("workout_exercise__workout__started_at")
        )
        .exclude(performed_date__isnull=True)
        .values_list("performed_date", flat=True)
        .distinct()
        .order_by("-performed_date")
    )
    date_values = {value.isoformat() for value in date_options}
    selected_date_values = []
    for raw_value in request.GET.getlist("date"):
        raw_value = raw_value.strip()
        if raw_value in date_values and raw_value not in selected_date_values:
            selected_date_values.append(raw_value)

    weight_options = list(
        completed_sets.filter(load_kg__isnull=False)
        .values_list("load_kg", flat=True)
        .distinct()
        .order_by("-load_kg")
    )
    selected_weights = []
    for raw_value in request.GET.getlist("weight"):
        try:
            parsed_weight = Decimal(raw_value.strip())
        except InvalidOperation:
            continue
        if parsed_weight in weight_options and parsed_weight not in selected_weights:
            selected_weights.append(parsed_weight)

    rep_options = list(
        completed_sets.filter(reps__isnull=False)
        .values_list("reps", flat=True)
        .distinct()
        .order_by("-reps")
    )
    selected_reps = []
    for raw_value in request.GET.getlist("reps"):
        try:
            parsed_reps = int(raw_value.strip())
        except ValueError:
            continue
        if parsed_reps in rep_options and parsed_reps not in selected_reps:
            selected_reps.append(parsed_reps)

    history_query = completed_sets.annotate(
        performed_date=TruncDate("workout_exercise__workout__started_at")
    )
    if selected_date_values:
        history_query = history_query.filter(
            performed_date__in=[date.fromisoformat(value) for value in selected_date_values]
        )
    if selected_weights:
        history_query = history_query.filter(load_kg__in=selected_weights)
    if selected_reps:
        history_query = history_query.filter(reps__in=selected_reps)
    history = history_query.select_related("workout_exercise__workout").order_by(
        "-workout_exercise__workout__started_at", "-pk"
    )

    totals = history.aggregate(
        total_reps=Sum("reps"),
        total_weight=Sum(
            ExpressionWrapper(
                F("reps") * F("load_kg"),
                output_field=DecimalField(max_digits=14, decimal_places=2),
            )
        ),
    )
    totals = {
        "reps": totals["total_reps"] or 0,
        "weight": totals["total_weight"] or Decimal("0"),
    }
    best_set = (
        completed_sets.filter(load_kg__isnull=False, reps__isnull=False)
        .order_by("-load_kg", "-reps")
        .values("load_kg", "reps")
        .first()
    )
    progress = {"best_load": best_set["load_kg"], "best_reps": best_set["reps"]} if best_set else {}
    date_filters = [
        {
            "value": value.isoformat(),
            "label": value.strftime("%d.%m.%Y"),
            "selected": value.isoformat() in selected_date_values,
        }
        for value in date_options
    ]
    return render(
        request,
        "exercises/detail.html",
        {
            "exercise": exercise,
            "alias_form": AliasForm(instance=alias),
            "history": history,
            "progress": progress,
            "date_filters": date_filters,
            "weight_options": weight_options,
            "rep_options": rep_options,
            "selected_date_values": selected_date_values,
            "selected_weights": selected_weights,
            "selected_reps": selected_reps,
            "has_filters": bool(selected_date_values or selected_weights or selected_reps),
            "totals": totals,
        },
    )


@login_required
def save_alias(request, pk):
    exercise = get_object_or_404(visible_exercises(request.user), pk=pk)
    alias = UserExerciseAlias.objects.filter(user=request.user, exercise=exercise).first()
    form = AliasForm(request.POST, instance=alias)
    if form.is_valid():
        value = form.save(commit=False)
        value.user, value.exercise = request.user, exercise
        if value.alias.strip():
            value.save()
    return redirect("exercise_detail", pk=pk)


@login_required
def create(request):
    form = ExerciseForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        exercise = form.save(commit=False)
        exercise.owner = request.user
        exercise.save()
        return redirect("exercise_detail", pk=exercise.pk)
    return render(request, "form_page.html", {"form": form, "title": "Новое упражнение"})


@login_required
def edit(request, pk):
    exercise = get_object_or_404(Exercise, pk=pk, owner=request.user, is_active=True)
    form = ExerciseForm(request.POST or None, instance=exercise)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("exercise_detail", pk=pk)
    return render(request, "form_page.html", {"form": form, "title": "Редактировать упражнение"})


@login_required
def archive(request, pk):
    exercise = get_object_or_404(Exercise, pk=pk, owner=request.user)
    if request.method == "POST":
        exercise.is_active = False
        exercise.save(update_fields=["is_active"])
    return redirect("exercise_catalog")
