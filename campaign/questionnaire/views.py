from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .decorators import master_required, player_required
from .forms import RegisterForm, ResponseForm
from .models import Question, Response, User
from .services import accept_response, reject_response, save_response


class RoleLoginView(LoginView):
    template_name = "auth/login.html"
    redirect_authenticated_user = True

    def get_success_url(self):
        user = self.request.user
        if user.is_master:
            return "/review/"
        return "/"


def register(request):
    if request.user.is_authenticated:
        return redirect("home")
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "Account created. Welcome!")
            return redirect("questionnaire")
    else:
        form = RegisterForm()
    return render(request, "auth/register.html", {"form": form})


@login_required
def home(request):
    if request.user.is_master:
        return redirect("master_dashboard")
    return redirect("questionnaire")


@player_required
def questionnaire_view(request):
    questions = list(Question.objects.all())
    responses = {
        r.question_id: r
        for r in Response.objects.filter(user=request.user, question__in=questions)
    }
    tabs = [
        {"label": "1 Point", "value": 1, "questions": []},
        {"label": "3 Points", "value": 3, "questions": []},
        {"label": "5 Points", "value": 5, "questions": []},
    ]
    by_value = {t["value"]: t for t in tabs}
    for q in questions:
        resp = responses.get(q.id)
        by_value[q.point_value]["questions"].append(
            {
                "question": q,
                "response": resp,
                "form": ResponseForm(instance=resp),
            }
        )
    return render(
        request,
        "questionnaire/player_questionnaire.html",
        {
            "tabs": tabs,
            "points": request.user.points,
        },
    )


@player_required
@require_POST
def save_response_view(request, question_id):
    question = get_object_or_404(Question, pk=question_id)
    form = ResponseForm(request.POST)
    if form.is_valid():
        save_response(
            user=request.user,
            question=question,
            answer_text=form.cleaned_data["answer_text"],
        )
        messages.success(request, "Response saved.")
    else:
        messages.error(request, "Could not save response.")
    tab = f"?tab={question.point_value}"
    return redirect(f"/{tab}#q-{question.id}")


@player_required
@require_POST
def submit_and_logout(request):
    # Final submission action for this session: log the player out.
    # Responses remain saved and editable on future logins.
    logout(request)
    # After logout, messages framework uses session; add message via fresh session by redirecting with query not possible.
    # So we store a cookie-like hint is overkill; instead redirect to login page which shows a static submitted message via GET param.
    return redirect("/login/?submitted=1")


@master_required
def master_dashboard(request):
    players = (
        User.objects.filter(role=User.Role.PLAYER)
        .order_by("username")
    )
    player_rows = []
    for p in players:
        player_rows.append(
            {
                "player": p,
                "total": p.responses.count(),
                "pending": p.responses.filter(status=Response.Status.PENDING).count(),
                "accepted": p.responses.filter(status=Response.Status.ACCEPTED).count(),
                "rejected": p.responses.filter(status=Response.Status.REJECTED).count(),
            }
        )
    return render(request, "review/master_dashboard.html", {"player_rows": player_rows})


@master_required
def master_player_responses(request, user_id):
    player = get_object_or_404(User, pk=user_id, role=User.Role.PLAYER)
    questions = list(Question.objects.all())
    responses = {r.question_id: r for r in Response.objects.filter(user=player)}
    tabs = [
        {"label": "1 Point", "value": 1, "items": []},
        {"label": "3 Points", "value": 3, "items": []},
        {"label": "5 Points", "value": 5, "items": []},
    ]
    by_value = {t["value"]: t for t in tabs}
    for q in questions:
        by_value[q.point_value]["items"].append({"question": q, "response": responses.get(q.id)})
    return render(
        request,
        "review/player_responses.html",
        {"player": player, "tabs": tabs},
    )


@master_required
@require_POST
def accept_response_view(request, response_id):
    response = get_object_or_404(Response, pk=response_id)
    accept_response(response_id=response.id)
    messages.success(request, f"Accepted response for {response.user.username}.")
    return redirect("master_player_responses", user_id=response.user_id)


@master_required
@require_POST
def reject_response_view(request, response_id):
    response = get_object_or_404(Response, pk=response_id)
    reject_response(response_id=response.id)
    messages.warning(request, f"Rejected response for {response.user.username}.")
    return redirect("master_player_responses", user_id=response.user_id)
