# Sprint 4 report: mobile controls, accessibility, and fastest escapes

## Sprint goal

Make Backrooms easier to play on phones, give players more control over sound and flickering, and add a leaderboard that rewards the fastest successful escapes. Continue improving the reliability of our A/B testing and automated tests.

## What we built

Each feature was developed on a separate branch, tested, and submitted through a pull request.

- **A/B test rounding fix** ([#26](https://github.com/pdchhaparwal/backrooms/issues/26), [PR #27](https://github.com/pdchhaparwal/backrooms/pull/27)): Fixed a comparison that could select the wrong winner when different conversion rates rounded to the same displayed value. Added a regression test. Merged into `main`.

- **Mobile touch controls** ([#8](https://github.com/pdchhaparwal/backrooms/issues/8), [PR #28](https://github.com/pdchhaparwal/backrooms/pull/28)): Added on-screen directional and attack buttons. Tested the controls in Chrome's mobile-sized browser simulator and added a Playwright test covering movement, stopping, and attacks.

- **Reduced flicker and sound settings** ([#9](https://github.com/pdchhaparwal/backrooms/issues/9), [PR #29](https://github.com/pdchhaparwal/backrooms/pull/29)): Added settings to reduce flashing effects and mute the game. Both preferences are saved in the browser and restored after refreshing. The existing M keyboard shortcut still works.

- **Fastest-escape leaderboard** ([#10](https://github.com/pdchhaparwal/backrooms/issues/10), [PR #30](https://github.com/pdchhaparwal/backrooms/pull/30)): Added a Top 10 leaderboard based on successful escape times. Each player appears once using their fastest escape. The leaderboard is shared across both homepage variants.

## Testing

Each feature branch passed its full local test suite, with 82 tests passing and no failures.

- Mobile controls were tested manually at a 390 × 844 viewport and through Playwright.
- Accessibility settings were tested manually for sound, flickering, saved preferences, and keyboard interaction. Playwright also checks preference persistence.
- The leaderboard test checks ranking order, duplicate players, unsuccessful runs, the Top 10 limit, and both homepage designs.
- GitHub CI passed on the three feature pull requests when checked.

These results are for the individual feature branches. We still need to test the combined version after merging the PRs.

## What works on staging and production now

The A/B test fix was merged into `main`. The three gameplay features have been tested locally and submitted for review but have not yet been confirmed on staging or production.

After the PRs merge, we will test the combined game on staging, run the full automated test suite, and verify production after promotion.

## Working with our AI agent

**What worked:** Breaking each feature into small changes and testing immediately helped us find problems before opening pull requests. We used the existing code and data models wherever possible instead of creating new systems. Automated browser tests were particularly useful for features involving keyboard input and page state.

**What didn't work:** GitHub Copilot repeatedly failed during development, so we completed the changes manually with AI guidance. We also encountered a browser issue where the local server was delivering outdated JavaScript and CSS. The source files looked correct, but the browser wasn't running the latest version, so the accessibility settings initially failed to save.

**What we changed:** Instead of rewriting the code when the browser behaved unexpectedly, we inspected the actual files being served, checked browser storage, and restarted the development server. We verified each feature manually before running automated tests.

## Backlog changes and remaining work

- Complete teammate reviews and merge PRs #28, #29, and #30.
- Resolve any conflicts between the mobile-controls and accessibility changes.
- Run the full test suite on the combined version.
- Verify all three features on staging and production.
- Confirm the AI radio's real-model evaluation results and document the scorecard.
- Complete any outstanding Sprint 4 A/B testing and deployment requirements.
- Prepare the final project retrospective and submission.
