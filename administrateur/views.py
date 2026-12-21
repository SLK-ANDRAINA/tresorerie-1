from django.shortcuts import render
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.utils import timezone

from tresorerie.decorators import role_required
from tresorerie.google_sheets import synchroniser_sans_bloquer
from tresorerie.ocr import TAILLE_MAX, ErreurOcr, extraire_operations
from tresorerie.journal import (
    enregistrer_journal,
    filtrer_journal,
    formater_ariary,
    valider_operation,
)
from tresorerie.models import Caisse
from tresorerie.statistiques import calcul_total, graphique_mensuel


@require_POST
@role_required('admin')
def ocr_photo(request):
    """Lit une photo de page manuscrite et renvoie les opérations proposées."""
    photo = request.FILES.get('photo')
    if not photo:
        return JsonResponse({'success': False, 'error': 'Aucune photo reçue.'}, status=400)
    if photo.size > TAILLE_MAX:
        return JsonResponse({'success': False, 'error': 'Photo trop lourde (max 5 Mo).'}, status=400)
    if not (photo.content_type or '').startswith('image/'):
        return JsonResponse({'success': False, 'error': 'Le fichier doit être une image.'}, status=400)
    try:
        operations, texte_brut = extraire_operations(photo, request.POST.get('date') or None)
    except ErreurOcr as erreur:
        return JsonResponse({'success': False, 'error': str(erreur)}, status=400)
    return JsonResponse({'success': True, 'operations': operations, 'texte': texte_brut})


def _totaux():
    total_grande_caisse = calcul_total('Grande Caisse')
    total_petite_caisse = calcul_total('Petite Caisse')
    return {
        'total_caisse': total_grande_caisse + total_petite_caisse,
        'total_grande_caisse': total_grande_caisse,
        'total_petite_caisse': total_petite_caisse,
    }


def _donnees_operation(caisse):
    return {
        'id': caisse.id,
        'type_caisse': caisse.type_caisse,
        'type_operation': caisse.type_operation,
        'date': caisse.date.strftime('%d/%m/%Y'),
        'date_iso': caisse.date.strftime('%Y-%m-%d'),
        'motif': caisse.motif,
        'somme': float(caisse.somme),
    }


@role_required('admin')
def admin_dashboard_view(request):
    """Dashboard admin avec totaux et opérations récentes."""
    totaux = _totaux()

    # Toutes les opérations sont envoyées : DataTables gère la pagination et la recherche.
    # Le manager par défaut exclut les opérations supprimées (soft delete).
    operations_grande = Caisse.objects.filter(type_caisse='Grande Caisse')
    operations_petite = Caisse.objects.filter(type_caisse='Petite Caisse')
    operations_recentes = Caisse.objects.all()[:5]
    operations_toutes = Caisse.objects.all()

    context = {
        **totaux,
        'operations_grande': operations_grande,
        'operations_petite': operations_petite,
        'operations_recentes': operations_recentes,
        'operations_toutes': operations_toutes,
        'graphique': graphique_mensuel(),
    }
    return render(request, 'admin/dashboard.html', context)


@role_required('admin')
def journal_view(request):
    """Page du journal des modifications et de la corbeille."""
    filtre_debut = (request.GET.get('debut') or '').strip()
    filtre_fin = (request.GET.get('fin') or '').strip()
    filtre_caisse = (request.GET.get('caisse') or '').strip()
    entrees = filtrer_journal(filtre_debut, filtre_fin, filtre_caisse)
    operations_supprimees = Caisse.all_objects.filter(supprime=True)
    return render(request, 'admin/journal.html', {
        'entrees_journal': entrees,
        'operations_supprimees': operations_supprimees,
        'filtre_debut': filtre_debut,
        'filtre_fin': filtre_fin,
        'filtre_caisse': filtre_caisse,
    })


@require_POST
@role_required('admin')
def ajouter_caisse(request):
    """Vue AJAX pour ajouter une opération de caisse."""
    try:
        donnees, erreur = valider_operation(
            request.POST.get("type_caisse"),
            request.POST.get("type"),
            request.POST.get("date"),
            request.POST.get("motif"),
            request.POST.get("montant"),
        )
        if erreur:
            return JsonResponse({'success': False, 'error': erreur}, status=400)

        caisse = Caisse.objects.create(**donnees)
        enregistrer_journal(caisse, 'creation', request.user, 'Opération créée.')

        return JsonResponse({
            'success': True,
            'message': 'Opération ajoutée avec succès.',
            'data': _donnees_operation(caisse),
            'totaux': _totaux(),
            'google_sheets_ok': synchroniser_sans_bloquer(),
        })

    except Exception as e:
        return JsonResponse({
            'success': False,
            'error': f'Une erreur est survenue : {str(e)}'
        }, status=500)


@require_POST
@role_required('admin')
def modifier_caisse(request):
    """Vue AJAX pour modifier une opération existante."""
    try:
        operation_id = request.POST.get("id")
        if not operation_id:
            return JsonResponse({'success': False, 'error': 'Opération introuvable.'}, status=400)

        try:
            caisse = Caisse.objects.get(pk=operation_id)
        except (Caisse.DoesNotExist, ValueError):
            return JsonResponse({'success': False, 'error': 'Opération introuvable.'}, status=404)

        donnees, erreur = valider_operation(
            request.POST.get("type_caisse"),
            request.POST.get("type"),
            request.POST.get("date"),
            request.POST.get("motif"),
            request.POST.get("montant"),
        )
        if erreur:
            return JsonResponse({'success': False, 'error': erreur}, status=400)

        changements = []
        if caisse.type_caisse != donnees['type_caisse']:
            changements.append(f"Type de caisse : {caisse.type_caisse} → {donnees['type_caisse']}")
        if caisse.type_operation != donnees['type_operation']:
            changements.append(f"Type d'opération : {caisse.type_operation} → {donnees['type_operation']}")
        if caisse.date != donnees['date']:
            changements.append(
                f"Date : {caisse.date.strftime('%d/%m/%Y')} → {donnees['date'].strftime('%d/%m/%Y')}"
            )
        if caisse.motif != donnees['motif']:
            changements.append(f"Motif : « {caisse.motif} » → « {donnees['motif']} »")
        if float(caisse.somme) != float(donnees['somme']):
            changements.append(
                f"Montant : {formater_ariary(caisse.somme)} → {formater_ariary(donnees['somme'])}"
            )

        if not changements:
            return JsonResponse({
                'success': True,
                'message': 'Aucune modification.',
                'data': _donnees_operation(caisse),
                'aucune_modification': True,
            })

        for champ, valeur in donnees.items():
            setattr(caisse, champ, valeur)
        caisse.modifie_le = timezone.now()
        if request.user.is_authenticated:
            caisse.modifie_par = request.user
        caisse.save()

        enregistrer_journal(
            caisse, 'modification', request.user, ' ; '.join(changements)
        )

        return JsonResponse({
            'success': True,
            'message': 'Opération modifiée avec succès.',
            'data': _donnees_operation(caisse),
            'totaux': _totaux(),
            'google_sheets_ok': synchroniser_sans_bloquer(),
        })

    except Exception as e:
        return JsonResponse({
            'success': False,
            'error': f'Une erreur est survenue : {str(e)}'
        }, status=500)


@require_POST
@role_required('admin')
def supprimer_caisse(request):
    """Vue AJAX pour supprimer une opération (suppression douce)."""
    try:
        operation_id = request.POST.get("id")
        if not operation_id:
            return JsonResponse({'success': False, 'error': 'Opération introuvable.'}, status=400)

        try:
            caisse = Caisse.objects.get(pk=operation_id)
        except (Caisse.DoesNotExist, ValueError):
            return JsonResponse({'success': False, 'error': 'Opération introuvable.'}, status=404)

        caisse.marquer_supprime(request.user)
        enregistrer_journal(
            caisse, 'suppression', request.user,
            'Opération supprimée (récupérable dans la corbeille).'
        )

        return JsonResponse({
            'success': True,
            'message': 'Opération supprimée avec succès.',
            'id': caisse.id,
            'totaux': _totaux(),
            'google_sheets_ok': synchroniser_sans_bloquer(),
        })

    except Exception as e:
        return JsonResponse({
            'success': False,
            'error': f'Une erreur est survenue : {str(e)}'
        }, status=500)


@require_POST
@role_required('admin')
def restaurer_caisse(request):
    """Vue AJAX pour restaurer une opération supprimée."""
    try:
        operation_id = request.POST.get("id")
        if not operation_id:
            return JsonResponse({'success': False, 'error': 'Opération introuvable.'}, status=400)

        try:
            caisse = Caisse.all_objects.get(pk=operation_id, supprime=True)
        except (Caisse.DoesNotExist, ValueError):
            return JsonResponse({'success': False, 'error': 'Opération introuvable.'}, status=404)

        caisse.restaurer(request.user)
        enregistrer_journal(
            caisse, 'restauration', request.user, 'Opération restaurée depuis la corbeille.'
        )

        return JsonResponse({
            'success': True,
            'message': 'Opération restaurée avec succès.',
            'id': caisse.id,
            'totaux': _totaux(),
            'google_sheets_ok': synchroniser_sans_bloquer(),
        })

    except Exception as e:
        return JsonResponse({
            'success': False,
            'error': f'Une erreur est survenue : {str(e)}'
        }, status=500)
