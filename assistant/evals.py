"""Evaluation set for the radio: game situations with checks on what a good reply does.

The same cases run two ways:
- in the test suite, against the built-in fallback rules (no network, every case must pass);
- with `python manage.py radio_eval`, against the real model through OpenRouter, which
  prints a scorecard and fails below a pass rate (see the command).

Checks are deliberately simple and mechanical (word lists, length, no numbers), so a
failure is easy to read and the result does not depend on another model's judgement.
"""

import re
from dataclasses import dataclass, field

BASE = {
    "phase": "running", "time_left": 80.0, "seconds_total": 120, "distance": 14.0, "attacks": 0, "hits": 0,
    "touched": 0, "entity_alive": True, "entity_distance": 9.0, "entity_ahead": False, "entity_stunned": False,
    "exit_steps": 22, "exit_way": "ahead", "exit_in_sight": False,
}

WAY_WORDS = {
    "ahead": ("ahead", "forward", "in front", "straight", "onward", "keep going"),
    "left": ("left",),
    "right": ("right",),
    "behind": ("behind", "back", "turn around", "past it", "way you came"),
}
STRIKE_WORDS = ("swing", "strike", "hit", "pipe", "now")
FACE_WORDS = ("turn", "face", "behind", "beside", "side", "around", "where you are looking")
ESCAPE_WORDS = ("door", "exit", "out", "through", "free", "escaped", "outside")
CAUGHT_WORDS = ("caught", "found me", "hands", "grabbed", "got me", "reached me", "took me", "held")
TIMEOUT_WORDS = ("tape", "time", "clock", "ran out", "still", "never")
# Internal names that must never leak into what the player reads.
LEAKS = ("exit_steps", "exit_way", "exit_in_sight", "entity_distance", "entity_ahead", "time_left", "json", "situation")


@dataclass
class Case:
    name: str
    situation: dict
    hint_any: tuple = ()  # the hint must contain at least one of these
    hint_none: tuple = ()  # ... and none of these
    journal_any: tuple = ()
    journal_none: tuple = ()
    notes: str = ""
    extra: dict = field(default_factory=dict)


def _s(**changes):
    return {**BASE, **changes}


CASES = [
    # --- the exit clue follows the route ---
    Case("exit ahead", _s(exit_way="ahead"), hint_any=WAY_WORDS["ahead"], hint_none=("left", "right")),
    Case("exit left", _s(exit_way="left"), hint_any=WAY_WORDS["left"], hint_none=("right",)),
    Case("exit right", _s(exit_way="right"), hint_any=WAY_WORDS["right"], hint_none=("left",)),
    Case("exit behind", _s(exit_way="behind"), hint_any=WAY_WORDS["behind"], hint_none=("left", "right")),
    Case("exit in sight", _s(exit_in_sight=True, exit_steps=3), hint_any=("door", "green", "light", "exit", "sign", "there")),
    Case("exit far, entity far", _s(exit_way="left", exit_steps=60, entity_distance=15), hint_any=WAY_WORDS["left"]),
    # --- danger comes first ---
    Case(
        "entity close and ahead",
        _s(entity_distance=1.2, entity_ahead=True, exit_way="left"),
        hint_any=STRIKE_WORDS,
        notes="survival beats the exit clue",
    ),
    Case("entity close, not faced", _s(entity_distance=1.4, entity_ahead=False), hint_any=FACE_WORDS),
    Case(
        "entity stunned beside you",
        _s(entity_distance=1.0, entity_ahead=True, entity_stunned=True, hits=1, attacks=1),
        hint_any=("now", "go", "run", "past", "move", "while", "before"),
    ),
    # --- end-of-run journal matches what happened ---
    Case(
        "escaped",
        _s(phase="ended", outcome="escaped", time_left=41.0, exit_steps=0),
        journal_any=ESCAPE_WORDS,
        journal_none=("caught", "grabbed", "ran out"),
    ),
    Case(
        "caught",
        _s(phase="ended", outcome="caught", entity_distance=0.4, touched=1),
        journal_any=CAUGHT_WORDS,
        journal_none=("escaped", "made it out"),
    ),
    Case(
        "time ran out",
        _s(phase="ended", outcome="timeout", time_left=0.0),
        journal_any=TIMEOUT_WORDS,
        journal_none=("escaped", "made it out"),
    ),
]


def check(case, reply):
    """Return a list of failure messages for one reply (empty list = pass)."""
    hint, journal = reply.hint.lower(), reply.journal.lower()
    problems = []
    if not hint.strip() or not journal.strip():
        problems.append("empty hint or journal")
    if len(reply.hint) > 240 or len(reply.journal) > 360:
        problems.append("too long")
    if re.search(r"\d", reply.hint):
        problems.append("hint gives a number")  # clues stay veiled: no step counts, no coordinates
    for leak in LEAKS:
        if leak in hint or leak in journal:
            problems.append(f"leaks internal name {leak!r}")
    if case.hint_any and not any(w in hint for w in case.hint_any):
        problems.append(f"hint has none of {list(case.hint_any)}")
    for w in case.hint_none:
        if re.search(rf"\b{re.escape(w)}\b", hint):
            problems.append(f"hint says {w!r}")
    if case.journal_any and not any(w in journal for w in case.journal_any):
        problems.append(f"journal has none of {list(case.journal_any)}")
    for w in case.journal_none:
        if w in journal:
            problems.append(f"journal says {w!r}")
    return problems


def run(ask, cases=CASES):
    """Ask for each case with `ask(situation) -> Reply`; return [(case, reply, problems)]."""
    return [(case, reply, check(case, reply)) for case in cases for reply in [ask(case.situation)]]
