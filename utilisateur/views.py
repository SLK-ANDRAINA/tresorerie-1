from django.shortcuts import render
from tresorerie.decorators import role_required
from tresorerie.models import Caisse
from tresorerie.statistiques import calcul_total, graphique_mensuel


@role_required('utilisateur')
def user_dashboard_view(request):
    """
    Dashboard utilisateur en lecture seule.
    Affiche les totaux et les opérations, mais ne permet pas d'en ajouter.
    """
    total_grande_caisse = calcul_total('Grande Caisse')
    total_petite_caisse = calcul_total('Petite Caisse')
    total_caisse = total_grande_caisse + total_petite_caisse

    # Toutes les opérations sont envoyées : DataTables gère la pagination et la recherche
    operations_grande = Caisse.objects.filter(type_caisse='Grande Caisse')
    operations_petite = Caisse.objects.filter(type_caisse='Petite Caisse')
    operations_recentes = Caisse.objects.all()[:5]
    operations_toutes = Caisse.objects.all()

    context = {
        'total_caisse': total_caisse,
        'total_grande_caisse': total_grande_caisse,
        'total_petite_caisse': total_petite_caisse,
        'operations_grande': operations_grande,
        'operations_petite': operations_petite,
        'operations_recentes': operations_recentes,
        'operations_toutes': operations_toutes,
        'graphique': graphique_mensuel(),
    }
    return render(request, 'utilisateur/dashboard.html', context)