# Team retrospective: Backrooms

## What went well

Starting with a walking skeleton gave us a working deployment, authentication, database and tests before we invested in gameplay. Small user stories and reviewed pull requests helped us turn the five-second demo into a procedural maze game with enemy pursuit, replayable levels, an AI radio, mobile controls and accessibility settings. Separating staging from production let us test changes before deliberately releasing them. Our automated suite grew from 24 tests in Sprint 1 to 95 passing tests after Sprint 4's A/B statistics fix ([CI evidence](https://github.com/pdchhaparwal/backrooms/actions/runs/48633265323)).

## What we would do differently

We would verify external requirements before writing code, introduce browser tests earlier, and make release checks part of each sprint rather than leaving them until the end. In Sprint 1, a test pinned the wrong team nickname and therefore validated the wrong A/B URL. In Sprint 3, green Django tests missed a mirrored EXIT sign and a frame-rate-dependent escape bug. In Sprint 4, stale JavaScript and CSS and a focused checkbox exposed further gaps between correct-looking code and actual behaviour. We would also establish CI merge protection and schedule live-model evaluation and production checks earlier.

## How our work with AI agents changed

We moved from asking agents to build features to giving them precise issue acceptance criteria, failure cases and bounded tasks. Independent review became especially valuable: in Sprint 2 it caught a lost end-of-run journal while a radio hint was in flight ([PR #16](https://github.com/pdchhaparwal/backrooms/pull/16)). We then asked agents to reproduce browser failures, write regression tests and check properties across hundreds of maze seeds, rather than trust a passing example. By Sprint 4, we checked the actual assets served by the browser and used focused changes instead of broad rewrites. Our main lesson is that agents accelerate implementation, but the team remains responsible for interpreting the specification, understanding the code and verifying the user experience.

See the [four sprint reports](sprints/) for the supporting examples. Live release checks and the official A/B outcome are tracked separately, rather than treated as completed evidence here.
