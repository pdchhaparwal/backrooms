# The Backrooms — MGT656 team `mighty-frog`

A small first-person web game set in "Level 0" of the Backrooms: endless mono-yellow hallways, damp carpet, humming fluorescent lights, and something walking toward you.

Find the door marked **EXIT** before the entity catches you or the tape runs out. Every run is a new maze, and a crackling radio (our AI feature) gives you cryptic hints. Behind the game: accounts, Postgres, staging and production on Render, CI, an A/B test page, and a backlog run in sprints.

| | |
|---|---|
| **Staging app** | https://backrooms-staging.onrender.com |
| **Production app** | https://backrooms-production.onrender.com |
| **A/B test page** | https://backrooms-staging.onrender.com/afcf5a1 |
| **A/B stats (JSON)** | https://backrooms-staging.onrender.com/afcf5a1/stats |
| **Project board** | https://github.com/users/pdchhaparwal/projects/2 |
| **Backlog** | [Issues labeled `user story`](https://github.com/pdchhaparwal/backrooms/issues?q=label%3A%22user+story%22) |
| **Sprint reports** | [`docs/mgt656/sprints/`](docs/mgt656/sprints/) (latest: [Sprint 4](docs/mgt656/sprints/sprint-4.md)) |

> **Heads-up:** staging runs on Render's free tier, which sleeps after ~15 minutes of inactivity. The first request after a nap can take **up to ~50 seconds**. After that it's fast.

---

## Contents
1. [Quick start for graders](#1-quick-start-for-graders)
2. [How to play](#2-how-to-play)
3. [Page variants (login, Play Now, instructions)](#3-page-variants)
4. [The A/B test page](#4-the-ab-test-page)
5. [Tech stack and architecture](#5-tech-stack-and-architecture)
6. [Repository layout](#6-repository-layout)
7. [Run it locally](#7-run-it-locally)
8. [Tests](#8-tests)
9. [Seed command and grader accounts](#9-seed-command-and-grader-accounts)
10. [Deploying to staging (Render + Neon)](#10-deploying-to-staging-render--neon)
11. [Configuration reference](#11-configuration-reference)
12. [How we work: sprints, backlog, board](#12-how-we-work-sprints-backlog-board)
13. [Troubleshooting](#13-troubleshooting)
14. [Team](#14-team)

---

## 1. Quick start for graders

1. Open **https://backrooms-staging.onrender.com/accounts/login/** (allow up to ~50 s for the first load).
2. Log in with a seeded account. **Passwords are in our submission notes**, not in this repo.

   | Account | Role | What it can do |
   |---|---|---|
   | `admin@example.com` | Superuser | Everything below, plus the Django admin at `/admin/` |
   | `player1@example.com` | Player | Play the game |
   | `player2@example.com` | Player | Play the game |

   Or create your own account at `/accounts/signup/`.
3. Click **Play Now** → read the instructions → click **I'm ready** / **Begin tape** → press **W** to start the run (up to 120 seconds).
4. Check the A/B test: open `/afcf5a1` in a private window, click the button, then open `/afcf5a1/stats`.
5. As admin, open `/admin/` → **Impressions** and **Clicks** to see the raw A/B rows with timestamps.

## 2. How to play

You start somewhere in Level 0. Somewhere else is a door marked **EXIT**, with a green sign. Something is hunting you along the hallways. You have **120 seconds** (the timer starts on your first key press). A run ends one of three ways: **ESCAPED** (you reached the door), **CAUGHT** (it reached you), or **THE TAPE RAN OUT**.

| Key | Action |
|---|---|
| `W` or `↑` | Move forward |
| `S` or `↓` | Move backward |
| `A` or `←` | Turn left |
| `D` or `→` | Turn right |
| `Space` | Swing the pipe: if the entity is close and in front of you, it is **stunned for 2 seconds** (it can't be killed) |
| `R` | New run (a new layout; on a replay link, the same layout again) |
| `M` | Mute / unmute the fluorescent hum |
| `H` | Ask **the radio** (AI survival assistant) for a hint |

On phones, the on-screen arrows, ATTACK and RADIO controls provide the same gameplay actions. Reduced flicker and mute preferences are saved per account. The public `/leaderboard/` lists the ten fastest successful escapes.

- **A new maze every run.** The server generates each layout from a seed ([`game/levelgen.py`](game/levelgen.py)); every open tile is reachable, and the exit is set far from the start. The end screen shows the layout number: **replay this layout** opens `/play/?seed=N`.
- **The entity hunts you.** It follows the shortest path around walls to you (a breadth-first search over the maze) and walks straight at you when nothing is in the way. It is slower than you, so you can outrun it, but not stand still.
- **Runs are saved.** When a run ends it is stored for your account with its result and layout; the Play Now page lists your last 5 runs (with a replay link for each layout) and your best (fastest escape first; otherwise most tiles walked).
- **The radio (AI feature).** Press `H` any time for a cryptic hint based on your current situation, including veiled clues about which way the exit is ("the air moves to your left"); when a run ends, the radio also writes an eerie journal entry about how it ended. The browser only sends numbers, flags and fixed choices (time left, where the entity is, which way the route to the exit heads); the server calls the LLM through OpenRouter and asks for JSON `{"hint", "journal"}`. With no API key, or if the call fails or times out, built-in rules answer instead, so the game never breaks. Each player gets 40 replies per 24 hours. Every reply is stored (admin → *Radio messages*). An evaluation set of 12 situations checks the replies (`python manage.py radio_eval`; see [Tests](#8-tests)). Code: [`assistant/`](assistant/).
- A **key monitor** under the game lights up each key as you press it, so you can confirm every control registers.
- The **end screen** shows how the run ended and how long it took, distance walked, attacks and hits, the layout number, and a checklist of which controls you tested (✓ / ·).
- Want a different run length? Add `?t=30` to the URL (`/play/?t=30` = 30 seconds; 1–600 allowed).
- The graphics are intentionally low-fi: a ~600-line software raycaster in plain JavaScript (`game/static/game/backrooms.js`) drawing to a 320×200 canvas. No libraries, no image files.

## 3. Page variants

The **login**, **Play Now** and **instructions** pages each have two designs:

| Page | Variant A — "Level 0" | Variant B — "Found footage" |
|---|---|---|
| Login `/accounts/login/` | Yellow wallpaper card, "Enter Level 0" | VHS terminal, "Identify yourself", blinking REC |
| Play Now `/` | Big flickering title, **PLAY NOW** | Tape label, **▶ PLAY NOW** |
| Instructions `/instructions/` | Table of keys | Keyboard keycap diagram |

- Each visitor gets a **random** variant per page, and it **sticks** for their session.
- Force a variant with `?v=a` or `?v=b` (e.g. `/?v=b`); the choice then sticks too.
- The footer of every variant page shows which one you're on and links to the other.
- Logic: [`game/variants.py`](game/variants.py). Templates: `game/templates/registration/login_{a,b}.html`, `game/templates/game/home_{a,b}.html`, `game/templates/game/instructions_{a,b}.html`.

**Play Now experiment ([#4](https://github.com/pdchhaparwal/backrooms/issues/4)).** Each session's first Play Now view records the design it saw, and the first run that session starts counts as a conversion. Staff see views, runs started and conversion rate per design at **`/experiment/`** (link in the nav when logged in as admin). Code: [`game/experiment.py`](game/experiment.py).

## 4. The A/B test page

**URL:** `/<hash>` where `hash` = the first 7 hex characters of `sha1(team nickname)`.
Our nickname is `mighty-frog`, so the page is **`/afcf5a1`** and the stats are **`/afcf5a1/stats`**. (Sprint 1 mistakenly used `656-mba-backrooms` → `/ef88062`; that URL now redirects here.)

```bash
python -c "import hashlib; print(hashlib.sha1(b'mighty-frog').hexdigest()[:7])"   # afcf5a1
```

**What the page does (matches the course spec):**

| Rule | How it's implemented |
|---|---|
| Public, returns 200, no login, no pop-ups | Plain Django view, no auth decorator |
| Lists team members | Read from `docs/mgt656/team.yaml` |
| Exactly one `<button id="abtest">` reading `kudos` or `thanks` | Standalone template with a single button (no nav bar, so no other buttons) |
| Each new visitor gets a random 50/50 variant, kept in their session | `random.choice(["kudos", "thanks"])` on the **server**; visitor id stored in the Django session |
| One impression per visitor; reloads/redirects don't count again | `Impression.visitor_id` is unique; existing visitors are looked up, not re-inserted |
| Click via `<form method="post">`, at most once per visitor | `Click` has a one-to-one link to the visitor's `Impression`; duplicates are ignored |
| Redirect back adds no impression and keeps the variant | Click view redirects to `/afcf5a1`, which finds the existing impression |
| Impressions and clicks stored with timestamps | `created_at` on both models, in Postgres |
| `/afcf5a1/stats` returns live JSON with `preferred` | Computed from the database on every request |

**Example stats response:**
```json
{
  "preferred": "kudos",
  "kudos":  {"impressions": 12, "clicks": 5, "click_rate": 0.4167},
  "thanks": {"impressions": 10, "clicks": 3, "click_rate": 0.3}
}
```
`preferred` is the variant with the **higher click-through rate** (clicks ÷ impressions). Ties, including no data yet, go to `kudos`.

Code: [`abtest/`](abtest/) — `models.py`, `views.py`, `urls.py`, `tests.py`.

## 5. Tech stack and architecture

| Layer | Choice | Why |
|---|---|---|
| Framework | **Django 5.2** (Python 3.12) | Accounts, sessions, admin and migrations out of the box |
| Database | **PostgreSQL** on **Neon** (free tier) | Required by the course; managed, nothing to install |
| Hosting | **Render** web service (free tier), defined in [`render.yaml`](render.yaml) | Deploys automatically on every push to `main` |
| App server | gunicorn | Production WSGI server |
| Static files | WhiteNoise | Serves CSS/JS from the app, no CDN needed |
| Game | Vanilla JavaScript + `<canvas>` | No build step, no dependencies |

```
 Browser ──HTTPS──▶ Render (gunicorn + Django) ──DATABASE_URL──▶ Neon Postgres
                       │
                       ├─ /accounts/*        Django auth (login variants, signup, logout)
                       ├─ / /instructions/   Play Now + instructions (variants, login required)
                       ├─ /play/             game page → static/game/backrooms.js
                       ├─ /afcf5a1[/stats]   A/B test (public)
                       └─ /admin/            Django admin
```

It follows 12-factor conventions: all config and secrets come from environment variables, the database is attached via `DATABASE_URL`, the app binds to `$PORT`, logs go to stdout, and schema changes go through migrations.

## 6. Repository layout

```
backrooms/
├── config/                  Django project: settings.py, urls.py, wsgi.py
├── game/                    Accounts, pages, game, seed command
│   ├── views.py             login/signup/home/instructions/play/runs/healthz
│   ├── levelgen.py          seeded maze generator (layout, start, entity, exit)
│   ├── models.py            Run (result, layout seed), Play Now experiment
│   ├── variants.py          per-visitor A/B page variants (?v=a|b)
│   ├── management/commands/seed.py   creates grader accounts
│   ├── templates/           login_a/b, signup, home_a/b, instructions_a/b, play
│   ├── static/game/         site.css, backrooms.js (raycaster, chase, exit)
│   └── tests.py
├── assistant/               The radio (AI survival assistant)
│   ├── llm.py               OpenRouter call, prompt, fallback rules
│   ├── evals.py             evaluation set (situations + checks)
│   ├── management/commands/radio_eval.py   runs the eval against the model
│   └── tests.py
├── abtest/                  The course A/B test page
│   ├── models.py            Impression, Click
│   ├── views.py             page, click, stats
│   └── tests.py
├── templates/base.html      shared layout (nav, footer, themes)
├── docs/mgt656/
│   ├── team.yaml            team nickname + members (drives the A/B page)
│   ├── backlog.md           backlog overview
│   ├── technical.md         technical-challenge items + testing strategy
│   └── sprints/             one report per sprint
├── scripts/create_backlog.sh   creates the user-story issues via GitHub's API
├── .github/workflows/       CI (lint and tests on Postgres) + Promote to production
├── render.yaml              Render blueprint (staging + production)
├── requirements.txt
└── manage.py
```

## 7. Run it locally

Requires Python 3.12+.

```bash
git clone https://github.com/pdchhaparwal/backrooms.git
cd backrooms
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt

export DEBUG=true                     # Windows: set DEBUG=true
python manage.py migrate
python manage.py seed                 # local password for all 3 accounts: backrooms-local-only
python manage.py runserver
```

Open http://127.0.0.1:8000. Without `DATABASE_URL` the app uses a local SQLite file (`db.sqlite3`), which is handy for quick work.

To run locally against **Postgres** (same as staging), point `DATABASE_URL` at any Postgres database before `migrate`:
```bash
export DATABASE_URL="postgresql://USER:PASSWORD@HOST:5432/DBNAME"
```

## 8. Tests

```bash
python manage.py test
```

80 tests, all passing on Postgres (CI runs them on every pull request). No test calls the real LLM or any other outside service:

- **A/B counting rules:** one impression per visitor, reloads don't count, one click max, redirects keep the variant, GET on the click URL is rejected, CSRF works, both variants appear across visitors, wrong hash → 404
- **Stats:** `preferred` uses click rate, not raw clicks; stats update live; empty database still returns valid JSON
- **Seed:** creates the 3 accounts, is idempotent, seeded players can log in, missing passwords don't crash startup
- **Auth and pages:** login required for the game pages, signup → login → logout, every page variant renders, `?v=` sticks
- **Runs:** saved for the session user only, validated, CSRF-protected; best run = fastest escape first; Play Now history
- **Layouts:** on 300 seeds, every open tile is reachable, one exit far from the start, the entity can reach you; same seed → same layout; `?seed=` replays; the seed is saved with the run
- **The radio:** every failure path falls back to rules (no key, timeout, HTTP error, bad JSON), daily limit, input validation (only numbers, flags and fixed choices reach the prompt), exit clues reach the model
- **Radio evaluation set:** all 12 situations pass on the fallback rules, and the checks catch bad replies
- **End-to-end, in a real browser** ([`game/tests_e2e.py`](game/tests_e2e.py), headless Chromium via Playwright against a live server): R gives a new layout and a replay link keeps the same one; walking into the exit escapes and saves the run (from two sides of a door, and with the slowest frames the game allows, using Playwright's fake clock); the entity goes around walls (never inside one) and catches you; a hit stuns it for 2 s; the radio's exit clue follows the route. Any JavaScript error on the page fails the test.

The browser tests need the dev requirements. Without Playwright they are skipped locally; CI sets `E2E_REQUIRED=1`, so there they always run:
```bash
pip install -r requirements-dev.txt && python -m playwright install chromium
python manage.py test game.tests_e2e
```

To score the real model on the evaluation set (needs a key; prints a scorecard, fails below 80%):
```bash
OPENROUTER_API_KEY=... python manage.py radio_eval
python manage.py radio_eval --rules      # the fallback rules, offline
```

## 9. Seed command and grader accounts

```bash
python manage.py seed
```

- Creates or updates `admin@example.com` (superuser), `player1@example.com` and `player2@example.com`.
- **Idempotent:** safe to run any number of times; it never creates duplicates.
- Passwords come from environment variables, never from git:
  - `SEED_ADMIN_PASSWORD` → admin
  - `SEED_PLAYER_PASSWORD` → both players
- On Render it runs on **every deploy**, so changing a password in Render's Environment tab and redeploying resets the account to the new password.
- Locally with `DEBUG=true` and no env vars, all three use `backrooms-local-only`.

## 10. Deploying: staging and production (Render + Neon)

| | Staging | Production |
|---|---|---|
| Render service | `backrooms-staging` | `backrooms-production` |
| Deploys from | `main`, automatically on every merge | `production` branch only |
| Database | its own Neon database | its own, separate Neon database |
| `APP_ENV` | `staging` (red STAGING badge in the nav) | `production` (no badge) |

**Release flow:** branch → pull request (CI runs the tests on Postgres) → teammate review → merge to `main` → staging deploys → check staging → **promote**: GitHub → **Actions** → **Promote to production** → **Run workflow**. That fast-forwards the `production` branch to `main`, and Render deploys it. (Same thing from a terminal: `git push origin main:production`.)

Both services use `healthCheckPath: /healthz`, which returns 200 only if the app can reach its database. If `APP_ENV` is `staging` or `production` and `DATABASE_URL` is missing, the app refuses to start rather than silently using a throwaway SQLite file.

Setting up an environment from scratch:

1. **Database (Neon):** create a project → **Connect** → choose the database and role, turn **Connection pooling off**, and copy the connection string (`postgresql://…?sslmode=require`).
2. **App (Render):** **New → Blueprint** → select this repo. Render reads `render.yaml` and asks for:
   - `DATABASE_URL` — the Neon string
   - `SEED_ADMIN_PASSWORD`, `SEED_PLAYER_PASSWORD` — grader passwords
   - (`SECRET_KEY` is generated automatically)
3. Click **Apply**. Each deploy runs:
   - build: `pip install -r requirements.txt && python manage.py collectstatic --noinput`
   - start: `python manage.py migrate --noinput && python manage.py seed && gunicorn config.wsgi --bind 0.0.0.0:$PORT`
4. Every push to `main` redeploys automatically.

**Healthy deploy logs look like:** `Applying … OK` → `seed complete` → `Listening at: http://0.0.0.0:10000`.

## 11. Configuration reference

| Variable | Required on Render | Default | Purpose |
|---|---|---|---|
| `DATABASE_URL` | **Yes** | local SQLite | Postgres connection string |
| `SECRET_KEY` | Yes (auto-generated) | insecure dev key | Django signing key |
| `SEED_ADMIN_PASSWORD` | Yes | — | Password for `admin@example.com` |
| `SEED_PLAYER_PASSWORD` | Yes | — | Password for `player1@` / `player2@example.com` |
| `APP_ENV` | Set in `render.yaml` | `local` | `staging` or `production`; shows the env badge and enforces `DATABASE_URL` |
| `PYTHON_VERSION` | Set in `render.yaml` | — | Python version on Render (3.12.8) |
| `DEBUG` | No | `false` | Debug mode; local only |
| `ALLOWED_HOSTS` | No | `localhost,127.0.0.1` | Extra hostnames (Render's hostname is added automatically) |
| `DEMO_SECONDS` | No | `120` | Length of a game run, in seconds |
| `TEAM_NICKNAME` | No | from `team.yaml` | Override the nickname used for the A/B hash |
| `LOG_LEVEL` | No | `INFO` | Logging level |
| `OPENROUTER_API_KEY` | For real AI replies | — | Server-side OpenRouter key. Without it the radio uses built-in rules |
| `OPENROUTER_MODEL` | No | `anthropic/claude-haiku-4.5` | Any OpenRouter model id |
| `OPENROUTER_TIMEOUT` | No | `8` | Seconds before falling back to the rules |
| `ASSISTANT_DAILY_LIMIT` | No | `40` | Radio replies per player per 24 hours |

## 12. How we work: sprints, backlog, board

- **Board:** [Backrooms project](https://github.com/users/pdchhaparwal/projects/2). The **View 1** tab shows status (Todo / In Progress / Done); the **Sprints** tab shows stories by iteration.
- **Iterations:** Sprint 1 Nov 3–11 · Sprint 2 Nov 12–18 · Sprint 3 Nov 19–Dec 2 · Sprint 4 Dec 3–11.
- **Backlog:** every story is a GitHub issue labeled `user story`, written as *"As a …, I want …, so that …"* with acceptance criteria as a checklist.

  | Sprint | Stories |
  |---|---|
  | 1 | [#1](https://github.com/pdchhaparwal/backrooms/issues/1) Walking skeleton (done) |
  | 2 | [#2](https://github.com/pdchhaparwal/backrooms/issues/2) Production env · [#3](https://github.com/pdchhaparwal/backrooms/issues/3) Save runs + personal best · [#4](https://github.com/pdchhaparwal/backrooms/issues/4) Play Now variant experiment |
  | 3 | [#5](https://github.com/pdchhaparwal/backrooms/issues/5) Exit door · [#6](https://github.com/pdchhaparwal/backrooms/issues/6) Entity chases you · [#7](https://github.com/pdchhaparwal/backrooms/issues/7) New layout every run |
  | 4 | [#8](https://github.com/pdchhaparwal/backrooms/issues/8) Touch controls · [#9](https://github.com/pdchhaparwal/backrooms/issues/9) Reduced-flicker + sound settings · [#10](https://github.com/pdchhaparwal/backrooms/issues/10) Leaderboard |

- **Sprint reports:** `docs/mgt656/sprints/sprint-N.md`, on `main` before each deadline.
- **Team file:** `docs/mgt656/team.yaml` — team nickname plus each member's nickname and GitHub username. The app reads this file, so the A/B page updates automatically when it changes.
- **Workflow (from Sprint 2):** branch → pull request → teammate review → merge to `main` → Render deploys staging.

## 13. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Staging takes ~50 s to load | Free tier was asleep. Wait; later requests are fast. |
| `Bad Request (400)` | The hostname isn't allowed. Render's own hostname is added automatically; for a custom domain, add it to `ALLOWED_HOSTS`. |
| `CSRF verification failed` on login | Usually an old tab. Reload the page and submit again. |
| A/B stats reset to 0 after a deploy | `DATABASE_URL` is missing, so the app fell back to temporary SQLite. Set it in Render → Environment. |
| Grader account can't log in | Check `SEED_ADMIN_PASSWORD` / `SEED_PLAYER_PASSWORD` in Render, then redeploy (seed resets the passwords). |
| Game doesn't react to keys | Click on the page once so it has focus, then press `W`. |
| No hum | Browsers block audio until you press a key; press `M` to toggle. |

## 14. Team

Team nickname: **`mighty-frog`**

| GitHub |
|---|
| [@pdchhaparwal](https://github.com/pdchhaparwal) |
| [@apoorve-tyagi](https://github.com/apoorve-tyagi) |
| [@PrabhashC](https://github.com/PrabhashC) |
| [@keshhh](https://github.com/keshhh) |
| [@GLM321](https://github.com/GLM321) |
| [@shashwatb10](https://github.com/shashwatb10) |

Built for MGT656 (Management of Software Development), Yale School of Management, Fall 2026.
