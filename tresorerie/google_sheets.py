"""
Copie de la trésorerie vers Google Sheets, pour consultation.

Sens unique : application -> Google Sheets. À chaque synchronisation, les trois
onglets gérés sont entièrement réécrits depuis la base. Une modification faite
à la main dans ces onglets est donc écrasée ; les autres onglets sont ignorés.
"""
import logging
import threading
from datetime import date
from decimal import Decimal
from zoneinfo import ZoneInfo

import gspread
from django.conf import settings
from django.utils import timezone

from tresorerie.models import Caisse

logger = logging.getLogger(__name__)

ONGLET_RESUME = 'Résumé'
CAISSES = ['Grande Caisse', 'Petite Caisse']
FUSEAU = ZoneInfo('Indian/Antananarivo')
DELAI_MAX = 10  # secondes, par requête vers Google

FORMAT_ENTETE = {
    'textFormat': {'bold': True, 'foregroundColor': {'red': 1, 'green': 1, 'blue': 1}},
    'backgroundColor': {'red': 0.45, 'green': 0.50, 'blue': 0.93},
}
FORMAT_DATE = {'numberFormat': {'type': 'DATE', 'pattern': 'dd/mm/yyyy'}}
FORMAT_MONTANT = {'numberFormat': {'type': 'NUMBER', 'pattern': '#,##0 "Ar"'}}

_verrou = threading.Lock()


def est_configure():
    return bool(settings.GOOGLE_SHEETS_ID)


def _cellule(valeur):
    if isinstance(valeur, date):
        # Google Sheets compte les dates en jours depuis le 30/12/1899.
        jours = (valeur - date(1899, 12, 30)).days
        return {'userEnteredValue': {'numberValue': jours}, 'userEnteredFormat': FORMAT_DATE}
    if isinstance(valeur, Decimal):
        return {'userEnteredValue': {'numberValue': float(valeur)}, 'userEnteredFormat': FORMAT_MONTANT}
    # stringValue : un motif commençant par "=" reste du texte, pas une formule.
    return {'userEnteredValue': {'stringValue': valeur}}


def _entete(*titres):
    return [
        {'userEnteredValue': {'stringValue': titre}, 'userEnteredFormat': FORMAT_ENTETE}
        for titre in titres
    ]


def construire_onglets():
    """Retourne {nom de l'onglet: lignes de cellules} depuis la base."""
    operations = list(Caisse.objects.all())
    onglets = {ONGLET_RESUME: [_entete('Caisse', 'Entrées', 'Sorties', 'Solde')]}
    total_entrees = total_sorties = Decimal(0)

    for caisse in CAISSES:
        lignes = [op for op in operations if op.type_caisse == caisse]
        entrees = sum((op.somme for op in lignes if op.type_operation == 'Entrée'), Decimal(0))
        sorties = sum((op.somme for op in lignes if op.type_operation == 'Sortie'), Decimal(0))
        total_entrees += entrees
        total_sorties += sorties

        onglets[ONGLET_RESUME].append(
            [_cellule(v) for v in (caisse, entrees, sorties, entrees - sorties)]
        )
        onglets[caisse] = [_entete('Date', 'Type', 'Motif', 'Montant')] + [
            [_cellule(v) for v in (op.date, op.type_operation, op.motif, op.somme)]
            for op in lignes
        ]

    maintenant = timezone.now().astimezone(FUSEAU)
    onglets[ONGLET_RESUME] += [
        [_cellule(v) for v in
         ('Total', total_entrees, total_sorties, total_entrees - total_sorties)],
        [],
        [_cellule(f"Mis à jour le {maintenant:%d/%m/%Y à %H:%M}")],
    ]
    return onglets


def construire_requetes(onglets, ids_existants):
    """Prépare un lot unique : Google applique tout, ou rien."""
    requetes = []
    prochain_id = max(ids_existants.values(), default=0) + 1

    for position, (titre, lignes) in enumerate(onglets.items()):
        feuille_id = ids_existants.get(titre)
        if feuille_id is None:
            feuille_id = prochain_id
            prochain_id += 1
            requetes.append({'addSheet': {'properties': {
                'sheetId': feuille_id, 'title': titre, 'index': position,
            }}})

        nb_colonnes = len(lignes[0])
        requetes += [
            {'updateSheetProperties': {
                'properties': {'sheetId': feuille_id, 'gridProperties': {
                    'rowCount': max(len(lignes), 50),
                    'columnCount': 10,
                    'frozenRowCount': 1,
                }},
                'fields': 'gridProperties(rowCount,columnCount,frozenRowCount)',
            }},
            # Les cellules de la plage absentes de "rows" sont vidées.
            {'updateCells': {
                'range': {'sheetId': feuille_id},
                'rows': [{'values': ligne} for ligne in lignes],
                'fields': 'userEnteredValue,userEnteredFormat',
            }},
            {'updateDimensionProperties': {
                'range': {'sheetId': feuille_id, 'dimension': 'COLUMNS',
                          'startIndex': 0, 'endIndex': nb_colonnes},
                'properties': {'pixelSize': 180},
                'fields': 'pixelSize',
            }},
        ]
    return requetes


def synchroniser():
    """Réécrit les onglets Google Sheets. Lève une exception en cas d'échec."""
    with _verrou:
        client = gspread.service_account(filename=settings.GOOGLE_SHEETS_CREDENTIALS)
        client.set_timeout(DELAI_MAX)
        classeur = client.open_by_key(settings.GOOGLE_SHEETS_ID)
        ids_existants = {feuille.title: feuille.id for feuille in classeur.worksheets()}
        requetes = construire_requetes(construire_onglets(), ids_existants)
        classeur.batch_update({'requests': requetes})


def synchroniser_sans_bloquer():
    """
    Pour les vues : un problème côté Google ne doit jamais faire échouer la
    saisie, déjà enregistrée en base. Retourne False seulement en cas d'échec.
    """
    if not est_configure():
        return True
    try:
        synchroniser()
        return True
    except Exception:
        logger.exception('Échec de la synchronisation Google Sheets')
        return False
