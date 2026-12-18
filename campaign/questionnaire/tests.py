from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Question, Response, User
from .services import accept_response, reject_response, save_response


class BaseSetupMixin:
    @classmethod
    def setUpTestData(cls):
        cls.player = User.objects.create_user(
            username="player1", password="pass12345!", role=User.Role.PLAYER
        )
        cls.player2 = User.objects.create_user(
            username="player2", password="pass12345!", role=User.Role.PLAYER
        )
        cls.master = User.objects.create_user(
            username="master1", password="pass12345!", role=User.Role.MASTER
        )
        cls.q1 = Question.objects.create(
            point_value=1, text="One point question", order=1, source_key="1pt-01"
        )
        cls.q3 = Question.objects.create(
            point_value=3, text="Three point question", order=1, source_key="3pt-01"
        )
        cls.q5 = Question.objects.create(
            point_value=5, text="Five point question", order=1, source_key="5pt-01"
        )


class UserModelTests(BaseSetupMixin, TestCase):
    def test_new_user_defaults(self):
        user = User.objects.create_user(username="newbie", password="pass12345!")
        self.assertEqual(user.role, User.Role.PLAYER)
        self.assertEqual(user.points, 0)
        self.assertTrue(user.is_player)
        self.assertFalse(user.is_master)

    def test_master_role_properties(self):
        self.assertTrue(self.master.is_master)
        self.assertFalse(self.master.is_player)

    def test_points_display(self):
        self.player.points = 42
        self.player.save(update_fields=["points"])
        self.assertEqual(self.player.points_display, "42 / 100")


class RegistrationTests(TestCase):
    def test_register_page_loads(self):
        res = self.client.get(reverse("register"))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Create your account")

    def test_register_creates_player_and_logs_in(self):
        res = self.client.post(
            reverse("register"),
            {
                "username": "newplayer",
                "email": "np@example.com",
                "password1": "StrongPass123!",
                "password2": "StrongPass123!",
            },
        )
        self.assertRedirects(res, reverse("questionnaire"))
        user = User.objects.get(username="newplayer")
        self.assertEqual(user.role, User.Role.PLAYER)
        self.assertEqual(user.points, 0)
        self.assertEqual(user.email, "np@example.com")
        # logged in
        home = self.client.get(reverse("questionnaire"))
        self.assertEqual(home.status_code, 200)

    def test_register_cannot_set_master_role_or_points_via_post(self):
        res = self.client.post(
            reverse("register"),
            {
                "username": "sneaky",
                "password1": "StrongPass123!",
                "password2": "StrongPass123!",
                "role": "MASTER",
                "points": 999,
            },
        )
        self.assertRedirects(res, reverse("questionnaire"))
        user = User.objects.get(username="sneaky")
        self.assertEqual(user.role, User.Role.PLAYER)
        self.assertEqual(user.points, 0)

    def test_authenticated_user_redirected_from_register(self):
        user = User.objects.create_user(username="p", password="pass12345!")
        self.client.force_login(user)
        res = self.client.get(reverse("register"))
        self.assertRedirects(res, reverse("home"), fetch_redirect_response=False)


class LoginLogoutTests(BaseSetupMixin, TestCase):
    def test_login_page_loads(self):
        res = self.client.get(reverse("login"))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Log in")

    def test_player_login_redirects_home_then_questionnaire(self):
        res = self.client.post(
            reverse("login"), {"username": "player1", "password": "pass12345!"}
        )
        self.assertEqual(res.status_code, 302)
        self.assertEqual(res.url, "/")
        res2 = self.client.get("/")
        self.assertRedirects(res2, reverse("questionnaire"))

    def test_master_login_redirects_to_review(self):
        res = self.client.post(
            reverse("login"), {"username": "master1", "password": "pass12345!"}, follow=False
        )
        self.assertEqual(res.status_code, 302)
        self.assertEqual(res.url, "/review/")

    def test_invalid_login_shows_error(self):
        res = self.client.post(
            reverse("login"), {"username": "player1", "password": "wrong"}
        )
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Please check your username and password")

    def test_logout_requires_post_and_logs_out(self):
        self.client.force_login(self.player)
        # GET should not log out (LogoutView requires POST by default in Django 5+/6)
        res_get = self.client.get(reverse("logout"))
        self.assertEqual(res_get.status_code, 405)
        # still logged in
        res = self.client.get(reverse("questionnaire"))
        self.assertEqual(res.status_code, 200)

        res_post = self.client.post(reverse("logout"))
        self.assertEqual(res_post.status_code, 302)
        res2 = self.client.get(reverse("questionnaire"))
        self.assertEqual(res2.status_code, 302)
        self.assertIn(reverse("login"), res2.url)

    def test_submit_shows_confirmation_on_login_page(self):
        res = self.client.get(reverse("login") + "?submitted=1")
        self.assertContains(res, "Your responses have been submitted")


class AccessControlTests(BaseSetupMixin, TestCase):
    def test_anonymous_redirected_from_questionnaire(self):
        res = self.client.get(reverse("questionnaire"))
        self.assertEqual(res.status_code, 302)
        self.assertIn(reverse("login"), res.url)

    def test_anonymous_redirected_from_review(self):
        res = self.client.get(reverse("master_dashboard"))
        self.assertEqual(res.status_code, 302)
        self.assertIn(reverse("login"), res.url)

    def test_player_cannot_access_master_dashboard(self):
        self.client.force_login(self.player)
        res = self.client.get(reverse("master_dashboard"))
        self.assertRedirects(res, reverse("questionnaire"))

    def test_player_cannot_access_master_player_responses(self):
        self.client.force_login(self.player)
        res = self.client.get(reverse("master_player_responses", args=[self.player.id]))
        self.assertRedirects(res, reverse("questionnaire"))

    def test_player_cannot_accept_or_reject(self):
        resp = Response.objects.create(user=self.player, question=self.q1, answer_text="hi")
        self.client.force_login(self.player)
        res = self.client.post(reverse("accept_response", args=[resp.id]))
        self.assertRedirects(res, reverse("questionnaire"))
        resp.refresh_from_db()
        self.assertEqual(resp.status, Response.Status.PENDING)

        res = self.client.post(reverse("reject_response", args=[resp.id]))
        self.assertRedirects(res, reverse("questionnaire"))
        resp.refresh_from_db()
        self.assertEqual(resp.status, Response.Status.PENDING)

    def test_master_cannot_access_questionnaire(self):
        self.client.force_login(self.master)
        res = self.client.get(reverse("questionnaire"))
        self.assertRedirects(res, reverse("master_dashboard"))

    def test_master_cannot_save_player_response(self):
        self.client.force_login(self.master)
        res = self.client.post(
            reverse("save_response", args=[self.q1.id]), {"answer_text": "nope"}
        )
        self.assertRedirects(res, reverse("master_dashboard"))
        self.assertFalse(Response.objects.filter(user=self.master).exists())

    def test_master_cannot_submit_as_player(self):
        self.client.force_login(self.master)
        res = self.client.post(reverse("submit_and_logout"))
        self.assertRedirects(res, reverse("master_dashboard"))
        # master still logged in
        res2 = self.client.get(reverse("master_dashboard"))
        self.assertEqual(res2.status_code, 200)


class QuestionnaireViewTests(BaseSetupMixin, TestCase):
    def test_questionnaire_renders_all_point_tabs_and_questions(self):
        self.client.force_login(self.player)
        res = self.client.get(reverse("questionnaire"))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "1 Point")
        self.assertContains(res, "3 Points")
        self.assertContains(res, "5 Points")
        self.assertContains(res, self.q1.text)
        self.assertContains(res, self.q3.text)
        self.assertContains(res, self.q5.text)
        self.assertContains(res, "Points: 0 / 100")

    def test_questionnaire_shows_existing_response_and_status(self):
        Response.objects.create(
            user=self.player, question=self.q1, answer_text="My answer", status=Response.Status.REJECTED
        )
        self.client.force_login(self.player)
        res = self.client.get(reverse("questionnaire"))
        self.assertContains(res, "My answer")
        self.assertContains(res, "Rejected")
        self.assertContains(res, "Your response was rejected")


class SaveResponseTests(BaseSetupMixin, TestCase):
    def test_player_can_save_response(self):
        self.client.force_login(self.player)
        res = self.client.post(
            reverse("save_response", args=[self.q1.id]),
            {"answer_text": "First answer"},
        )
        self.assertEqual(res.status_code, 302)
        resp = Response.objects.get(user=self.player, question=self.q1)
        self.assertEqual(resp.answer_text, "First answer")
        self.assertEqual(resp.status, Response.Status.PENDING)

    def test_player_can_update_response_text(self):
        Response.objects.create(user=self.player, question=self.q1, answer_text="old")
        self.client.force_login(self.player)
        self.client.post(
            reverse("save_response", args=[self.q1.id]),
            {"answer_text": "new"},
        )
        resp = Response.objects.get(user=self.player, question=self.q1)
        self.assertEqual(resp.answer_text, "new")

    def test_saving_creates_only_one_response_per_question(self):
        self.client.force_login(self.player)
        self.client.post(reverse("save_response", args=[self.q1.id]), {"answer_text": "a"})
        self.client.post(reverse("save_response", args=[self.q1.id]), {"answer_text": "b"})
        self.assertEqual(Response.objects.filter(user=self.player, question=self.q1).count(), 1)

    def test_editing_accepted_response_rescinds_points_and_resets_status(self):
        # accept first
        Response.objects.create(
            user=self.player, question=self.q3, answer_text="accepted ans", status=Response.Status.ACCEPTED
        )
        self.player.points = 3
        self.player.save(update_fields=["points"])

        self.client.force_login(self.player)
        self.client.post(
            reverse("save_response", args=[self.q3.id]),
            {"answer_text": "changed"},
        )
        self.player.refresh_from_db()
        resp = Response.objects.get(user=self.player, question=self.q3)
        self.assertEqual(self.player.points, 0)
        self.assertEqual(resp.status, Response.Status.PENDING)
        self.assertEqual(resp.answer_text, "changed")

    def test_editing_rejected_response_sets_pending(self):
        Response.objects.create(
            user=self.player, question=self.q1, answer_text="no", status=Response.Status.REJECTED
        )
        self.client.force_login(self.player)
        self.client.post(
            reverse("save_response", args=[self.q1.id]),
            {"answer_text": "revised"},
        )
        resp = Response.objects.get(user=self.player, question=self.q1)
        self.assertEqual(resp.status, Response.Status.PENDING)
        self.assertEqual(resp.answer_text, "revised")

    def test_save_requires_post(self):
        self.client.force_login(self.player)
        res = self.client.get(reverse("save_response", args=[self.q1.id]))
        self.assertEqual(res.status_code, 405)

    def test_anonymous_cannot_save(self):
        res = self.client.post(
            reverse("save_response", args=[self.q1.id]), {"answer_text": "x"}
        )
        self.assertEqual(res.status_code, 302)
        self.assertIn(reverse("login"), res.url)
        self.assertEqual(Response.objects.count(), 0)


class SubmitAndLogoutTests(BaseSetupMixin, TestCase):
    def test_submit_logs_player_out_and_redirects_to_login(self):
        self.client.force_login(self.player)
        res = self.client.post(reverse("submit_and_logout"))
        self.assertRedirects(res, "/login/?submitted=1")
        # logged out now
        res2 = self.client.get(reverse("questionnaire"))
        self.assertEqual(res2.status_code, 302)
        self.assertIn(reverse("login"), res2.url)

    def test_submit_preserves_saved_responses(self):
        Response.objects.create(user=self.player, question=self.q1, answer_text="saved")
        self.client.force_login(self.player)
        self.client.post(reverse("submit_and_logout"))
        self.assertTrue(Response.objects.filter(user=self.player, question=self.q1, answer_text="saved").exists())

    def test_submit_requires_post(self):
        self.client.force_login(self.player)
        res = self.client.get(reverse("submit_and_logout"))
        self.assertEqual(res.status_code, 405)


class MasterReviewTests(BaseSetupMixin, TestCase):
    def test_master_dashboard_lists_players(self):
        self.client.force_login(self.master)
        res = self.client.get(reverse("master_dashboard"))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "player1")
        self.assertContains(res, "player2")
        # master is shown in the header but must not appear as a player row
        player_rows = res.context["player_rows"]
        usernames = [row["player"].username for row in player_rows]
        self.assertIn("player1", usernames)
        self.assertIn("player2", usernames)
        self.assertNotIn("master1", usernames)

    def test_master_can_view_player_responses(self):
        Response.objects.create(user=self.player, question=self.q1, answer_text="player answer")
        self.client.force_login(self.master)
        res = self.client.get(reverse("master_player_responses", args=[self.player.id]))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "player answer")
        self.assertContains(res, self.q1.text)

    def test_master_cannot_view_master_as_player_detail(self):
        self.client.force_login(self.master)
        res = self.client.get(reverse("master_player_responses", args=[self.master.id]))
        self.assertEqual(res.status_code, 404)

    def test_master_accept_awards_points(self):
        resp = Response.objects.create(user=self.player, question=self.q5, answer_text="yes")
        self.client.force_login(self.master)
        res = self.client.post(reverse("accept_response", args=[resp.id]))
        self.assertRedirects(res, reverse("master_player_responses", args=[self.player.id]))
        resp.refresh_from_db()
        self.player.refresh_from_db()
        self.assertEqual(resp.status, Response.Status.ACCEPTED)
        self.assertEqual(self.player.points, 5)

    def test_master_reject_marks_rejected_no_points(self):
        resp = Response.objects.create(user=self.player, question=self.q5, answer_text="no")
        self.client.force_login(self.master)
        res = self.client.post(reverse("reject_response", args=[resp.id]))
        self.assertRedirects(res, reverse("master_player_responses", args=[self.player.id]))
        resp.refresh_from_db()
        self.player.refresh_from_db()
        self.assertEqual(resp.status, Response.Status.REJECTED)
        self.assertEqual(self.player.points, 0)

    def test_rejecting_accepted_response_rescinds_points(self):
        resp = Response.objects.create(
            user=self.player, question=self.q5, answer_text="yes", status=Response.Status.ACCEPTED
        )
        self.player.points = 5
        self.player.save(update_fields=["points"])
        self.client.force_login(self.master)
        self.client.post(reverse("reject_response", args=[resp.id]))
        resp.refresh_from_db()
        self.player.refresh_from_db()
        self.assertEqual(resp.status, Response.Status.REJECTED)
        self.assertEqual(self.player.points, 0)

    def test_accept_is_idempotent_no_double_points(self):
        resp = Response.objects.create(user=self.player, question=self.q3, answer_text="yes")
        self.client.force_login(self.master)
        self.client.post(reverse("accept_response", args=[resp.id]))
        self.client.post(reverse("accept_response", args=[resp.id]))
        self.player.refresh_from_db()
        self.assertEqual(self.player.points, 3)

    def test_accept_reject_accept_reject_consistent(self):
        resp = Response.objects.create(user=self.player, question=self.q3, answer_text="yes")
        self.client.force_login(self.master)
        self.client.post(reverse("accept_response", args=[resp.id]))
        self.player.refresh_from_db(); resp.refresh_from_db()
        self.assertEqual((self.player.points, resp.status), (3, Response.Status.ACCEPTED))

        self.client.post(reverse("reject_response", args=[resp.id]))
        self.player.refresh_from_db(); resp.refresh_from_db()
        self.assertEqual((self.player.points, resp.status), (0, Response.Status.REJECTED))

        self.client.post(reverse("accept_response", args=[resp.id]))
        self.player.refresh_from_db(); resp.refresh_from_db()
        self.assertEqual((self.player.points, resp.status), (3, Response.Status.ACCEPTED))

        self.client.post(reverse("reject_response", args=[resp.id]))
        self.player.refresh_from_db(); resp.refresh_from_db()
        self.assertEqual((self.player.points, resp.status), (0, Response.Status.REJECTED))

    def test_points_capped_at_100(self):
        self.player.points = 99
        self.player.save(update_fields=["points"])
        resp = Response.objects.create(user=self.player, question=self.q5, answer_text="big")
        self.client.force_login(self.master)
        self.client.post(reverse("accept_response", args=[resp.id]))
        self.player.refresh_from_db()
        self.assertEqual(self.player.points, 100)

    def test_points_floor_at_zero_on_rescind(self):
        # simulate inconsistent state: accepted but points already 0
        resp = Response.objects.create(
            user=self.player, question=self.q5, answer_text="x", status=Response.Status.ACCEPTED
        )
        self.player.points = 0
        self.player.save(update_fields=["points"])
        self.client.force_login(self.master)
        self.client.post(reverse("reject_response", args=[resp.id]))
        self.player.refresh_from_db()
        self.assertEqual(self.player.points, 0)

    def test_accept_requires_post(self):
        resp = Response.objects.create(user=self.player, question=self.q1, answer_text="x")
        self.client.force_login(self.master)
        res = self.client.get(reverse("accept_response", args=[resp.id]))
        self.assertEqual(res.status_code, 405)

    def test_reject_requires_post(self):
        resp = Response.objects.create(user=self.player, question=self.q1, answer_text="x")
        self.client.force_login(self.master)
        res = self.client.get(reverse("reject_response", args=[resp.id]))
        self.assertEqual(res.status_code, 405)


class ServiceLayerTests(BaseSetupMixin, TestCase):
    def test_save_response_creates_then_updates(self):
        r = save_response(user=self.player, question=self.q1, answer_text="a")
        self.assertEqual(r.status, Response.Status.PENDING)
        r2 = save_response(user=self.player, question=self.q1, answer_text="b")
        self.assertEqual(r.id, r2.id)
        self.assertEqual(r2.answer_text, "b")

    def test_accept_response_awards_and_is_idempotent(self):
        resp = Response.objects.create(user=self.player, question=self.q3, answer_text="x")
        accept_response(response_id=resp.id)
        self.player.refresh_from_db()
        self.assertEqual(self.player.points, 3)
        accept_response(response_id=resp.id)
        self.player.refresh_from_db()
        self.assertEqual(self.player.points, 3)

    def test_reject_response_noop_for_pending(self):
        resp = Response.objects.create(user=self.player, question=self.q3, answer_text="x")
        reject_response(response_id=resp.id)
        self.player.refresh_from_db()
        resp.refresh_from_db()
        self.assertEqual(resp.status, Response.Status.REJECTED)
        self.assertEqual(self.player.points, 0)

    def test_edit_accepted_rescinds_via_service(self):
        resp = Response.objects.create(
            user=self.player, question=self.q5, answer_text="ok", status=Response.Status.ACCEPTED
        )
        self.player.points = 5
        self.player.save(update_fields=["points"])
        save_response(user=self.player, question=self.q5, answer_text="changed")
        self.player.refresh_from_db()
        resp.refresh_from_db()
        self.assertEqual(self.player.points, 0)
        self.assertEqual(resp.status, Response.Status.PENDING)


class QuestionLoadingTests(TestCase):
    def test_load_questions_command_loads_and_skips_placeholders(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            questions_dir = base / "campaign" / "Questions"
            questions_dir.mkdir(parents=True)
            (questions_dir / "1PointQuestions.txt").write_text("Q1 one\nQ1 two\n", encoding="utf-8")
            (questions_dir / "3PointQuestions.txt").write_text("Q3 one\n\n", encoding="utf-8")
            (questions_dir / "5PointQuestions.txt").write_text(
                "Q5 one\nplaceholder\nPLACEHOLDER\n  \n", encoding="utf-8"
            )

            with override_settings(BASE_DIR=base):
                call_command("load_questions")

            self.assertEqual(Question.objects.count(), 4)
            self.assertEqual(Question.objects.filter(point_value=1).count(), 2)
            self.assertEqual(Question.objects.filter(point_value=3).count(), 1)
            self.assertEqual(Question.objects.filter(point_value=5).count(), 1)
            self.assertTrue(Question.objects.filter(source_key="5pt-01", text="Q5 one").exists())
            self.assertFalse(Question.objects.filter(text__iexact="placeholder").exists())

    def test_load_questions_is_idempotent(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            questions_dir = base / "campaign" / "Questions"
            questions_dir.mkdir(parents=True)
            (questions_dir / "1PointQuestions.txt").write_text("Q1 one\n", encoding="utf-8")
            (questions_dir / "3PointQuestions.txt").write_text("Q3 one\n", encoding="utf-8")
            (questions_dir / "5PointQuestions.txt").write_text("Q5 one\n", encoding="utf-8")
            with override_settings(BASE_DIR=base):
                call_command("load_questions")
                call_command("load_questions")
            self.assertEqual(Question.objects.count(), 3)

    def test_load_questions_preserves_order(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            questions_dir = base / "campaign" / "Questions"
            questions_dir.mkdir(parents=True)
            (questions_dir / "1PointQuestions.txt").write_text("First\nSecond\nThird\n", encoding="utf-8")
            (questions_dir / "3PointQuestions.txt").write_text("", encoding="utf-8")
            (questions_dir / "5PointQuestions.txt").write_text("", encoding="utf-8")
            with override_settings(BASE_DIR=base):
                call_command("load_questions")
            texts = list(Question.objects.filter(point_value=1).order_by("order").values_list("text", flat=True))
            self.assertEqual(texts, ["First", "Second", "Third"])


class QuestionModelTests(TestCase):
    def test_question_ordering(self):
        Question.objects.create(point_value=5, text="5", order=1, source_key="5pt-01")
        Question.objects.create(point_value=1, text="1", order=2, source_key="1pt-02")
        Question.objects.create(point_value=1, text="1b", order=1, source_key="1pt-01")
        qs = list(Question.objects.values_list("source_key", flat=True))
        self.assertEqual(qs, ["1pt-01", "1pt-02", "5pt-01"])

    def test_response_unique_per_user_question(self):
        user = User.objects.create_user(username="u", password="pass12345!")
        q = Question.objects.create(point_value=1, text="q", order=1, source_key="1pt-01")
        Response.objects.create(user=user, question=q, answer_text="a")
        from django.db import IntegrityError
        with self.assertRaises(IntegrityError):
            Response.objects.create(user=user, question=q, answer_text="b")
