from io import StringIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings

ENV = {"SEED_ADMIN_PASSWORD": "admin-pass-123", "SEED_PLAYER_PASSWORD": "player-pass-123"}


class SeedTests(TestCase):
    def run_seed(self):
        call_command("seed", stdout=StringIO(), stderr=StringIO())

    @mock.patch.dict("os.environ", ENV)
    def test_creates_grader_accounts_and_is_idempotent(self):
        self.run_seed()
        self.run_seed()
        User = get_user_model()
        self.assertEqual(User.objects.count(), 3)
        admin = User.objects.get(username="admin@example.com")
        self.assertTrue(admin.is_superuser and admin.is_staff)
        self.assertTrue(admin.check_password("admin-pass-123"))
        for name in ("player1@example.com", "player2@example.com"):
            u = User.objects.get(username=name)
            self.assertFalse(u.is_staff)
            self.assertTrue(u.check_password("player-pass-123"))

    @mock.patch.dict("os.environ", ENV)
    def test_seeded_player_can_log_in(self):
        self.run_seed()
        r = self.client.post("/accounts/login/", {"username": "player1@example.com", "password": "player-pass-123"})
        self.assertRedirects(r, "/", fetch_redirect_response=False)

    @override_settings(DEBUG=False)
    @mock.patch.dict("os.environ", {}, clear=True)
    def test_missing_passwords_do_not_crash(self):
        self.run_seed()
        self.assertFalse(get_user_model().objects.get(username="admin@example.com").has_usable_password())


class AuthFlowTests(TestCase):
    def test_pages_require_login(self):
        for url in ("/", "/instructions/", "/play/"):
            r = self.client.get(url)
            self.assertEqual(r.status_code, 302)
            self.assertIn("/accounts/login/", r["Location"])

    def test_signup_logs_in_and_logout_works(self):
        r = self.client.post(
            "/accounts/signup/",
            {"username": "wanderer", "password1": "yellow-wallpaper-9", "password2": "yellow-wallpaper-9"},
        )
        self.assertRedirects(r, "/", fetch_redirect_response=False)
        self.assertEqual(self.client.get("/").status_code, 200)
        self.client.post("/accounts/logout/")
        self.assertEqual(self.client.get("/").status_code, 302)

    def test_full_flow_pages_render(self):
        user = get_user_model().objects.create_user("p", password="pw-12345678")
        self.client.force_login(user)
        self.assertContains(self.client.get("/"), 'id="play-now"')
        self.assertContains(self.client.get("/instructions/"), 'id="start-game"')
        r = self.client.get("/play/")
        self.assertContains(r, 'id="view"')
        self.assertContains(r, 'data-seconds="120"')
        self.assertContains(self.client.get("/play/?t=30"), 'data-seconds="30"')


class VariantTests(TestCase):
    def setUp(self):
        self.client.force_login(get_user_model().objects.create_user("v", password="pw-12345678"))

    def test_forced_variant_sticks(self):
        self.assertContains(self.client.get("/?v=b"), "FOUND FOOTAGE")
        self.assertContains(self.client.get("/"), "FOUND FOOTAGE")
        self.assertContains(self.client.get("/?v=a"), "Mono-yellow")
        self.assertContains(self.client.get("/"), "Mono-yellow")

    def test_every_variant_renders(self):
        for v in ("a", "b"):
            self.assertEqual(self.client.get(f"/?v={v}").status_code, 200)
            self.assertEqual(self.client.get(f"/instructions/?v={v}").status_code, 200)
        self.client.logout()
        self.assertContains(self.client.get("/accounts/login/?v=a"), "ENTER LEVEL 0")
        self.assertContains(self.client.get("/accounts/login/?v=b"), "IDENTIFY YOURSELF")

    def test_healthz(self):
        r = self.client.get("/healthz")
        self.assertEqual(r.content, b"ok")
        self.assertEqual(r["X-App-Env"], "local")

    def test_healthz_reports_database_failure(self):
        with mock.patch("game.views.connection.cursor", side_effect=Exception("db down")):
            with self.assertLogs("game.views", level="ERROR"):
                r = self.client.get("/healthz")
        self.assertEqual(r.status_code, 503)

    @override_settings(APP_ENV="staging")
    def test_staging_badge_shown(self):
        self.assertContains(self.client.get("/"), "env-badge")

    @override_settings(APP_ENV="production")
    def test_no_badge_on_production(self):
        self.assertNotContains(self.client.get("/"), "env-badge")


class RunTests(TestCase):
    RUN = {"seconds": 5, "distance": 7.25, "attacks": 3, "hits": 1, "touched": 2, "banished": True}

    def setUp(self):
        User = get_user_model()
        self.alice = User.objects.create_user("alice", password="pw-12345678")
        self.bob = User.objects.create_user("bob", password="pw-12345678")
        self.client.force_login(self.alice)

    def post(self, data, client=None):
        import json

        return (client or self.client).post("/runs/", json.dumps(data), content_type="application/json")

    def test_saves_run_for_session_user(self):
        r = self.post({**self.RUN, "user": self.bob.pk})  # a smuggled user id is ignored
        self.assertEqual(r.status_code, 201)
        self.assertTrue(r.json()["first_run"])
        from .models import Run

        run = Run.objects.get()
        self.assertEqual(run.user, self.alice)
        self.assertEqual((run.distance, run.attacks, run.hits, run.touched, run.banished), (7.25, 3, 1, 2, True))
        self.assertEqual(self.bob.runs.count(), 0)

    def test_login_required(self):
        self.client.logout()
        self.assertIn(self.post(self.RUN).status_code, (401, 403))
        from .models import Run

        self.assertFalse(Run.objects.exists())

    def test_get_not_allowed(self):
        self.assertEqual(self.client.get("/runs/").status_code, 405)

    def test_rejects_bad_input(self):
        for bad in ({**self.RUN, "distance": -1}, {**self.RUN, "hits": 9}, {**self.RUN, "seconds": 99999}, {"distance": "far"}):
            self.assertEqual(self.post(bad).status_code, 400, bad)
        self.assertEqual(self.client.post("/runs/", "not json", content_type="application/json").status_code, 400)
        self.assertEqual(self.post([1, 2]).status_code, 400)

    def test_csrf_enforced(self):
        from django.test import Client

        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.alice)
        self.assertEqual(self.post(self.RUN, client=strict).status_code, 403)

    def test_personal_best_flag(self):
        self.post({**self.RUN, "banished": False, "distance": 3})
        self.assertFalse(self.post({**self.RUN, "banished": False, "distance": 1}).json()["personal_best"])
        self.assertTrue(self.post({**self.RUN, "banished": False, "distance": 9}).json()["personal_best"])
        # banishing the entity beats any distance without banishing
        self.assertTrue(self.post({**self.RUN, "banished": True, "distance": 0.5}).json()["personal_best"])

    def test_play_now_shows_last_five_and_best(self):
        for d in range(1, 8):
            self.post({**self.RUN, "banished": False, "distance": d})
        r = self.client.get("/?v=a")
        self.assertEqual(len(r.context["recent_runs"]), 5)
        self.assertEqual(r.context["best_run"].distance, 7)
        self.assertContains(r, 'id="best-run"')
        self.assertNotContains(r, 'id="no-runs"')
        # another player's page shows none of alice's runs
        self.client.force_login(self.bob)
        r = self.client.get("/?v=b")
        self.assertContains(r, 'id="no-runs"')
        self.assertIsNone(r.context["best_run"])

    def test_fastest_escape_leaderboard(self):
        from .models import Run

        # Alice escapes twice. Only her faster run should count.
        Run.objects.create(user=self.alice, outcome=Run.ESCAPED, seconds=20, distance=1)
        Run.objects.create(user=self.alice, outcome=Run.ESCAPED, seconds=8, distance=1)

        # A failed run must not appear, even if it has a lower time.
        Run.objects.create(user=self.alice, outcome=Run.CAUGHT, seconds=1, distance=1)

        # Bob has the fastest successful escape.
        Run.objects.create(user=self.bob, outcome=Run.ESCAPED, seconds=6, distance=1)

        # Add ten more players to test the Top 10 limit.
        User = get_user_model()
        for i in range(10):
            player = User.objects.create_user(f"runner{i}", password="pw-12345678")
            Run.objects.create(
                user=player, outcome=Run.ESCAPED,
                seconds=10 + i, distance=1,
            )

        expected = ["bob", "alice"] + [f"runner{i}" for i in range(8)]

        # Both homepage designs must display the same leaderboard.
        for variant in ("a", "b"):
            with self.subTest(variant=variant):
                response = self.client.get(f"/?v={variant}")
                leaderboard = list(response.context["leaderboard"])

                self.assertEqual(len(leaderboard), 10)
                self.assertEqual(
                    [run.user.username for run in leaderboard], expected
                )
                self.assertEqual(
                    [run.seconds for run in leaderboard[:2]], [6, 8]
                )
                self.assertContains(response, 'id="leaderboard"')


    def test_play_page_has_save_hook(self):
        self.assertContains(self.client.get("/play/"), 'data-save-url="/runs/"')


class PlayNowExperimentTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.player = User.objects.create_user("p1", password="pw-12345678")
        self.client.force_login(self.player)

    def start(self):
        return self.client.post("/runs/started/", "{}", content_type="application/json")

    def test_one_view_per_session_in_first_variant(self):
        from .models import PlayNowView

        self.client.get("/?v=b")
        self.client.get("/")
        self.client.get("/?v=a")  # switching designs later does not add a second view
        view = PlayNowView.objects.get()
        self.assertEqual(view.variant, "b")
        self.assertEqual(view.user, self.player)

    def test_start_counts_once_per_session(self):
        from .models import PlayNowStart

        self.client.get("/?v=a")
        self.assertTrue(self.start().json()["counted"])
        self.assertFalse(self.start().json()["counted"])
        self.assertEqual(PlayNowStart.objects.count(), 1)

    def test_start_without_play_now_view_counts_nothing(self):
        from .models import PlayNowStart

        self.assertFalse(self.start().json()["counted"])
        self.assertFalse(PlayNowStart.objects.exists())

    def test_results_page_is_staff_only_and_correct(self):
        from django.test import Client

        self.client.get("/?v=a")
        self.start()
        other = Client()
        other.force_login(get_user_model().objects.create_user("p2", password="pw-12345678"))
        other.get("/?v=a")
        third = Client()
        third.force_login(get_user_model().objects.create_user("p3", password="pw-12345678"))
        third.get("/?v=b")

        self.assertEqual(self.client.get("/experiment/").status_code, 302)  # players are sent to admin login
        staff = get_user_model().objects.create_user("boss", password="pw-12345678", is_staff=True)
        self.client.force_login(staff)
        r = self.client.get("/experiment/")
        self.assertEqual(r.status_code, 200)
        rows = {row["variant"]: row for row in r.context["rows"]}
        self.assertEqual((rows["a"]["views"], rows["a"]["starts"], rows["a"]["rate"]), (2, 1, 0.5))
        self.assertEqual((rows["b"]["views"], rows["b"]["starts"]), (1, 0))
        self.assertContains(r, "50%")

    def test_play_page_has_start_hook(self):
        self.assertContains(self.client.get("/play/"), 'data-started-url="/runs/started/"')


class LevelGenerationTests(TestCase):
    """#7: a new Level 0 layout every run, generated from a seed."""

    SEEDS = range(1, 301)

    def test_every_open_tile_is_reachable(self):
        from .levelgen import distances, generate

        for seed in self.SEEDS:
            level = generate(seed)
            walls = [[c != "." for c in row] for row in level.rows]
            reached = distances(walls, level.start)
            open_tiles = {(x, y) for y, row in enumerate(level.rows) for x, c in enumerate(row) if c == "."}
            self.assertEqual(open_tiles, set(reached), f"seed {seed} has unreachable tiles")

    def test_layout_shape_and_spawn_points(self):
        from .levelgen import HEIGHT, WIDTH, generate

        for seed in self.SEEDS:
            level = generate(seed)
            self.assertEqual((level.width, level.height), (WIDTH, HEIGHT))
            self.assertEqual(level.rows[0].replace("E", "#"), "#" * WIDTH)  # sealed outer wall (the exit may sit in it)
            self.assertEqual(level.rows[-1].replace("E", "#"), "#" * WIDTH)
            self.assertTrue(all(row[0] in "#E" and row[-1] in "#E" for row in level.rows))
            self.assertTrue(level.is_open(*level.start), seed)
            self.assertTrue(level.is_open(*level.entity), seed)
            self.assertNotEqual(level.start, level.entity)
            open_share = sum(row.count(".") for row in level.rows) / ((WIDTH - 2) * (HEIGHT - 2))
            self.assertGreater(open_share, 0.5, f"seed {seed} is mostly wall")

    def test_same_seed_same_layout_different_seeds_differ(self):
        from .levelgen import generate

        self.assertEqual(generate(1234).as_dict(), generate(1234).as_dict())
        self.assertGreater(len({tuple(generate(s).rows) for s in range(1, 21)}), 15)

    def test_play_page_serves_a_layout_and_replays_a_seed(self):
        import json

        from .levelgen import generate

        user = get_user_model().objects.create_user("p", password="pw-12345678")
        self.client.force_login(user)
        r = self.client.get("/play/?seed=4242")
        self.assertEqual(r.context["level"], generate(4242).as_dict())
        self.assertContains(r, 'id="level-data"')
        self.assertContains(r, "Layout <b>#4242</b>")
        embedded = json.loads(r.content.decode().split('id="level-data" type="application/json">')[1].split("</script>")[0])
        self.assertEqual(embedded["seed"], 4242)
        # no seed, or a junk one: a fresh random layout
        for url in ("/play/", "/play/?seed=abc", "/play/?seed=-5", "/play/?seed=99999999999"):
            seed = self.client.get(url).context["seed"]
            self.assertTrue(0 < seed < 2**31, url)

    def test_seed_is_saved_with_the_run_and_linked_from_history(self):
        import json

        from .models import Run

        user = get_user_model().objects.create_user("p", password="pw-12345678")
        self.client.force_login(user)
        run = {"seconds": 5, "distance": 3, "attacks": 0, "hits": 0, "touched": 0, "banished": False}
        post = lambda data: self.client.post("/runs/", json.dumps(data), content_type="application/json")  # noqa: E731
        self.assertEqual(post({**run, "seed": 777}).status_code, 201)
        self.assertEqual(Run.objects.get().seed, 777)
        self.assertContains(self.client.get("/?v=a"), 'href="/play/?seed=777"')
        self.assertEqual(post(run).status_code, 201)  # older clients without a seed still save
        self.assertEqual(post({**run, "seed": -1}).status_code, 400)
        self.assertEqual(post({**run, "seed": 2**31}).status_code, 400)


class ExitDoorTests(TestCase):
    """#5: one exit door per map; reaching it ends the run as ESCAPED; runs last up to 120 s."""

    def test_one_exit_per_map_on_a_wall_far_from_the_start(self):
        from .levelgen import DIRS, distances, generate

        for seed in range(1, 301):
            level = generate(seed)
            doors = [(x, y) for y, row in enumerate(level.rows) for x, c in enumerate(row) if c == "E"]
            self.assertEqual(doors, [level.exit], seed)
            ex, ey = level.exit
            beside = [(ex + dx, ey + dy) for dx, dy in DIRS if level.is_open(ex + dx, ey + dy)]
            self.assertTrue(beside, f"seed {seed}: exit is not reachable from any open tile")
            dist = distances([[c != "." for c in row] for row in level.rows], level.start)
            self.assertGreaterEqual(max(dist[t] for t in beside), 0.8 * max(dist.values()), seed)
            self.assertEqual(level.as_dict()["exit"], {"x": ex + 0.5, "y": ey + 0.5})

    def test_exit_does_not_change_the_layout_of_a_seed(self):
        # Seeds saved before the exit existed still replay the same walls.
        from .levelgen import generate

        level = generate(97)
        self.assertEqual(sum(row.count("E") for row in level.rows), 1)
        self.assertEqual(level.start, generate(97).start)

    def test_runs_now_last_120_seconds(self):
        from django.conf import settings

        self.assertEqual(settings.DEMO_SECONDS, 120)
        user = get_user_model().objects.create_user("p", password="pw-12345678")
        self.client.force_login(user)
        r = self.client.get("/play/")
        self.assertContains(r, 'data-seconds="120"')
        self.assertContains(r, "EXIT")

    def test_outcome_is_saved_and_escapes_rank_best(self):
        import json

        from .models import Run

        user = get_user_model().objects.create_user("p", password="pw-12345678")
        self.client.force_login(user)
        base = {"seconds": 40, "distance": 30, "attacks": 1, "hits": 1, "touched": 0, "banished": True}
        post = lambda data: self.client.post("/runs/", json.dumps(data), content_type="application/json")  # noqa: E731

        self.assertEqual(post(base).status_code, 201)  # no outcome sent: counts as time ran out
        self.assertEqual(Run.objects.get().outcome, Run.TIMEOUT)
        # an escape beats a banishing run, even with less distance
        r = post({**base, "outcome": "escaped", "seconds": 80, "distance": 5, "banished": False, "hits": 0})
        self.assertTrue(r.json()["personal_best"])
        # a faster escape beats a slower one; a slower one does not
        self.assertTrue(post({**base, "outcome": "escaped", "seconds": 50}).json()["personal_best"])
        self.assertFalse(post({**base, "outcome": "escaped", "seconds": 70}).json()["personal_best"])
        self.assertEqual(Run.best_for(user).seconds, 50)
        self.assertEqual(post({**base, "outcome": "won"}).status_code, 400)

        page = self.client.get("/?v=a")
        self.assertContains(page, "escaped in 50.0s")
        self.assertContains(page, "time ran out")


class EntityChaseTests(TestCase):
    """#6: the entity hunts the player; being caught ends the run. (The chase itself runs in
    the browser and is checked there; these cover what the server sees.)"""

    def test_caught_runs_are_saved_and_shown(self):
        import json

        from .models import Run

        user = get_user_model().objects.create_user("p", password="pw-12345678")
        self.client.force_login(user)
        run = {"seconds": 12.5, "distance": 9, "attacks": 3, "hits": 2, "touched": 1, "banished": False, "outcome": "caught"}
        self.assertEqual(self.client.post("/runs/", json.dumps(run), content_type="application/json").status_code, 201)
        self.assertEqual(Run.objects.get().outcome, Run.CAUGHT)
        self.assertContains(self.client.get("/?v=b"), "caught")

    def test_the_entity_can_always_reach_the_player(self):
        from .levelgen import distances, generate

        for seed in range(1, 301):
            level = generate(seed)
            walls = [[c != "." for c in row] for row in level.rows]
            self.assertIn(level.entity, distances(walls, level.start), seed)


class PublicLeaderboardTests(TestCase):
    """#10: a public page with the top 10 escapes (name, time, date); never an email address."""

    def setUp(self):
        from .models import Run

        User = get_user_model()
        self.fast = User.objects.create_user("speedy@example.com", password="pw-12345678")
        slow = User.objects.create_user("slowpoke", password="pw-12345678")
        Run.objects.create(user=self.fast, outcome=Run.ESCAPED, seconds=7.25, distance=1)
        Run.objects.create(user=slow, outcome=Run.ESCAPED, seconds=30, distance=1)
        Run.objects.create(user=slow, outcome=Run.TIMEOUT, seconds=1, distance=1)

    def test_public_without_login_with_dates_and_no_emails(self):
        r = self.client.get("/leaderboard/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual([run.user.username for run in r.context["leaderboard"]], ["speedy@example.com", "slowpoke"])
        self.assertContains(r, "<th>Date</th>", html=False)
        self.assertContains(r, "7.25s")
        self.assertContains(r, "<td>speedy</td>", html=False)
        self.assertNotContains(r, "@example.com")

    def test_home_page_links_to_it_and_hides_emails(self):
        self.client.force_login(self.fast)
        r = self.client.get("/?v=a")
        self.assertContains(r, 'href="/leaderboard/"')
        self.assertContains(r, "<td>speedy</td>", html=False)

    def test_player_name_filter(self):
        from .templatetags.game_extras import player_name

        self.assertEqual(player_name("player1@example.com"), "player1")
        self.assertEqual(player_name("wanderer"), "wanderer")
        self.assertEqual(player_name("@weird"), "wanderer")


class PlayerSettingsTests(TestCase):
    """#9: accessibility settings are saved per account and rendered into the game page."""

    def setUp(self):
        User = get_user_model()
        self.alice = User.objects.create_user("alice-s", password="pw-12345678")
        self.bob = User.objects.create_user("bob-s", password="pw-12345678")
        self.client.force_login(self.alice)

    def post(self, data, client=None):
        import json

        return (client or self.client).post("/settings/", json.dumps(data), content_type="application/json")

    def test_saves_for_the_session_user_and_renders_on_the_play_page(self):
        from .models import PlayerSettings

        page = self.client.get("/play/")
        self.assertContains(page, 'data-saved="false"')
        self.assertNotContains(page, 'id="reduce-flicker" checked')

        r = self.post({"reduce_flicker": True, "muted": True, "user": self.bob.pk})  # a smuggled user is ignored
        self.assertEqual(r.json(), {"reduce_flicker": True, "muted": True})
        self.assertEqual(PlayerSettings.objects.get().user, self.alice)

        page = self.client.get("/play/")
        self.assertContains(page, 'data-saved="true"')
        self.assertContains(page, 'id="reduce-flicker" checked')
        self.assertContains(page, 'id="mute-sound" checked')

        # Another account keeps its own (default) settings.
        self.client.force_login(self.bob)
        self.assertNotContains(self.client.get("/play/"), 'id="mute-sound" checked')

    def test_partial_update_keeps_the_other_setting(self):
        self.post({"reduce_flicker": True, "muted": True})
        self.assertEqual(self.post({"muted": False}).json(), {"reduce_flicker": True, "muted": False})

    def test_rejects_bad_input(self):
        for bad in ({}, {"other": True}, {"muted": "yes"}, {"reduce_flicker": 1}, [True]):
            self.assertEqual(self.post(bad).status_code, 400, bad)
        self.assertEqual(self.client.post("/settings/", "nope", content_type="application/json").status_code, 400)

    def test_login_post_and_csrf_required(self):
        from django.test import Client

        self.assertEqual(self.client.get("/settings/").status_code, 405)
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.alice)
        self.assertEqual(self.post({"muted": True}, client=strict).status_code, 403)
        self.client.logout()
        self.assertIn(self.post({"muted": True}).status_code, (401, 403))
