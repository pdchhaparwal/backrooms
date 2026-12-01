from django import forms


class SituationForm(forms.Form):
    """The game state the browser sends. Only numbers and flags: no free text from the
    player reaches the prompt, so there is nothing to prompt-inject."""

    phase = forms.ChoiceField(choices=[("running", "running"), ("ended", "ended")])
    time_left = forms.FloatField(min_value=0, max_value=600)
    seconds_total = forms.FloatField(min_value=1, max_value=600)
    distance = forms.FloatField(min_value=0, max_value=5000)
    attacks = forms.IntegerField(min_value=0, max_value=10000)
    hits = forms.IntegerField(min_value=0, max_value=10000)
    touched = forms.IntegerField(min_value=0, max_value=10000)
    entity_alive = forms.BooleanField(required=False)
    entity_distance = forms.FloatField(min_value=0, max_value=100)
    entity_ahead = forms.BooleanField(required=False, help_text="Entity is within ~45° of where the player faces")
    entity_stunned = forms.BooleanField(required=False, help_text="Entity is frozen by a pipe hit")
    # Exit clues (#5): where the route to the exit door goes, never its coordinates.
    exit_steps = forms.IntegerField(required=False, min_value=0, max_value=2000, help_text="Steps along the route to the exit")
    exit_way = forms.ChoiceField(
        required=False,
        choices=[(w, w) for w in ("ahead", "left", "right", "behind")],
        help_text="Which way the route to the exit heads, relative to where the player faces",
    )
    exit_in_sight = forms.BooleanField(required=False, help_text="Nothing stands between the player and the exit door")
    outcome = forms.ChoiceField(
        required=False, choices=[(o, o) for o in ("escaped", "caught", "timeout")], help_text="How the run ended"
    )
    run_id = forms.IntegerField(required=False, min_value=1)

    def clean(self):
        data = super().clean()
        # Optional fields the browser left out are dropped, so the prompt only shows what we know.
        for name in ("exit_steps", "exit_way", "outcome"):
            if data.get(name) in (None, ""):
                data.pop(name, None)
        return data
