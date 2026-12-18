from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import Response, User


class RegisterForm(UserCreationForm):
    email = forms.EmailField(required=False)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email", "password1", "password2")

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.PLAYER
        user.points = 0
        user.email = self.cleaned_data.get("email", "")
        if commit:
            user.save()
        return user


class ResponseForm(forms.ModelForm):
    class Meta:
        model = Response
        fields = ("answer_text",)
        widgets = {
            "answer_text": forms.Textarea(
                attrs={
                    "rows": 4,
                    "placeholder": "Type your answer here...",
                    "class": "answer-input",
                }
            )
        }
        labels = {"answer_text": ""}
