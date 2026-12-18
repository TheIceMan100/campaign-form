from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q


class User(AbstractUser):
    class Role(models.TextChoices):
        PLAYER = "PLAYER", "Player"
        MASTER = "MASTER", "Master"

    role = models.CharField(max_length=10, choices=Role.choices, default=Role.PLAYER)
    points = models.PositiveSmallIntegerField(default=0)

    @property
    def is_player(self):
        return self.role == self.Role.PLAYER

    @property
    def is_master(self):
        return self.role == self.Role.MASTER

    @property
    def points_display(self):
        return f"{self.points} / 100"


class Question(models.Model):
    class PointValue(models.IntegerChoices):
        ONE = 1, "1 Point"
        THREE = 3, "3 Points"
        FIVE = 5, "5 Points"

    point_value = models.PositiveSmallIntegerField(choices=PointValue.choices)
    text = models.TextField()
    order = models.PositiveIntegerField()
    source_key = models.CharField(max_length=32, unique=True)

    class Meta:
        ordering = ["point_value", "order"]

    def __str__(self):
        return f"[{self.point_value}pt #{self.order}] {self.text[:60]}"


class Response(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        ACCEPTED = "ACCEPTED", "Accepted"
        REJECTED = "REJECTED", "Rejected"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="responses")
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="responses")
    answer_text = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "question"], name="unique_user_question_response"),
        ]
        ordering = ["question__point_value", "question__order"]

    def __str__(self):
        return f"{self.user} - Q{self.question_id} ({self.status})"
