from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from questionnaire.models import Question

QUESTION_FILES = [
    (1, "1PointQuestions.txt"),
    (3, "3PointQuestions.txt"),
    (5, "5PointQuestions.txt"),
]

PLACEHOLDER_VALUES = {"placeholder", "tbd", "todo"}


class Command(BaseCommand):
    help = "Load campaign questions from campaign/campaign/Questions/*.txt files."

    def handle(self, *args, **options):
        base = Path(settings.BASE_DIR) / "campaign" / "Questions"
        created = 0
        updated = 0
        skipped = 0

        for point_value, filename in QUESTION_FILES:
            path = base / filename
            if not path.exists():
                self.stderr.write(self.style.ERROR(f"Missing file: {path}"))
                continue

            order = 0
            for raw_line in path.read_text(encoding="utf-8").splitlines():
                text = raw_line.strip()
                if not text:
                    continue
                if text.lower() in PLACEHOLDER_VALUES:
                    skipped += 1
                    continue
                order += 1
                source_key = f"{point_value}pt-{order:02d}"
                obj, was_created = Question.objects.update_or_create(
                    source_key=source_key,
                    defaults={
                        "point_value": point_value,
                        "text": text,
                        "order": order,
                    },
                )
                if was_created:
                    created += 1
                else:
                    updated += 1

            self.stdout.write(f"{filename}: loaded {order} questions ({point_value} pt).")

        self.stdout.write(
            self.style.SUCCESS(
                f"Done. Created: {created}, Updated: {updated}, Skipped placeholders/blank: {skipped}"
            )
        )
