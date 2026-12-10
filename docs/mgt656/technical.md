# Technical challenge and testing strategy

Sprint 4 closeout: implementation and testing strategy. Deployment and live-model verification are tracked explicitly below.

## Technical-challenge items

### 1. Delivery: CI with end-to-end browser tests, CD to staging, deliberate promotion to production, health checks
- **What:** every pull request runs the migrations check, Django system checks and the full test suite on a real Postgres service. Merging to `main` deploys staging. Production deploys only from the `production` branch, which moves only when someone runs the **Promote to production** action (a fast-forward, which refuses to overwrite production with unrelated history). `/healthz` returns 200 only if the database answers, and Render uses it as the health check.
- **Files:** `.github/workflows/ci.yml`, `.github/workflows/promote.yml`, `render.yaml`, `game/views.py` (`healthz`), `config/settings.py` (`APP_ENV`; deployed environments refuse to start without `DATABASE_URL`)
- **See it:** the Actions tab on any pull request; `/healthz` on staging and production; the red STAGING badge in the nav on staging only.

### 2. AI: structured LLM output that drives the game, per-user usage limits, and an evaluation set
- **What:** "the radio". The game sends the current situation (numbers, flags and fixed choices only, validated by `SituationForm`), including which way the route to the exit heads (`exit_way`: ahead, left, right or behind), how far it is, whether the door is in sight, and how the run ended. The server asks the model for JSON `{"hint", "journal"}`, parses and clips it, and shows it in the game. If there is no key, the call times out or returns an HTTP error, or the JSON is unusable, built-in rules answer instead. Each reply is stored with its source, model, latency and fallback reason. Each player gets 40 replies per 24 hours (HTTP 429 after that, without calling the LLM).
- **Evaluation set (Sprint 3):** `assistant/evals.py` has 12 situations (the exit in each direction, the door in sight, the entity close, faced or stunned, and each way a run ends). Each has mechanical checks: the right direction word and not the opposite, no numbers, no leaked field names, length limits, and a journal that matches the outcome. The test suite runs every case on the fallback rules. `python manage.py radio_eval` runs them on the real model through OpenRouter, prints a scorecard, and exits non-zero below `--min-pass` (default 80%), so it can gate a prompt change.
- **Files:** `assistant/llm.py`, `assistant/forms.py`, `assistant/views.py`, `assistant/models.py`, `assistant/evals.py`, `assistant/management/commands/radio_eval.py`, `game/static/game/backrooms.js` (`askRadio`, `exitClues`). PRs [#16](https://github.com/pdchhaparwal/backrooms/pull/16), [#21](https://github.com/pdchhaparwal/backrooms/pull/21)
- **See it:** play, press `H` (turn around and press it again: the clue follows); finish a run and read the journal on the end screen; admin → *Radio messages*; `python manage.py radio_eval --rules`.

### 3. Seeded procedural levels with guarantees
- **What:** every run is a new 32×32 maze, generated on the server from a seed: partition walls with doorways, then pillars. Doorways are punched until the start reaches every room. One exit is placed next to the tiles furthest from the start, and the entity starts a fair walk away. The same seed always gives the same maze, so any saved run can be replayed. In the browser, the entity hunts the player with a breadth-first search over the same grid, and the radio's exit clues follow the route along the hallways, not a straight line through walls.
- **Files:** `game/levelgen.py`, `game/views.py` (`play`), `game/models.py` (`Run.seed`, `Run.outcome`), `game/static/game/backrooms.js` (`chaseTarget`, `exitClues`). PRs [#18](https://github.com/pdchhaparwal/backrooms/pull/18), [#19](https://github.com/pdchhaparwal/backrooms/pull/19), [#20](https://github.com/pdchhaparwal/backrooms/pull/20)
- **See it:** play twice (two different mazes); on the end screen, "replay this layout" (`/play/?seed=N`); Play Now → *Your runs* links each run's layout.
- **Failure handling:** a missing, junk or out-of-range `?seed=` gets a fresh random maze; runs from before seeds existed show "—"; a client that sends no seed or outcome still saves (as a timeout).

### Additional implemented feature: measured experiment on the Play Now page
- **What:** each session's first Play Now design is recorded once, and its first run started counts as a conversion. Staff see the conversion rate per design at `/experiment/`.
- **Files:** `game/experiment.py`, `game/models.py` (`PlayNowView`, `PlayNowStart`)

## Testing strategy
- **Unit and integration tests (Django `TestCase`, run on Postgres in CI):** A/B counting rules and stats; seed idempotency; auth and page variants; saving runs (validation, CSRF, a run can't be saved for another user, best-run ordering); the Play Now experiment (one view per session, one conversion); the radio endpoint (login, CSRF, validation, daily limit, linking only your own run) and every LLM failure path.
- **Property tests over many seeds:** the level generator is tested on 300 seeds at a time: every open tile is reachable, the outer wall is sealed, there is exactly one exit, next to an open tile and at least 80% of the longest walk from the start, the entity can reach the player, and at least half the map is open. The same seed gives the same maze.
- **Evaluation set for the AI feature:** see item 2. It runs in the suite on the fallback rules (every case must pass), and on demand against the real model (`radio_eval`), where wording varies, so we gate on a pass rate rather than every case.
- **What we mock:** the OpenRouter HTTP call (`assistant.llm.requests.post`). The radio tests also patch `requests.Session.request` to raise, so any accidental real network call fails the test. CI has no API key.
- **End-to-end tests in a real browser** (`game/tests_e2e.py`, Playwright + headless Chromium, run in CI): Django's live server serves the app, the test logs in with a real session, and drives the game through its test hook (`window.__backrooms`) on fixed seeds. It places the player or the entity, holds keys, samples positions and asserts on the result:
  - a new layout on R, and the same layout on a replay link
  - walking into the door ends the run ESCAPED from two sides and saves it with its seed
  - the entity goes around a wall, is never inside one, and catches the player
  - a hit stuns it for 2 s, and a second swing doesn't extend the stun
  - the radio's exit clue follows the route, and the stored situation says so

  One test uses Playwright's **fake clock** to feed the game its slowest allowed frames (50 ms each). That is the case where a wall stops the player furthest from the door, and it fails on our first escape check (checked by putting the old code back). Any JavaScript error on the page fails the test. Without Playwright installed the tests skip locally; CI sets `E2E_REQUIRED=1`, so a missing browser is a failure there, not a silent skip. These scenarios started as manual browser checks, which found two bugs the unit tests couldn't see: the mirrored "TIXE" sign and the frame-rate-dependent escape check.
- **Not tested automatically:** how the canvas looks. The end-to-end tests check game state, not pixels, so a texture like the EXIT sign is still checked by eye. The real model's wording isn't tested in CI either (CI has no key, on purpose); `radio_eval` measures it on demand.

## Sprint 4 testing additions

Sprint 4 added three gameplay improvements and an A/B test fix. Each change was developed on its own branch, tested locally, and submitted through a pull request.

- **A/B test fix (#26, PR #27):** Fixed a comparison that could produce the wrong winner when conversion rates rounded to the same displayed value. Added a regression test using rates that round similarly but differ before rounding. Merged into `main`.
- **Mobile controls (#8, PR #28):** Added directional and attack buttons for smaller screens. Manually tested movement and attacks in Chrome's 390×844 mobile viewport. Added a Playwright browser test that checks movement, stopping, and attacking. This tests a mobile-sized layout with simulated pointer input, not a physical touchscreen.
- **Accessibility (#9, PR #29):** Added persistent reduced-flicker and mute settings. Manually checked the lighting and audio behavior, preference persistence after refreshing, and the M keyboard shortcut. Added a Playwright test for saved preferences and keyboard interaction.
- **Leaderboard (#10, PR #30):** Added the ten fastest successful escapes, limited to one entry per player. Added a Django test checking ranking order, duplicate players, failed runs, the Top 10 limit, and both homepage designs.

After review fixes (the keyboard-focus regression, per-account settings via `POST /settings/`, the OS reduced-motion default, the public `/leaderboard/` page with dates and no email addresses), the combined build on `main` passes 94 tests in CI, 11 of them Playwright end-to-end tests. All three features were checked by hand on staging.

The Sprint 4 work reinforced why we test in a real browser. Syntax checks and Django tests alone did not tell us whether mobile controls worked or whether browser preferences persisted. We also encountered an outdated JavaScript file being served locally, which required checking the actual browser response rather than changing otherwise correct application code.

## Final release evidence and outstanding verification

- At baseline commit `f06df4a`, the [CI workflow](https://github.com/pdchhaparwal/backrooms/actions/runs/47572550358) and [production promotion workflow](https://github.com/pdchhaparwal/backrooms/actions/runs/47572839619) succeeded; `main` and `production` were identical when checked on December 10. This does not prove the Render deployment is healthy.
- The recorded fallback evaluation is 12/12. The real-model score has not been verified; run `python manage.py radio_eval` with the authorised key and record the model, score, date and failures. Do not include credentials.
- Closeout hardening: aggregate A/B impressions and clicks in a single database query so the stats response uses one consistent snapshot during concurrent traffic. Regression test checks counts and query count. [PR #34](https://github.com/pdchhaparwal/backrooms/pull/34) was merged; [post-merge CI](https://github.com/pdchhaparwal/backrooms/actions/runs/48633265323) ran all 95 tests successfully, including the new regression test. The latest merge still needs staging verification and production promotion.
- Verify the live production application and grader accounts, and remove only known team-generated test experiment data before the announced official A/B window. Keep production unchanged during that window.

- Delivery closeout adds a focused Ruff lint check for syntax and undefined-name errors to the existing CI workflow. Branch protection must be confirmed by the repository owner; a passing workflow alone does not enforce merge protection.
