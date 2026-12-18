from django.contrib.auth.views import LogoutView
from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("questionnaire/", views.questionnaire_view, name="questionnaire"),
    path("register/", views.register, name="register"),
    path("login/", views.RoleLoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("responses/<int:question_id>/save/", views.save_response_view, name="save_response"),
    path("submit/", views.submit_and_logout, name="submit_and_logout"),
    path("review/", views.master_dashboard, name="master_dashboard"),
    path("review/player/<int:user_id>/", views.master_player_responses, name="master_player_responses"),
    path("review/response/<int:response_id>/accept/", views.accept_response_view, name="accept_response"),
    path("review/response/<int:response_id>/reject/", views.reject_response_view, name="reject_response"),
]
