from django import template

register = template.Library()


@register.filter
def ar(value):
    """Formate un montant en ariary : 1250000 -> '1 250 000 Ar'."""
    try:
        nombre = int(round(float(value)))
    except (TypeError, ValueError):
        return value
    return f"{nombre:,}".replace(",", " ") + " Ar"
