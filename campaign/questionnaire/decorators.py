from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect


def player_required(view_func):
    @login_required
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_player:
            messages.error(request, "Players only.")
            return redirect("master_dashboard")
        return view_func(request, *args, **kwargs)

    return _wrapped


def master_required(view_func):
    @login_required
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_master:
            messages.error(request, "Masters only.")
            return redirect("questionnaire")
        return view_func(request, *args, **kwargs)

    return _wrapped
