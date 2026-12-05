from django.conf import settings
from django.db import models
from django.db.models import Case, F, IntegerField, OuterRef, Subquery, Value, When


class Run(models.Model):
    """One finished run of Level 0 by a logged-in player."""

    ESCAPED, CAUGHT, TIMEOUT = "escaped", "caught", "timeout"
    OUTCOMES = ((ESCAPED, "Escaped"), (CAUGHT, "Caught"), (TIMEOUT, "Time ran out"))

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="runs")
    seconds = models.FloatField(help_text="Time survived, in seconds")
    distance = models.FloatField(help_text="Tiles walked")
    attacks = models.PositiveIntegerField(default=0)
    hits = models.PositiveIntegerField(default=0)
    touched = models.PositiveIntegerField(default=0, help_text="Times the entity touched the player")
    banished = models.BooleanField(default=False, help_text="Entity banished during the run")
    outcome = models.CharField(max_length=10, choices=OUTCOMES, default=TIMEOUT)
    seed = models.PositiveBigIntegerField(null=True, blank=True, help_text="Layout seed; replay it at /play/?seed=N")
    created_at = models.DateTimeField(auto_now_add=True)

    # "Best" = an escape beats everything (fastest escape first); otherwise banished the
    # entity, then walked the furthest; ties go to the earliest run.
    BEST_ORDER = ("-escaped_rank", F("escape_time").asc(nulls_last=True), "-banished", "-distance", "created_at")

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "-created_at"], name="run_user_recent")]

    def __str__(self):
        return f"{self.user} · {self.get_outcome_display()} · {self.distance:.1f} tiles"

    @classmethod
    def best_for(cls, user):
        return cls.ranked().filter(user=user).first()

    @classmethod
    def leaderboard(cls, limit=10):
        """Fastest escapes (#10): each player's single fastest escape, fastest first."""
        best_escape = (
            cls.objects.filter(user_id=OuterRef("user_id"), outcome=cls.ESCAPED)
            .order_by("seconds", "created_at", "pk")
            .values("pk")[:1]
        )
        return (
            cls.objects.filter(outcome=cls.ESCAPED, pk=Subquery(best_escape))
            .select_related("user")
            .order_by("seconds", "created_at", "pk")[:limit]
        )

    @classmethod
    def ranked(cls):
        """Runs in best-first order (see BEST_ORDER)."""
        escaped = When(outcome=cls.ESCAPED, then=Value(1))
        return cls.objects.annotate(
            escaped_rank=Case(escaped, default=Value(0), output_field=IntegerField()),
            escape_time=Case(When(outcome=cls.ESCAPED, then=F("seconds")), default=None),
        ).order_by(*cls.BEST_ORDER)


class PlayNowView(models.Model):
    """Play Now page experiment: one row per session, recording the design it first saw."""

    VARIANTS = (("a", "A · Level 0"), ("b", "B · Found footage"))

    visitor_id = models.CharField(max_length=36, unique=True)
    variant = models.CharField(max_length=1, choices=VARIANTS)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.visitor_id} saw Play Now {self.variant.upper()}"


class PlayNowStart(models.Model):
    """Conversion: that session went on to start a run. At most one per view."""

    view = models.OneToOneField(PlayNowView, on_delete=models.CASCADE, related_name="start")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.view.visitor_id} started a run (variant {self.view.variant.upper()})"


class PlayerSettings(models.Model):
    """Accessibility settings (#9), saved per account so they follow the player across devices."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="game_settings")
    reduce_flicker = models.BooleanField(default=False)
    muted = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user}: reduce_flicker={self.reduce_flicker} muted={self.muted}"
