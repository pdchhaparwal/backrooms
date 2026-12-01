"""Run the radio's evaluation set (assistant/evals.py) and print a scorecard.

    python manage.py radio_eval              # the real model, through OpenRouter
    python manage.py radio_eval --rules      # the built-in fallback rules only
    python manage.py radio_eval --min-pass 0.8

Uses OPENROUTER_API_KEY / OPENROUTER_MODEL like the app does. A case whose call fell back
to the rules (timeout, HTTP error, bad JSON) counts as a failure when evaluating the model.
Exits with an error if the pass rate is below --min-pass, so it can gate a prompt change.
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from assistant import evals, llm


class Command(BaseCommand):
    help = "Run the radio evaluation set against the model (or the fallback rules) and score it."

    def add_arguments(self, parser):
        parser.add_argument("--rules", action="store_true", help="evaluate the built-in fallback rules, no network")
        parser.add_argument("--min-pass", type=float, default=0.8, help="minimum pass rate, 0-1 (default 0.8)")

    def handle(self, *args, rules=False, min_pass=0.8, **options):
        if not rules and not settings.OPENROUTER_API_KEY:
            raise CommandError("OPENROUTER_API_KEY is not set. Set it, or use --rules to evaluate the fallback rules.")
        ask = llm.fallback if rules else llm.ask_radio
        target = "fallback rules" if rules else settings.OPENROUTER_MODEL
        self.stdout.write(f"Radio eval: {len(evals.CASES)} cases against {target}\n")

        passed = 0
        for case, reply, problems in evals.run(ask):
            if not rules and reply.source != "llm":
                problems = [f"model call failed, rules answered ({reply.error})"] + problems
            ok = not problems
            passed += ok
            mark = self.style.SUCCESS("PASS") if ok else self.style.ERROR("FAIL")
            self.stdout.write(f"{mark}  {case.name}")
            self.stdout.write(f"      hint:    {reply.hint}")
            if case.journal_any or case.journal_none:
                self.stdout.write(f"      journal: {reply.journal}")
            for p in problems:
                self.stdout.write(f"      - {p}")

        rate = passed / len(evals.CASES)
        self.stdout.write(f"\n{passed}/{len(evals.CASES)} passed ({rate:.0%}); required {min_pass:.0%}")
        if rate < min_pass:
            raise CommandError("radio eval below the required pass rate")
