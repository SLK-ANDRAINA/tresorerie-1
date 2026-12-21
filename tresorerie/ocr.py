"""Lecture d'une photo de page manuscrite avec OCR.space (moteur 3).

Le texte reconnu est transformé en propositions d'opérations. Rien n'est
enregistré automatiquement : l'utilisateur vérifie et corrige chaque ligne
avant de valider.
"""
import re
from datetime import date, datetime

import requests
from django.conf import settings
from django.utils import timezone

URL_OCR = 'https://api.ocr.space/parse/image'
DELAI_MAX = 40  # secondes
TAILLE_MAX = 5 * 1024 * 1024  # 5 Mo

MOTIF_DATE = re.compile(r'\b(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2,4})\b')
MOTIF_MONTANT = re.compile(
    r'(?<![\d.,])(?P<entier>\d{1,3}(?:[ .]\d{3})+|\d+)'
    r'(?:,(?P<decimal>\d{1,2}))?'
    r'(?:\s*(?:ar|ariary|mga)\b)?',
    re.IGNORECASE,
)
MOTIF_TOTAL = re.compile(r'^\s*(total|solde|report|caisse)\b', re.IGNORECASE)
MOTS_SORTIE = (
    'sortie', 'dépense', 'depense', 'achat', 'payé', 'paye', 'facture',
    'frais', 'donné', 'donne', 'verse', 'versé', 'rembours', 'charge',
)
MOTS_ENTREE = (
    'entrée', 'entree', 'recette', 'offrande', 'don', 'cotisation',
    'reçu', 'recu', 'collecte', 'vente', 'apport',
)


class ErreurOcr(Exception):
    """Erreur lisible, affichée telle quelle dans l'interface."""


def est_configure():
    return bool(getattr(settings, 'OCR_SPACE_API_KEY', ''))


def lire_texte(fichier):
    """Envoie la photo à OCR.space (moteur 3, français) et retourne le texte."""
    if not est_configure():
        raise ErreurOcr("OCR non configuré : ajoutez OCR_SPACE_API_KEY dans tresorerie/settings.py.")
    fichier.seek(0)
    contenu = fichier.read()
    if len(contenu) > TAILLE_MAX:
        raise ErreurOcr('Photo trop lourde (max 5 Mo).')
    try:
        reponse = requests.post(
            URL_OCR,
            data={
                'apikey': settings.OCR_SPACE_API_KEY,
                'OCREngine': '3',
                'language': 'fre',
                'isOverlayRequired': 'false',
                'scale': 'true',
                'detectOrientation': 'true',
            },
            files={'file': (getattr(fichier, 'name', 'page.jpg') or 'page.jpg', contenu)},
            timeout=DELAI_MAX,
        )
        reponse.raise_for_status()
        donnees = reponse.json()
    except requests.RequestException:
        raise ErreurOcr('OCR.space est injoignable. Vérifiez la connexion Internet.')
    except ValueError:
        raise ErreurOcr('Réponse illisible de OCR.space.')

    if donnees.get('IsErroredOnProcessing') or donnees.get('OCRExitCode') not in (None, 1):
        message = donnees.get('ErrorMessage') or 'Erreur OCR.space.'
        if isinstance(message, list):
            message = ' '.join(str(m) for m in message)
        raise ErreurOcr(f'OCR.space a refusé la photo : {message}')
    resultats = donnees.get('ParsedResults') or []
    return '\n'.join(r.get('ParsedText', '') for r in resultats)


def _date_ligne(ligne):
    """Retourne (date, ligne sans la date) ou (None, ligne)."""
    for match in MOTIF_DATE.finditer(ligne):
        jour, mois, annee = (int(g) for g in match.groups())
        if annee < 100:
            annee += 2000
        try:
            trouvee = date(annee, mois, jour)
        except ValueError:
            continue
        return trouvee, (ligne[:match.start()] + ' ' + ligne[match.end():])
    return None, ligne


def _montant_ligne(ligne):
    """Retourne (montant, match) ; préfère un nombre d'au moins 100 Ar."""
    candidats = []
    for match in MOTIF_MONTANT.finditer(ligne):
        entier = re.sub(r'[ .]', '', match.group('entier'))
        try:
            valeur = float(entier + ('.' + match.group('decimal') if match.group('decimal') else ''))
        except ValueError:
            continue
        if valeur > 0:
            candidats.append((valeur, match))
    if not candidats:
        return None, None
    for valeur, match in reversed(candidats):
        if valeur >= 100:
            return valeur, match
    return candidats[-1]


def _type_ligne(ligne):
    bas = ligne.lower()
    if any(mot in bas for mot in MOTS_SORTIE):
        return 'Sortie'
    if any(mot in bas for mot in MOTS_ENTREE):
        return 'Entrée'
    return 'Entrée'


def _nettoyer_motif(texte):
    texte = re.sub(r'^\s*(entrée|entree|sortie|dépense|depense)\s*[:\-–—|]?\s*', '', texte, flags=re.IGNORECASE)
    texte = re.sub(r'\b(ariary|mga|ar)\b', ' ', texte, flags=re.IGNORECASE)
    texte = re.sub(r'^[\s:;\-–—|.,]+|[\s:;\-–—|.,]+$', '', texte)
    return re.sub(r'\s{2,}', ' ', texte)


def analyser_texte(texte, date_defaut=None):
    """Transforme le texte OCR en liste d'opérations proposées."""
    if date_defaut is None:
        date_defaut = timezone.localdate()
    elif isinstance(date_defaut, str):
        try:
            date_defaut = datetime.strptime(date_defaut, '%Y-%m-%d').date()
        except ValueError:
            date_defaut = timezone.localdate()
    elif isinstance(date_defaut, datetime):
        date_defaut = date_defaut.date()

    caisse = 'Petite Caisse' if 'petite caisse' in texte.lower() else 'Grande Caisse'
    operations = []
    for brute in texte.splitlines():
        ligne = brute.strip()
        if not ligne or MOTIF_TOTAL.match(ligne):
            continue
        date_ligne, reste = _date_ligne(ligne)
        montant, match_montant = _montant_ligne(reste)
        if montant is None or not match_montant:
            continue
        texte_motif = reste[:match_montant.start()] + ' ' + reste[match_montant.end():]
        motif = _nettoyer_motif(texte_motif) or ligne
        if len(motif) < 2:
            motif = ligne
        operations.append({
            'type_caisse': caisse,
            'type': _type_ligne(ligne),
            'date': (date_ligne or date_defaut).isoformat(),
            'motif': motif,
            'montant': montant,
            'ligne': ligne,
        })
    return operations


def extraire_operations(fichier, date_defaut=None):
    """Retourne (opérations proposées, texte brut lu par OCR.space)."""
    texte = lire_texte(fichier)
    return analyser_texte(texte, date_defaut), texte
