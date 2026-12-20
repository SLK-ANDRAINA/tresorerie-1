"""
Commande de création de données de test pour la trésorerie.

Usage :
    python manage.py seed_donnees
    python manage.py seed_donnees --reset   (efface les opérations existantes)

Crée 120 opérations réparties sur les deux caisses et un compte utilisateur
simple (utilisateur@test.com / Utilisateur2026) pour tester le tableau de bord
en lecture seule, la pagination et la recherche.
"""
import random
from datetime import date, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand

from tresorerie.models import Caisse, CustomUser

MOTIFS_ENTREE_GRANDE = [
    "Dîme du dimanche",
    "Offrande du culte",
    "Don spécial construction",
    "Collecte action de grâce",
    "Offrande de fin d'année",
    "Don d'un membre",
    "Collecte pour la mission",
    "Offrande de Noël",
]

MOTIFS_SORTIE_GRANDE = [
    "Achat fournitures bureau",
    "Réparation toiture église",
    "Aide sociale familles",
    "Carburant déplacement",
    "Facture électricité",
    "Soutien pasteur",
    "Achat sonorisation",
    "Location salle de réunion",
]

MOTIFS_ENTREE_PETITE = [
    "Offrande du mercredi",
    "Vente de cantiques",
    "Petite collecte jeunesse",
    "Remboursement avance",
    "Offrande de l'école du sabbat",
    "Vente de gâteaux",
]

MOTIFS_SORTIE_PETITE = [
    "Achat craie et papeterie",
    "Transport évangélisation",
    "Collation réunion",
    "Achat produits entretien",
    "Achat carburant moto",
    "Aide à un visiteur",
]


class Command(BaseCommand):
    help = "Crée des données de test (opérations de caisse et compte utilisateur simple)."

    def add_arguments(self, parser):
        parser.add_argument(
            '--reset',
            action='store_true',
            help="Supprime toutes les opérations de caisse avant de créer les données de test.",
        )

    def handle(self, *args, **options):
        if options['reset']:
            supprimees, _ = Caisse.all_objects.all().hard_delete()
            self.stdout.write(self.style.WARNING(
                f"{supprimees} opération(s) existante(s) supprimée(s)."
            ))
        elif Caisse.objects.exists():
            self.stdout.write(self.style.WARNING(
                "Des opérations existent déjà. Utilisez --reset pour les remplacer."
            ))
            return

        random.seed(42)
        aujourd_hui = date.today()
        operations = []

        def ajouter_operations(nombre, type_caisse, motifs_entree, motifs_sortie,
                               min_unites, max_unites, pas):
            for _ in range(nombre):
                type_operation = random.choice(['Entrée', 'Entrée', 'Sortie'])
                if type_operation == 'Entrée':
                    motif = random.choice(motifs_entree)
                    somme = random.randint(min_unites, max_unites) * pas
                else:
                    motif = random.choice(motifs_sortie)
                    somme = random.randint(max(1, min_unites // 2), max(2, max_unites // 3)) * pas
                operations.append(Caisse(
                    type_caisse=type_caisse,
                    type_operation=type_operation,
                    date=aujourd_hui - timedelta(days=random.randint(0, 120)),
                    motif=motif,
                    somme=Decimal(somme),
                ))

        # 70 opérations pour la Grande Caisse
        ajouter_operations(
            70, 'Grande Caisse',
            MOTIFS_ENTREE_GRANDE, MOTIFS_SORTIE_GRANDE,
            min_unites=20, max_unites=250, pas=5000,
        )

        # 50 opérations pour la Petite Caisse
        ajouter_operations(
            50, 'Petite Caisse',
            MOTIFS_ENTREE_PETITE, MOTIFS_SORTIE_PETITE,
            min_unites=4, max_unites=40, pas=2500,
        )

        Caisse.objects.bulk_create(operations)

        # Compte utilisateur simple pour tester la vue lecture seule
        if not CustomUser.objects.filter(email='utilisateur@test.com').exists():
            CustomUser.objects.create_user(
                email='utilisateur@test.com',
                password='Utilisateur2026',
            )
            self.stdout.write(self.style.SUCCESS(
                "Compte utilisateur simple créé : utilisateur@test.com / Utilisateur2026"
            ))

        self.stdout.write(self.style.SUCCESS(
            f"{len(operations)} opérations de caisse créées avec succès."
        ))
