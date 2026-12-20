from datetime import date

from django.db.models import Sum
from django.utils.formats import date_format

from tresorerie.models import Caisse


def calcul_total(type_caisse):
    """Calcule le total (entrées - sorties) pour une caisse donnée."""
    entrees = Caisse.objects.filter(
        type_caisse=type_caisse,
        type_operation='Entrée'
    ).aggregate(total=Sum('somme'))['total'] or 0

    sorties = Caisse.objects.filter(
        type_caisse=type_caisse,
        type_operation='Sortie'
    ).aggregate(total=Sum('somme'))['total'] or 0

    return float(entrees - sorties)


def _decaler_mois(d, nb_mois):
    """Retourne le premier jour du mois décalé de nb_mois (vers le passé)."""
    mois = d.month - nb_mois
    annee = d.year + (mois - 1) // 12
    mois = (mois - 1) % 12 + 1
    return date(annee, mois, 1)


def graphique_mensuel(nb_mois=6):
    """Retourne les totaux d'entrées et de sorties des derniers mois.

    Chaque élément contient : label, entrees, sorties, h_entrees, h_sorties
    (hauteurs en pourcentage pour l'affichage en barres).
    """
    aujourd_hui = date.today()
    debut_mois_courant = date(aujourd_hui.year, aujourd_hui.month, 1)

    mois = []
    for i in range(nb_mois - 1, -1, -1):
        debut = _decaler_mois(debut_mois_courant, i)
        fin = _decaler_mois(debut_mois_courant, i - 1)
        entrees = Caisse.objects.filter(
            date__gte=debut, date__lt=fin, type_operation='Entrée'
        ).aggregate(total=Sum('somme'))['total'] or 0
        sorties = Caisse.objects.filter(
            date__gte=debut, date__lt=fin, type_operation='Sortie'
        ).aggregate(total=Sum('somme'))['total'] or 0
        mois.append({
            'label': date_format(debut, 'M Y').capitalize(),
            'entrees': float(entrees),
            'sorties': float(sorties),
        })

    maximum = max(
        [max(m['entrees'], m['sorties']) for m in mois] or [0]
    )
    for m in mois:
        if maximum > 0:
            m['h_entrees'] = max(4, round(m['entrees'] / maximum * 100)) if m['entrees'] else 0
            m['h_sorties'] = max(4, round(m['sorties'] / maximum * 100)) if m['sorties'] else 0
        else:
            m['h_entrees'] = 0
            m['h_sorties'] = 0

    return mois
