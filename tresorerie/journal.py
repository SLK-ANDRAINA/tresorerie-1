"""Helpers pour le journal des opérations et la validation des champs."""
from datetime import datetime

from django.db.models import Q
from django.utils.dateparse import parse_date

from tresorerie.models import Caisse, JournalOperation


def utilisateur_valide(utilisateur):
    """Retourne l'utilisateur s'il est connecté, sinon None."""
    if utilisateur is not None and getattr(utilisateur, 'is_authenticated', False):
        return utilisateur
    return None


def enregistrer_journal(operation, action, utilisateur=None, details=''):
    """Ajoute une entrée au journal avec un instantané de l'opération."""
    return JournalOperation.objects.create(
        operation=operation,
        action=action,
        utilisateur=utilisateur_valide(utilisateur),
        details=details,
        type_caisse=operation.type_caisse,
        type_operation=operation.type_operation,
        date=operation.date,
        motif=operation.motif,
        somme=operation.somme,
    )


def _date_valide(texte):
    try:
        return parse_date(texte or '')
    except ValueError:
        return None


def filtrer_journal(debut='', fin='', caisse='', recherche='', limite=500):
    """Retourne les entrées du journal filtrées par date, caisse et texte libre."""
    entrees = JournalOperation.objects.select_related('utilisateur')
    date_debut = _date_valide(debut)
    if date_debut:
        entrees = entrees.filter(date__gte=date_debut)
    date_fin = _date_valide(fin)
    if date_fin:
        entrees = entrees.filter(date__lte=date_fin)
    if caisse in dict(Caisse.TYPE_CAISSE_CHOICES):
        entrees = entrees.filter(type_caisse=caisse)
    recherche = (recherche or '').strip()
    if recherche:
        entrees = entrees.filter(
            Q(motif__icontains=recherche)
            | Q(details__icontains=recherche)
            | Q(type_caisse__icontains=recherche)
            | Q(type_operation__icontains=recherche)
        )
    return entrees[:limite]


def formater_ariary(valeur):
    return f"{int(round(float(valeur))):,}".replace(",", " ") + " Ar"


def valider_operation(type_caisse, type_operation, date, motif, montant):
    """Valide les champs d'une opération.

    Retourne (donnees, erreur). donnees est un dict si erreur est None.
    """
    if not all([type_caisse, type_operation, date, motif, montant]):
        return None, 'Tous les champs sont requis.'

    if type_caisse not in ['Grande Caisse', 'Petite Caisse']:
        return None, 'Type de caisse invalide.'

    if type_operation not in ['Entrée', 'Sortie']:
        return None, "Type d'opération invalide."

    try:
        montant_float = float(montant)
    except (TypeError, ValueError):
        return None, 'Le montant doit être un nombre valide.'

    if montant_float <= 0:
        return None, 'Le montant doit être supérieur à zéro.'

    try:
        date_obj = datetime.strptime(date, '%Y-%m-%d').date()
    except (TypeError, ValueError):
        return None, 'Format de date invalide.'

    motif = str(motif).strip()
    if not motif:
        return None, 'Le motif est requis.'

    return {
        'type_caisse': type_caisse,
        'type_operation': type_operation,
        'date': date_obj,
        'motif': motif,
        'somme': montant_float,
    }, None
