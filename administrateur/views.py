from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST
from django.utils import timezone

from tresorerie.decorators import role_required
from tresorerie.google_sheets import est_configure, synchroniser, synchroniser_sans_bloquer
from tresorerie.ocr import TAILLE_MAX, ErreurOcr, extraire_operations
from tresorerie.journal import (
    enregistrer_journal,
    filtrer_journal,
    formater_ariary,
    valider_operation,
)
from tresorerie.models import Caisse, CustomUser
from tresorerie.statistiques import calcul_total, graphique_mensuel, rapport_mensuel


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
        'google_sheets_configure': est_configure(),
    }
    return render(request, 'admin/dashboard.html', context)


@role_required('admin')
def journal_view(request):
    """Page du journal des modifications et de la corbeille."""
    filtre_debut = (request.GET.get('debut') or '').strip()
    filtre_fin = (request.GET.get('fin') or '').strip()
    filtre_caisse = (request.GET.get('caisse') or '').strip()
    filtre_recherche = (request.GET.get('q') or '').strip()
    entrees = filtrer_journal(filtre_debut, filtre_fin, filtre_caisse, filtre_recherche)
    operations_supprimees = Caisse.all_objects.filter(supprime=True)
    return render(request, 'admin/journal.html', {
        'entrees_journal': entrees,
        'operations_supprimees': operations_supprimees,
        'filtre_debut': filtre_debut,
        'filtre_fin': filtre_fin,
        'filtre_caisse': filtre_caisse,
        'filtre_recherche': filtre_recherche,
    })


@login_required
def rapport_mensuel_view(request):
    """Rapport d'un mois : totaux par caisse et liste des opérations."""
    mois = (request.GET.get('mois') or '').strip()
    rapport = rapport_mensuel(mois)
    return render(request, 'admin/rapport_mensuel.html', {
        'rapport': rapport,
        'mois_selectionne': rapport['mois'],
    })


def _utilisateur_depuis_post(request):
    try:
        return CustomUser.objects.get(pk=request.POST.get('id'))
    except (CustomUser.DoesNotExist, ValueError, TypeError):
        return None


@role_required('admin')
def utilisateurs_view(request):
    """Gestion des comptes : création, modification, activation, mot de passe."""
    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'creer':
            prenom = (request.POST.get('prenom') or '').strip()
            nom = (request.POST.get('nom') or '').strip()
            email = (request.POST.get('email') or '').strip().lower()
            mdp = request.POST.get('mdp') or ''
            mdp2 = request.POST.get('mdp2') or ''
            if not all([prenom, nom, email, mdp]):
                messages.error(request, 'Tous les champs sont requis.')
            elif mdp != mdp2:
                messages.error(request, 'Les mots de passe ne correspondent pas.')
            elif len(mdp) < 6:
                messages.error(request, 'Le mot de passe doit contenir au moins 6 caractères.')
            elif CustomUser.objects.filter(email__iexact=email).exists():
                messages.error(request, 'Cet email est déjà utilisé.')
            else:
                CustomUser.objects.create_user(
                    email=email, password=mdp, first_name=prenom, last_name=nom)
                messages.success(request, f'Compte créé pour {prenom} {nom}.')

        elif action == 'modifier':
            utilisateur = _utilisateur_depuis_post(request)
            prenom = (request.POST.get('prenom') or '').strip()
            nom = (request.POST.get('nom') or '').strip()
            email = (request.POST.get('email') or '').strip().lower()
            if utilisateur is None:
                messages.error(request, 'Utilisateur introuvable.')
            elif not all([prenom, nom, email]):
                messages.error(request, 'Tous les champs sont requis.')
            elif CustomUser.objects.filter(email__iexact=email).exclude(pk=utilisateur.pk).exists():
                messages.error(request, 'Cet email est déjà utilisé.')
            else:
                utilisateur.first_name = prenom
                utilisateur.last_name = nom
                utilisateur.email = email
                utilisateur.username = email
                utilisateur.save(update_fields=['first_name', 'last_name', 'email', 'username'])
                messages.success(request, 'Informations mises à jour.')

        elif action == 'mot_de_passe':
            utilisateur = _utilisateur_depuis_post(request)
            mdp = request.POST.get('mdp') or ''
            mdp2 = request.POST.get('mdp2') or ''
            if utilisateur is None:
                messages.error(request, 'Utilisateur introuvable.')
            elif len(mdp) < 6:
                messages.error(request, 'Le mot de passe doit contenir au moins 6 caractères.')
            elif mdp != mdp2:
                messages.error(request, 'Les mots de passe ne correspondent pas.')
            else:
                utilisateur.set_password(mdp)
                utilisateur.save(update_fields=['password'])
                if utilisateur == request.user:
                    update_session_auth_hash(request, utilisateur)
                messages.success(request, 'Mot de passe changé.')

        elif action == 'basculer':
            utilisateur = _utilisateur_depuis_post(request)
            if utilisateur is None:
                messages.error(request, 'Utilisateur introuvable.')
            elif utilisateur == request.user:
                messages.error(request, 'Vous ne pouvez pas désactiver votre propre compte.')
            else:
                utilisateur.is_active = not utilisateur.is_active
                utilisateur.save(update_fields=['is_active'])
                etat = 'activé' if utilisateur.is_active else 'désactivé'
                messages.success(request, f'Compte {etat} : {utilisateur.email}.')

        else:
            messages.error(request, 'Action inconnue.')
        return redirect('gestion_utilisateurs')

    utilisateurs = CustomUser.objects.order_by(
        '-is_superuser', 'last_name', 'first_name', 'email')
    return render(request, 'admin/utilisateurs.html', {'utilisateurs': utilisateurs})


@require_POST
@role_required('admin')
def synchroniser_google_sheets_view(request):
    """Bouton « Synchroniser Google Sheets » du tableau de bord admin."""
    if not est_configure():
        messages.error(request, 'Google Sheets n\'est pas configuré (GOOGLE_SHEETS_ID vide).')
    else:
        try:
            synchroniser()
            messages.success(request, 'Google Sheets est à jour.')
        except Exception as erreur:
            messages.error(request,
                           f'Échec de la synchronisation Google Sheets : {type(erreur).__name__}')
    return redirect('admin_dashboard')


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
