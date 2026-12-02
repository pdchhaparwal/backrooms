# Sprint 3 report: a real game — escape, chase, a new maze every run

## Sprint goal
Turn the 5-second demo into a game with a goal and a threat: a new Level 0 maze every run, an exit door to find, an entity that hunts you around walls, and a radio that hints at where the exit is. Give the AI feature an evaluation set run like tests.

## What shipped
Each story went on its own branch, with a pull request that says `Closes #N`, CI on Postgres, and teammate review. The game stories all change the same file (`backrooms.js`), so the PRs are stacked and merge in order: #18 → #19 → #20 → #21.

- **New layout every run** ([#7](https://github.com/pdchhaparwal/backrooms/issues/7), PR [#18](https://github.com/pdchhaparwal/backrooms/pull/18))
  - The server generates each 32×32 maze from a seed (`game/levelgen.py`), punching doorways until every room connects.
  - The seed is shown on the end screen, saved with the run, and replayable at `/play/?seed=N`.
- **Exit door** ([#5](https://github.com/pdchhaparwal/backrooms/issues/5), PR [#19](https://github.com/pdchhaparwal/backrooms/pull/19))
  - One door per maze with a glowing EXIT sign, set next to the tiles furthest from the start.
  - Reaching it ends the run as **ESCAPED** with the time taken. Runs last up to 120 s, not 5.
  - Runs record their outcome, and the personal best is now the fastest escape.
- **Entity chases you** ([#6](https://github.com/pdchhaparwal/backrooms/issues/6), PR [#20](https://github.com/pdchhaparwal/backrooms/pull/20))
  - The entity takes the shortest path around walls (a breadth-first search) and walks straight at you when nothing is in the way.
  - Being caught ends the run as **CAUGHT**. A pipe hit stuns it for 2 s instead of removing it.
- **The radio: exit clues and an evaluation set** ([#11](https://github.com/pdchhaparwal/backrooms/issues/11), PR [#21](https://github.com/pdchhaparwal/backrooms/pull/21))
  - The game tells the server which way the *route* to the exit heads (ahead, left, right or behind), and the radio turns that into veiled clues with no numbers.
  - 12 situations with mechanical checks run in the test suite on the fallback rules. `manage.py radio_eval` scores the real model on the same 12 situations.
- **End-to-end browser tests** (PR [#23](https://github.com/pdchhaparwal/backrooms/pull/23)): Playwright drives the real game in headless Chromium in CI. It covers a new layout, escaping, the chase, the stun and the radio's clue (`game/tests_e2e.py`).
- **A/B page lists course nicknames** (PR [#24](https://github.com/pdchhaparwal/backrooms/pull/24)): all six members now appear on `/afcf5a1` by their 656.mba nickname instead of GitHub usernames (a Sprint 2 to-do), with a test that keeps it that way.
- Tests: 55 → 80, all passing. None calls the real LLM.

## What works on staging and production now
All of the above is merged into `main`, deployed to staging, and promoted to production (Dec 2).
- Play from `/play/`. Each run is a new maze, the entity hunts you, and you escape through the EXIT door. Press H for a hint, which points toward the exit. The end screen shows ESCAPED, CAUGHT or THE TAPE RAN OUT, the layout number and a replay link.
- Play Now lists each run's result and layout (with a replay link), and your best run.
- Everything from Sprints 1–2 still works: accounts, the A/B page `/afcf5a1` (now listing our course nicknames), `/afcf5a1/stats`, `/experiment/` and `/healthz`.

## Working with our AI agent
**What didn't work:** our tests passed while the game was broken twice, because the bugs were in browser timing and rendering that Django tests don't run.
- The EXIT sign rendered as **"TIXE"** from some sides, because the texture flips depending on which face of the wall the ray hits.
- Walking into the door only *sometimes* ended the run. A wall stops you up to one frame's step short of it. In one check the player stopped exactly 0.80 tiles from the door's centre, and the escape check was "closer than 0.80". The agent had picked a distance that looked right but depended on frame rate. It's now a check on touching the door tile, with a margin larger than the biggest possible step.

**What we changed:** for every game story, the agent now drives the real game in a browser before opening the PR, using the page's test hook (`window.__backrooms`). It places the player or the entity, holds keys, samples positions, and checks the result: the entity was inside a wall in 0 samples, it was frozen for exactly the 2 s stun, and the run ended ESCAPED from both sides of the door. We then made these checks automatic Playwright tests that run in CI (#23). One test uses Playwright's fake clock to give the game its slowest frames. We put the old escape check back to confirm the test catches it: at normal speed the old check passed, and only the slow-frame test failed.

**What worked:** asking for a property test, not an example. "Every open tile is reachable" is checked on 300 seeds. That caught the generator's first version, which sealed the start into a tiny room on some seeds (one left under 2% of the map open). Doorway punching fixed it.

## Backlog changes for next sprint
- Sprint 4 as planned: touch controls [#8](https://github.com/pdchhaparwal/backrooms/issues/8), reduced flicker and sound settings [#9](https://github.com/pdchhaparwal/backrooms/issues/9), and a leaderboard of fastest escapes [#10](https://github.com/pdchhaparwal/backrooms/issues/10). The leaderboard can now rank by `outcome` and escape time.
- End-to-end tests for each Sprint 4 story as it lands: touch controls (#8) can be driven with Playwright's touch emulation.
- **The radio:** run `radio_eval` against the real model on staging's key and record the scorecard. Use it to tune the prompt.
- Still open from Sprint 2: make CI a required check on `main`; update [#2](https://github.com/pdchhaparwal/backrooms/issues/2)'s text; leave staff and `?v=`-forced sessions out of the Play Now experiment; delete our own A/B test rows on production before the Sprint 4 bot run.
- Carry over: nothing. #5, #6, #7 and #11 close with these PRs.
