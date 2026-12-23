from datetime import date
from decimal import Decimal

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


def _mois_valide(mois):
    """Retourne le premier jour du mois 'AAAA-MM', sinon le mois en cours."""
    try:
        annee, numero = (int(morceau) for morceau in (mois or '').split('-'))
        return date(annee, numero, 1)
    except (TypeError, ValueError):
        aujourd_hui = date.today()
        return date(aujourd_hui.year, aujourd_hui.month, 1)


def _mois_suivant(d):
    if d.month == 12:
        return date(d.year + 1, 1, 1)
    return date(d.year, d.month + 1, 1)


def rapport_mensuel(mois=''):
    """Bilan d'un mois : entrées, sorties et solde par caisse, et ses opérations."""
    debut = _mois_valide(mois)
    fin = _mois_suivant(debut)
    operations = Caisse.objects.filter(date__gte=debut, date__lt=fin)

    caisses = []
    total_entrees = total_sorties = Decimal(0)
    for type_caisse in ('Grande Caisse', 'Petite Caisse'):
        lignes = operations.filter(type_caisse=type_caisse)
        entrees = lignes.filter(type_operation='Entrée').aggregate(
            total=Sum('somme'))['total'] or Decimal(0)
        sorties = lignes.filter(type_operation='Sortie').aggregate(
            total=Sum('somme'))['total'] or Decimal(0)
        total_entrees += entrees
        total_sorties += sorties
        caisses.append({
            'type_caisse': type_caisse,
            'entrees': entrees,
            'sorties': sorties,
            'solde': entrees - sorties,
        })

    return {
        'debut': debut,
        'fin': fin,
        'mois': debut.strftime('%Y-%m'),
        'libelle': date_format(debut, 'F Y').capitalize(),
        'operations': operations,
        'caisses': caisses,
        'total_entrees': total_entrees,
        'total_sorties': total_sorties,
        'total_solde': total_entrees - total_sorties,
    }
