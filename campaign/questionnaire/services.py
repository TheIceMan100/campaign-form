from django.db import transaction
from django.db.models import F

from .models import Response, User

POINTS_CAP = 100


def _clamp_points(value):
    return max(0, min(POINTS_CAP, value))


@transaction.atomic
def save_response(*, user, question, answer_text):
    """Create/update a player's response. Editing an ACCEPTED response rescinds points."""
    response = (
        Response.objects.select_for_update()
        .filter(user=user, question=question)
        .first()
    )
    if response is None:
        response = Response(user=user, question=question)

    if response.pk and response.status == Response.Status.ACCEPTED:
        # Rescind points for the previously accepted answer.
        player = User.objects.select_for_update().get(pk=user.pk)
        player.points = _clamp_points(player.points - question.point_value)
        player.save(update_fields=["points"])
        response.status = Response.Status.PENDING
    elif response.pk and response.status == Response.Status.REJECTED:
        # Re-enter review queue on edit.
        response.status = Response.Status.PENDING

    response.answer_text = answer_text
    response.save()
    return response


@transaction.atomic
def accept_response(*, response_id):
    response = Response.objects.select_for_update().select_related("question", "user").get(pk=response_id)
    if response.status == Response.Status.ACCEPTED:
        return response
    player = User.objects.select_for_update().get(pk=response.user_id)
    player.points = _clamp_points(player.points + response.question.point_value)
    player.save(update_fields=["points"])
    response.status = Response.Status.ACCEPTED
    response.save(update_fields=["status", "updated_at"])
    return response


@transaction.atomic
def reject_response(*, response_id):
    response = Response.objects.select_for_update().select_related("question", "user").get(pk=response_id)
    if response.status == Response.Status.ACCEPTED:
        player = User.objects.select_for_update().get(pk=response.user_id)
        player.points = _clamp_points(player.points - response.question.point_value)
        player.save(update_fields=["points"])
    if response.status != Response.Status.REJECTED:
        response.status = Response.Status.REJECTED
        response.save(update_fields=["status", "updated_at"])
    return response
