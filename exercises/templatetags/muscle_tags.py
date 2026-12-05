from django import template

register = template.Library()

# Dataset names and aliases mapped to regions in the front and back drawings.
MUSCLE_REGIONS = {
    "neck": ("Шея", "neck|sternocleidomastoid|levator scapulae"),
    "chest": ("Грудь", "chest|pectorals|upper chest"),
    "shoulders": ("Плечи", "shoulders|deltoids|delts|rear deltoids|rotator cuff"),
    "biceps": ("Бицепсы", "biceps|brachialis"),
    "triceps": ("Трицепсы", "triceps"),
    "forearms": ("Предплечья", "forearms|grip muscles|hands|wrists|wrist extensors|wrist flexors"),
    "abs": ("Пресс", "abs|abdominals|lower abs|core"),
    "obliques": ("Косые мышцы живота", "obliques|serratus anterior"),
    "upper_back": ("Верх спины", "upper back|upper back|trapezius|traps|rhomboids|back"),
    "lats": ("Широчайшие", "lats|latissimus dorsi|back"),
    "lower_back": ("Поясница", "lower back|lower back|spine|back"),
    "glutes": ("Ягодицы", "glutes|abductors"),
    "quads": ("Квадрицепсы", "quads|quadriceps|hip flexors"),
    "adductors": ("Приводящие мышцы бедра", "adductors|groin|inner thighs"),
    "hamstrings": ("Задняя поверхность бедра", "hamstrings"),
    "calves": ("Икры", "calves|soleus"),
    "shins": ("Голени", "shins|ankle stabilizers|ankles|feet"),
}


@register.inclusion_tag("workouts/_muscle_map.html")
def workout_muscle_map(items):
    primary_names = set()
    secondary_names = set()
    for item in items:
        if item.exercise_id:
            exercise = item.exercise
            if exercise.target.strip():
                primary_names.add(exercise.target.strip().casefold())
            for name in exercise.secondary_muscles or []:
                if isinstance(name, str) and name.strip():
                    secondary_names.add(name.strip().casefold())

    names = primary_names | secondary_names
    region_classes = {}
    muscle_labels = []
    matched_names = set()
    for region, (label, aliases) in MUSCLE_REGIONS.items():
        matches = names.intersection(aliases.split("|"))
        if matches:
            region_classes[region] = "is-primary" if matches & primary_names else "is-secondary"
            muscle_labels.append(label)
            matched_names.update(matches)

    muscle_labels.extend(sorted(names - matched_names))
    return {"region_classes": region_classes, "muscle_labels": muscle_labels}
