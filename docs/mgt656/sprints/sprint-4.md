# Sprint 4 report: mobile controls, accessibility, and fastest escapes

## Sprint goal

Make Backrooms easier to play on phones, give players more control over sound and flickering, and add a leaderboard that rewards the fastest successful escapes. Continue improving the reliability of our A/B testing and automated tests.

## What we built

Each feature was developed on a separate branch, tested, submitted through a pull request, reviewed by a teammate, and merged into `main`. Issues #8, #9 and #10 are closed.

- **A/B test rounding fix** ([#26](https://github.com/pdchhaparwal/backrooms/issues/26), [PR #27](https://github.com/pdchhaparwal/backrooms/pull/27)): Fixed a comparison that could select the wrong winner when different conversion rates rounded to the same displayed value. Added a regression test. Merged into `main`.

- **Mobile touch controls** ([#8](https://github.com/pdchhaparwal/backrooms/issues/8), [PR #28](https://github.com/pdchhaparwal/backrooms/pull/28)): Added on-screen directional and attack buttons. Tested the controls in Chrome's mobile-sized browser simulator and added a Playwright test covering movement, stopping, and attacks. After review we added a **RADIO** button, so phone players can ask for hints too (the H key on a keyboard).

- **Reduced flicker and sound settings** ([#9](https://github.com/pdchhaparwal/backrooms/issues/9), [PR #29](https://github.com/pdchhaparwal/backrooms/pull/29)): Added settings to reduce flashing effects and mute the game. The existing M keyboard shortcut still works. Review found three gaps, and we fixed them before merging:
  - **Keyboard freeze:** a ticked checkbox kept focus and swallowed every key, so W did nothing until the player clicked elsewhere. Now a focused control keeps only Space/Enter. A browser test reproduces the old bug.
  - **Saved per account** (as #9 asks), not per browser: a `PlayerSettings` row per player, a CSRF-protected `POST /settings/`, and the page renders the saved choices, so they follow the player to any device.
  - **OS reduced motion:** a player who hasn't chosen yet gets reduced flicker when their OS asks for reduced motion, and the site's blinking and buzzing CSS animations stop.

- **Fastest-escape leaderboard** ([#10](https://github.com/pdchhaparwal/backrooms/issues/10), [PR #30](https://github.com/pdchhaparwal/backrooms/pull/30)): Added a Top 10 leaderboard based on successful escape times. Each player appears once, with their fastest escape. After review it is also a **public page at `/leaderboard/`** (no login) with a **date** column, as #10 asks. Names are shown without the email part (`player1@example.com` → `player1`), so players' email addresses never appear.

## Testing
I also ran the full test suite locally on December 5: all 94 tests passed. The AI radio fallback evaluation passed all 12 scenarios (100%, above the required 80% threshold). This evaluates the fallback rules, not the live OpenRouter model.

The initial Sprint 4 build passed 94 tests on Postgres. After [PR #34](https://github.com/pdchhaparwal/backrooms/pull/34), [post-merge CI](https://github.com/pdchhaparwal/backrooms/actions/runs/48633265323) ran **95 tests successfully**, including the new A/B aggregation regression. The 11 Playwright end-to-end tests use headless Chromium; they skip locally without Playwright and are required in CI.

- Mobile controls: movement, stopping on release, attacking, the RADIO button, and no horizontal scroll at 390 px.
- Accessibility: settings saved per account and restored in a second browser; Space toggles a focused checkbox without starting the game; **W still works with a checkbox focused** (regression test for the freeze); the OS reduced-motion default; M still toggles mute.
- Leaderboard: ranking, one entry per player, failed runs excluded, top-10 cap, both home designs, the public page without login, dates shown, and no email addresses.
- `/settings/`: login, POST and CSRF required; only the session user's settings change; bad input rejected; partial updates keep the other setting.

#28 and #29 changed the same lines in three files, so we merged #28 first, then brought `main` into #29 and kept both sides before merging it.

## What works on staging now

Checked by hand on https://backrooms-staging.onrender.com after the merges:
- `/leaderboard/` loads without logging in and lists escapes with name, time and date. No email addresses appear.
- On `/play/`, ticking "Reduce flicker" saves it to the account, and it is still ticked after a reload. With the checkbox still focused, W starts the run and walks the player out through the EXIT door: the run ends ESCAPED and is saved.
- At phone width the arrows, RADIO and ATTACK buttons fit without horizontal scrolling.
- Everything from Sprints 1–3 still works: accounts, the maze, the exit, the chase, the radio, `/afcf5a1` and `/afcf5a1/stats`, `/experiment/` and `/healthz`.

On December 10, the [promotion workflow](https://github.com/pdchhaparwal/backrooms/actions/runs/47572839619) was confirmed successful at baseline commit `f06df4a`; `main` and `production` matched. Live Render verification remains outstanding.

## Working with our AI agent

**What worked:** Breaking each feature into small changes and testing immediately helped us find problems before opening pull requests. We used the existing code and data models wherever possible instead of creating new systems. Automated browser tests were particularly useful for features involving keyboard input and page state.

**What didn't work:** GitHub Copilot repeatedly failed during development, so we completed the changes manually with AI guidance. We also encountered a browser issue where the local server was delivering outdated JavaScript and CSS. The source files looked correct, but the browser wasn't running the latest version, so the accessibility settings initially failed to save.

**What we changed:** Instead of rewriting the code when the browser behaved unexpectedly, we inspected the actual files being served, checked browser storage, and restarted the development server. We verified each feature manually before running automated tests.

## Backlog changes and remaining work

- Baseline production promotion is complete; verify the three features on the live service and promote any reviewed closeout changes before the official A/B window.
- Before the A/B bot run, delete our own test impressions and clicks (and test escapes) on production.
- Confirm the AI radio's real-model evaluation results and document the scorecard.
- Complete any outstanding Sprint 4 A/B testing and deployment requirements.
- Hand off final project retrospective and submission to the team after Sprint 4.

### Closeout hardening

A follow-up change reads both A/B variants' impression and click counts in a single database query, avoiding inconsistent snapshots from separate count queries during concurrent visits. Added a regression test for exact counts and one-query aggregation. PR #34 is merged and post-merge CI passed. The closeout adds a focused lint check to the existing CI workflow; verify its result before merging this follow-up. Live deployment and experiment preparation remain outstanding.
