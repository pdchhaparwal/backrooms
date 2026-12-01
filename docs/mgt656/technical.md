# Technical challenge and testing strategy

Work in progress. Updated each sprint.

## Technical-challenge items

### 1. Delivery: CI, CD to staging, deliberate promotion to production, health checks
- **What:** every pull request runs the migrations check, Django system checks and the full test suite on a real Postgres service. Merging to `main` deploys staging. Production deploys only from the `production` branch, which moves only when someone runs the **Promote to production** action (a fast-forward, which refuses to overwrite production with unrelated history). `/healthz` returns 200 only if the database answers, and Render uses it as the health check.
- **Files:** `.github/workflows/ci.yml`, `.github/workflows/promote.yml`, `render.yaml`, `game/views.py` (`healthz`), `config/settings.py` (`APP_ENV`; deployed environments refuse to start without `DATABASE_URL`)
- **See it:** the Actions tab on any pull request; `/healthz` on staging and production; the red STAGING badge in the nav on staging only.

### 2. AI: structured LLM output that drives the game, per-user usage limits, and an evaluation set
- **What:** "the radio". The game sends the current situation (numbers, flags and fixed choices only, validated by `SituationForm`), including which way the route to the exit heads (`exit_way`: ahead, left, right or behind), how far it is, whether the door is in sight, and how the run ended. The server asks the model for JSON `{"hint", "journal"}`, parses and clips it, and shows it in the game. If there is no key, the call times out or returns an HTTP error, or the JSON is unusable, built-in rules answer instead. Each reply is stored with its source, model, latency and fallback reason. Each player gets 40 replies per 24 hours (HTTP 429 after that, without calling the LLM).
- **Evaluation set (Sprint 3):** `assistant/evals.py` has 12 situations (the exit in each direction, the door in sight, the entity close, faced or stunned, and each way a run ends). Each has mechanical checks: the right direction word and not the opposite, no numbers, no leaked field names, length limits, and a journal that matches the outcome. The test suite runs every case on the fallback rules. `python manage.py radio_eval` runs them on the real model through OpenRouter, prints a scorecard, and exits non-zero below `--min-pass` (default 80%), so it can gate a prompt change.
- **Files:** `assistant/llm.py`, `assistant/forms.py`, `assistant/views.py`, `assistant/models.py`, `assistant/evals.py`, `assistant/management/commands/radio_eval.py`, `game/static/game/backrooms.js` (`askRadio`, `exitClues`). PRs [#16](https://github.com/pdchhaparwal/backrooms/pull/16), [#21](https://github.com/pdchhaparwal/backrooms/pull/21)
- **See it:** play, press `H` (turn around and press it again: the clue follows); finish a run and read the journal on the end screen; admin → *Radio messages*; `python manage.py radio_eval --rules`.

### 3. Seeded procedural levels with guarantees (proposed item)
- **What:** every run is a new 32×32 maze, generated on the server from a seed: partition walls with doorways, then pillars. Doorways are punched until the start reaches every room. One exit is placed next to the tiles furthest from the start, and the entity starts a fair walk away. The same seed always gives the same maze, so any saved run can be replayed. In the browser, the entity hunts the player with a breadth-first search over the same grid, and the radio's exit clues follow the route along the hallways, not a straight line through walls.
- **Files:** `game/levelgen.py`, `game/views.py` (`play`), `game/models.py` (`Run.seed`, `Run.outcome`), `game/static/game/backrooms.js` (`chaseTarget`, `exitClues`). PRs [#18](https://github.com/pdchhaparwal/backrooms/pull/18), [#19](https://github.com/pdchhaparwal/backrooms/pull/19), [#20](https://github.com/pdchhaparwal/backrooms/pull/20)
- **See it:** play twice (two different mazes); on the end screen, "replay this layout" (`/play/?seed=N`); Play Now → *Your runs* links each run's layout.
- **Failure handling:** a missing, junk or out-of-range `?seed=` gets a fresh random maze; runs from before seeds existed show "—"; a client that sends no seed or outcome still saves (as a timeout).

### 4. (candidate) Measured experiment on the Play Now page
- **What:** each session's first Play Now design is recorded once, and its first run started counts as a conversion. Staff see the conversion rate per design at `/experiment/`.
- **Files:** `game/experiment.py`, `game/models.py` (`PlayNowView`, `PlayNowStart`)

## Testing strategy
- **Unit and integration tests (Django `TestCase`, run on Postgres in CI):** A/B counting rules and stats; seed idempotency; auth and page variants; saving runs (validation, CSRF, a run can't be saved for another user, best-run ordering); the Play Now experiment (one view per session, one conversion); the radio endpoint (login, CSRF, validation, daily limit, linking only your own run) and every LLM failure path.
- **Property tests over many seeds:** the level generator is tested on 300 seeds at a time: every open tile is reachable, the outer wall is sealed, there is exactly one exit, next to an open tile and at least 80% of the longest walk from the start, the entity can reach the player, and at least half the map is open. The same seed gives the same maze.
- **Evaluation set for the AI feature:** see item 2. It runs in the suite on the fallback rules (every case must pass), and on demand against the real model (`radio_eval`), where wording varies, so we gate on a pass rate rather than every case.
- **What we mock:** the OpenRouter HTTP call (`assistant.llm.requests.post`). The radio tests also patch `requests.Session.request` to raise, so any accidental real network call fails the test. CI has no API key.
- **Scripted browser checks (manual, before each PR):** the agent drives the real game through the page's test hook (`window.__backrooms`): place the player or the entity, hold keys, sample positions every 100 ms, and assert on the result. In Sprint 3: the entity path never enters a wall tile, a catch ends the run CAUGHT, the stun freezes it for 2 s and a second swing doesn't extend the stun, walking into the door ends the run ESCAPED from each side, and the radio's clue matches the map from each facing. These checks found two bugs the unit tests could not see: the mirrored "TIXE" sign, and a frame-rate-dependent escape check.
- **Not tested automatically (yet):** the canvas rendering, chase and physics in `backrooms.js` run only in the browser. They are covered by the scripted checks above, and turning those into Playwright tests in CI is on the Sprint 4 backlog. The real model's wording isn't tested in CI (CI has no key, on purpose); `radio_eval` measures it on demand.
