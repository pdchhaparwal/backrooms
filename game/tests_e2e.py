"""End-to-end tests: the real game in a real browser (headless Chromium, via Playwright).

These cover what the Django tests can't: the raycaster, the chase, the exit and the radio
running in the browser against a live server. They drive the game through its test hook
(`window.__backrooms`) on fixed seeds, so every run sees the same maze.

    pip install -r requirements-dev.txt && python -m playwright install chromium
    python manage.py test game.tests_e2e

Without Playwright installed they are skipped, unless E2E_REQUIRED=1 (set in CI), which
turns a missing browser into a failure instead of a silent skip.
"""

import math
import os
import unittest

from django.contrib.auth import get_user_model
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.test import override_settings

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover - depends on the environment
    sync_playwright = None

REQUIRED = os.environ.get("E2E_REQUIRED") == "1"

# Seed 417447781: start (28.5, 19.5); entity (28.5, 14.5) behind a wall, so it must go
# around; exit door at (1, 27) with open tiles above and below it.
SEED = 417447781
# Seed 7: exit door at (5, 27) with open tiles east and west of it.
SEED_SIDE_DOOR = 7


@unittest.skipUnless(sync_playwright or REQUIRED, "Playwright is not installed (pip install -r requirements-dev.txt)")
@override_settings(OPENROUTER_API_KEY="")  # the radio answers from its rules: no network
class GameInBrowserTests(StaticLiveServerTestCase):
    @classmethod
    def setUpClass(cls):
        # Playwright's sync API runs an event loop; Django's ORM refuses to run inside one
        # unless told it is safe (it is: the test thread is the only one touching it).
        os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
        super().setUpClass()
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        super().tearDownClass()

    def setUp(self):
        self.user = get_user_model().objects.create_user("wanderer", password="pw-12345678")
        self.client.force_login(self.user)
        self.context = self.browser.new_context()
        self.context.add_cookies(
            [{"name": "sessionid", "value": self.client.cookies["sessionid"].value, "url": self.live_server_url}]
        )
        self.page = self.context.new_page()
        self.errors = []
        self.page.on("pageerror", lambda exc: self.errors.append(str(exc)))
        self.addCleanup(self.context.close)

    def tearDown(self):
        self.assertEqual(self.errors, [], "JavaScript errors on the page")

    # ---- helpers ----
    def play(self, seed=None):
        self.page.goto(f"{self.live_server_url}/play/" + (f"?seed={seed}" if seed is not None else ""))
        self.page.wait_for_function("window.__backrooms && window.__backrooms.state === 'ready'")

    def game(self, expression):
        return self.page.evaluate(f"(() => {{ const B = window.__backrooms; return {expression}; }})()")

    def place(self, player=None, entity=None):
        if player:
            self.game(f"Object.assign(B.player, {{x: {player[0]}, y: {player[1]}, a: {player[2]}}})")
        if entity:
            self.game(f"Object.assign(B.ent, {{x: {entity[0]}, y: {entity[1]}}})")

    def wait_for_end(self, timeout=20000):
        self.page.wait_for_function("window.__backrooms.state === 'over'", timeout=timeout)
        return self.game("B.outcome")

    def saved_run(self):
        from .models import Run

        self.page.wait_for_function("document.getElementById('saved').textContent.startsWith('Run saved')")
        return Run.objects.get(user=self.user)

    # ---- tests ----
    def test_every_run_gets_a_new_layout_and_a_seed_replays_it(self):
        self.play()
        first = self.game("B.level.seed")
        with self.page.expect_navigation():
            self.page.keyboard.press("KeyR")  # R loads a new layout
        self.page.wait_for_function("window.__backrooms && window.__backrooms.state === 'ready'")
        self.assertNotEqual(self.game("B.level.seed"), first)
        self.play(SEED)
        rows = self.game("B.level.rows")
        self.assertEqual(self.game("B.level.seed"), SEED)
        self.page.keyboard.press("KeyR")  # on a replay link, R replays the same layout
        self.page.wait_for_function("window.__backrooms.state === 'ready'")
        self.assertEqual(self.game("B.level.rows"), rows)

    def test_walking_into_the_exit_escapes_and_saves_the_run(self):
        for seed, player in ((SEED, (1.5, 25.4, math.pi / 2)), (SEED_SIDE_DOOR, (7.4, 27.5, math.pi))):
            with self.subTest(seed=seed):
                from .models import Run

                Run.objects.all().delete()
                self.play(seed)
                self.place(player=player)
                self.game("Object.assign(B.ent, {x: B.level.start.x, y: B.level.start.y})")  # far from the door
                self.page.keyboard.down("KeyW")
                self.assertEqual(self.wait_for_end(), "escaped")
                self.page.keyboard.up("KeyW")
                self.assertEqual(self.page.inner_text("#outcome"), "ESCAPED")
                self.assertIn("Escaped in", self.page.inner_text("#summary"))
                run = self.saved_run()
                self.assertEqual((run.outcome, run.seed), (Run.ESCAPED, seed))

    def test_escape_counts_even_with_slow_frames(self):
        # The game caps a frame at 50 ms, the biggest step a player can take. With slow
        # frames, a wall stops you up to 0.13 tiles short of the door; that must still count.
        # Playwright's fake clock lets us hand the game exactly 50 ms per frame.
        self.page.clock.install(time=0)
        self.page.goto(f"{self.live_server_url}/play/?seed={SEED}")
        self.page.clock.pause_at(1000)
        self.place(player=(1.5, 25.4, math.pi / 2), entity=(28.5, 2.5))
        self.page.keyboard.down("KeyW")
        for _ in range(100):
            self.page.clock.fast_forward(50)  # jump 50 ms: the next frame sees dt = 50 ms
            if self.game("B.state") == "over":
                break
        self.page.keyboard.up("KeyW")
        self.assertEqual(self.game("B.outcome"), "escaped", self.game("B.player"))

    def test_entity_hunts_around_walls_and_catches_you(self):
        self.play(SEED)
        self.page.keyboard.press("KeyA")  # starts the run; then stand still
        inside_wall, samples = 0, 0
        while self.game("B.state") == "running" and samples < 300:
            x, y = self.game("[B.ent.x, B.ent.y]")
            rows = self.game("B.level.rows")
            inside_wall += rows[int(y)][int(x)] != "."
            samples += 1
            self.page.wait_for_timeout(50)
        self.assertEqual(self.wait_for_end(), "caught")
        self.assertEqual(inside_wall, 0, "the entity walked through a wall")
        self.assertGreater(samples, 20)  # it had to go around: not an instant catch
        self.assertEqual(self.page.inner_text("#outcome"), "CAUGHT")
        self.assertEqual(self.saved_run().outcome, "caught")

    def test_a_hit_stuns_the_entity_for_two_seconds(self):
        self.play(SEED)
        self.place(player=(22.5, 13.5, 0), entity=(23.9, 13.5))
        self.page.keyboard.press("Space")
        hits, stun, frozen_at = self.game("[B.stats.hits, B.ent.stunT, [B.ent.x, B.ent.y]]")
        self.assertEqual(hits, 1)
        self.assertTrue(1.7 < stun <= 2, stun)  # a 2 s stun, a frame or two already spent
        self.page.wait_for_timeout(600)
        self.page.keyboard.press("Space")  # swinging while it reels does not count
        self.assertEqual(self.game("B.stats.hits"), 1)
        self.assertEqual(self.page.inner_text("#msg"), "it is already reeling")
        self.page.wait_for_function("window.__backrooms.ent.stunT < 0.3")
        self.assertEqual(self.game("[B.ent.x, B.ent.y]"), frozen_at, "the entity moved while stunned")
        self.assertEqual(self.wait_for_end(), "caught")  # then it comes for you again

    def test_the_radio_points_toward_the_exit(self):
        from assistant.models import RadioMessage

        self.play(SEED)
        self.place(entity=(28.5, 2.5))  # out of the way
        # The route from the start heads west.
        expected = {0: "behind", math.pi: "ahead", math.pi / 2: "right", -math.pi / 2: "left"}
        for angle, way in expected.items():
            self.game(f"(B.player.a = {angle}, 0)")
            self.assertEqual(self.game("B.exitClues().exit_way"), way, angle)
        self.page.keyboard.press("KeyH")
        self.page.wait_for_function("document.getElementById('radio-text').textContent.includes('left')")
        message = RadioMessage.objects.get()
        self.assertEqual((message.situation["exit_way"], message.source), ("left", "fallback"))


    # ---- accessibility settings (#9) ----
    def settings_row(self):
        from .models import PlayerSettings

        return PlayerSettings.objects.filter(user=self.user).first()

    def toggle_and_wait_for_save(self, action):
        with self.page.expect_response(lambda r: "/settings/" in r.url and r.request.method == "POST") as saved:
            action()
        self.assertEqual(saved.value.status, 200)

    def test_accessibility_settings_are_saved_per_account(self):
        self.play(SEED)
        flicker = self.page.locator("#reduce-flicker")
        mute = self.page.locator("#mute-sound")

        # Off by default, nothing saved yet.
        self.assertFalse(flicker.is_checked())
        self.assertFalse(mute.is_checked())
        self.assertIsNone(self.settings_row())

        # Ticking a box saves it on the server for this account.
        self.toggle_and_wait_for_save(flicker.check)
        self.toggle_and_wait_for_save(mute.check)
        row = self.settings_row()
        self.assertEqual((row.reduce_flicker, row.muted), (True, True))

        # A different browser (a new context, same account) gets the same settings.
        other = self.browser.new_context()
        self.addCleanup(other.close)
        other.add_cookies([{"name": "sessionid", "value": self.client.cookies["sessionid"].value, "url": self.live_server_url}])
        page = other.new_page()
        page.goto(f"{self.live_server_url}/play/?seed={SEED}")
        page.wait_for_function("window.__backrooms && window.__backrooms.state === 'ready'")
        self.assertTrue(page.locator("#reduce-flicker").is_checked())
        self.assertTrue(page.locator("#mute-sound").is_checked())

        # Space toggles a focused checkbox and does not start the game.
        mute.focus()
        self.toggle_and_wait_for_save(lambda: self.page.keyboard.press("Space"))
        self.assertFalse(mute.is_checked())
        self.assertEqual(self.game("B.state"), "ready")

        # M still toggles mute (and saves it), even with the checkbox focused.
        self.toggle_and_wait_for_save(lambda: self.page.keyboard.press("KeyM"))
        self.assertTrue(mute.is_checked())
        self.assertTrue(self.settings_row().muted)

    def test_game_keys_still_work_after_ticking_a_setting(self):
        # Regression: a focused checkbox used to swallow every key, so W did nothing
        # until the player clicked somewhere else.
        self.play(SEED)
        self.place(player=(22.5, 13.5, 0), entity=(28.5, 2.5))
        self.toggle_and_wait_for_save(self.page.locator("#reduce-flicker").check)
        self.assertEqual(self.page.evaluate("document.activeElement.id"), "reduce-flicker")
        before = self.game("B.player.x")
        self.page.keyboard.down("KeyW")
        self.page.wait_for_timeout(300)
        self.page.keyboard.up("KeyW")
        self.assertEqual(self.game("B.state"), "running")
        self.assertGreater(self.game("B.player.x"), before + 0.05)

    def test_os_reduced_motion_turns_flicker_off_until_the_player_chooses(self):
        self.page.emulate_media(reduced_motion="reduce")
        self.play(SEED)
        self.assertTrue(self.page.locator("#reduce-flicker").is_checked())
        # Once the player has saved a choice, that choice wins over the OS setting.
        self.toggle_and_wait_for_save(self.page.locator("#reduce-flicker").uncheck)
        self.play(SEED)
        self.assertFalse(self.page.locator("#reduce-flicker").is_checked())

    def test_radio_touch_button_asks_for_a_hint(self):
        self.page.set_viewport_size({"width": 390, "height": 844})
        self.play(SEED)
        radio = self.page.locator(".touch-radio")
        self.assertTrue(radio.is_visible())
        with self.page.expect_response(lambda r: "/assistant/radio/" in r.url):
            radio.dispatch_event("pointerdown")
        self.page.wait_for_function("!document.getElementById('radio').classList.contains('waiting')")
        self.assertNotIn("Press H", self.page.inner_text("#radio-text"))

    def test_mobile_controls_move_stop_and_attack(self):
        self.page.set_viewport_size({"width": 390, "height": 844})
        self.play(SEED)
        self.place(player=(22.5, 13.5, 0), entity=(28.5, 2.5))

        forward = self.page.locator(".touch-up")
        self.assertTrue(forward.is_visible())
        self.assertTrue(self.page.locator(".touch-attack").is_visible())

        self.assertTrue(self.page.evaluate(
            "document.documentElement.scrollWidth <= window.innerWidth"
        ))

        box = forward.bounding_box()
        self.assertIsNotNone(box)
        self.page.mouse.move(
            box["x"] + box["width"] / 2,
            box["y"] + box["height"] / 2,
        )

        before = self.game("B.player.x")
        self.page.mouse.down()
        self.page.wait_for_timeout(300)
        after = self.game("B.player.x")
        self.assertGreater(after, before + 0.05)

        self.page.mouse.up()
        released_at = self.game("B.player.x")
        self.page.wait_for_timeout(150)
        self.assertAlmostEqual(
            self.game("B.player.x"), released_at, delta=0.03
        )

        self.page.locator(".touch-attack").click()
        self.assertEqual(self.game("B.stats.attacks"), 1)
