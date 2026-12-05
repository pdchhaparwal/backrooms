from django import template

register = template.Library()


@register.filter
def player_name(username):
    """Public-facing name: never show an email address. 'player1@example.com' -> 'player1'."""
    name = str(username or "").split("@", 1)[0].strip()
    return name or "wanderer"
