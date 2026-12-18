from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import Question, Response, User


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    fieldsets = DjangoUserAdmin.fieldsets + (
        ("Campaign", {"fields": ("role", "points")}),
    )
    list_display = ("username", "email", "role", "points", "is_staff", "is_active")
    list_filter = ("role", "is_staff", "is_superuser", "is_active")
    list_editable = ("role", "points")


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ("source_key", "point_value", "order", "short_text")
    list_filter = ("point_value",)
    ordering = ("point_value", "order")
    search_fields = ("text", "source_key")

    def short_text(self, obj):
        return obj.text[:80]


@admin.register(Response)
class ResponseAdmin(admin.ModelAdmin):
    list_display = ("user", "question", "status", "updated_at")
    list_filter = ("status", "question__point_value")
    search_fields = ("user__username", "question__text", "answer_text")
