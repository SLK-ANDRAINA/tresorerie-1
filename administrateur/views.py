from django.shortcuts import render
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.utils import timezone

from tresorerie.decorators import role_required
from tresorerie.journal import (
    enregistrer_journal,
    formater_ariary,
    valider_operation,
)
from tresorerie.models import Caisse, JournalOperation
from tresorerie.statistiques import calcul_total, graphique_mensuel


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
from tresorerie.google_sheets import synchroniser_sans_bloquer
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
    entrees = JournalOperation.objects.select_related('utilisateur')[:500]
    operations_supprimees = Caisse.all_objects.filter(supprime=True)
    return render(request, 'admin/journal.html', {
        'entrees_journal': entrees,
        'operations_supprimees': operations_supprimees,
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
            montant_float = float(montant)
            if montant_float <= 0:
                return JsonResponse({
                    'success': False,
                    'error': 'Le montant doit être supérieur à zéro.'
                }, status=400)
        except ValueError:
            return JsonResponse({
                'success': False,
                'error': 'Le montant doit être un nombre valide.'
            }, status=400)

        # Validation de la date
        try:
            date_obj = datetime.strptime(date, '%Y-%m-%d').date()
        except ValueError:
            return JsonResponse({
                'success': False,
                'error': 'Format de date invalide.'
            }, status=400)

        # ===== Création de l'opération =====
        caisse = Caisse.objects.create(
            type_caisse=type_caisse,
            type_operation=type_operation,
            date=date_obj,
            motif=motif,
            somme=montant_float,
        )

        google_sheets_ok = synchroniser_sans_bloquer()

        # ===== Recalcul des totaux =====
        total_grande_caisse = calcul_total('Grande Caisse')
        total_petite_caisse = calcul_total('Petite Caisse')
        total_caisse = total_grande_caisse + total_petite_caisse

        return JsonResponse({
            'success': True,
            'message': 'Opération restaurée avec succès.',
            'id': caisse.id,
            'totaux': _totaux(),
            'message': 'Opération ajoutée avec succès.',
            'google_sheets_ok': google_sheets_ok,
            'data': {
                'id': caisse.id,
                'type_caisse': caisse.type_caisse,
                'type_operation': caisse.type_operation,
                'date': caisse.date.strftime('%d/%m/%Y'),
                'motif': caisse.motif,
                'somme': float(caisse.somme),
            },
            'totaux': {
                'total_caisse': total_caisse,
                'total_grande_caisse': total_grande_caisse,
                'total_petite_caisse': total_petite_caisse,
            }
        })

    except Exception as e:
        return JsonResponse({
            'success': False,
            'error': f'Une erreur est survenue : {str(e)}'
        }, status=500)
