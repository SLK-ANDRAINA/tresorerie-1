from django.conf import settings
from django.db import models
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.utils import timezone


# ===================================================================
# MANAGER FOR CUSTOM USER
# ===================================================================
class CustomUserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError('The Email must be set')
        email = self.normalize_email(email)
        extra_fields.pop('username', None)
        user = self.model(email=email, username=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)

        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superuser must have is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Superuser must have is_superuser=True.')

        return self.create_user(email, password, **extra_fields)


# ===================================================================
# CUSTOM USER MODEL
# ===================================================================
class CustomUser(AbstractUser):
    email = models.EmailField(unique=True)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []

    objects = CustomUserManager()

    def __str__(self):
        return self.email


# ===================================================================
# GESTION DE LA SUPPRESSION DOUCE (SOFT DELETE)
# ===================================================================
class CaisseQuerySet(models.QuerySet):
    def delete(self):
        """Suppression douce : marque les opérations comme supprimées."""
        total = 0
        for operation in self:
            operation.delete()
            total += 1
        return total, {'tresorerie.Caisse': total}

    def hard_delete(self):
        """Suppression réelle, réservée aux commandes techniques (seed)."""
        return super().delete()


class CaisseManager(models.Manager.from_queryset(CaisseQuerySet)):
    """Manager par défaut : ne renvoie que les opérations non supprimées."""
    def get_queryset(self):
        return super().get_queryset().filter(supprime=False)


class CaisseAllManager(models.Manager.from_queryset(CaisseQuerySet)):
    """Manager complet : inclut aussi les opérations supprimées (corbeille)."""
    pass


# ===================================================================
# CAISSE MODEL
# ===================================================================
class Caisse(models.Model):
    TYPE_CAISSE_CHOICES = [
        ('Grande Caisse', 'Grande Caisse'),
        ('Petite Caisse', 'Petite Caisse'),
    ]

    TYPE_OPERATION_CHOICES = [
        ('Entrée', 'Entrée'),
        ('Sortie', 'Sortie'),
    ]

    type_caisse = models.CharField(max_length=20, choices=TYPE_CAISSE_CHOICES)
    type_operation = models.CharField(max_length=10, choices=TYPE_OPERATION_CHOICES)
    date = models.DateField()
    motif = models.TextField()
    somme = models.DecimalField(max_digits=12, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    # Suppression douce (soft delete)
    supprime = models.BooleanField(default=False, db_index=True)
    supprime_le = models.DateTimeField(null=True, blank=True)
    supprime_par = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='operations_supprimees',
    )

    # Dernière modification
    modifie_le = models.DateTimeField(null=True, blank=True)
    modifie_par = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='operations_modifiees',
    )

    objects = CaisseManager()
    all_objects = CaisseAllManager()

    class Meta:
        ordering = ['-date', '-created_at']

    def __str__(self):
        return f"{self.type_caisse} - {self.type_operation} - {self.somme} Ar"

    def marquer_supprime(self, utilisateur=None):
        """Marque l'opération comme supprimée (elle reste en base)."""
        self.supprime = True
        self.supprime_le = timezone.now()
        if utilisateur is not None and getattr(utilisateur, 'is_authenticated', False):
            self.supprime_par = utilisateur
        self.save(update_fields=['supprime', 'supprime_le', 'supprime_par'])

    def restaurer(self, utilisateur=None):
        """Restaure une opération supprimée."""
        self.supprime = False
        self.supprime_le = None
        self.supprime_par = None
        if utilisateur is not None and getattr(utilisateur, 'is_authenticated', False):
            self.modifie_le = timezone.now()
            self.modifie_par = utilisateur
        self.save(update_fields=[
            'supprime', 'supprime_le', 'supprime_par', 'modifie_le', 'modifie_par',
        ])

    def delete(self, using=None, keep_parents=False):
        """Empêche la suppression définitive : passe en suppression douce."""
        self.marquer_supprime()


# ===================================================================
# JOURNAL DES OPÉRATIONS
# ===================================================================
class JournalOperation(models.Model):
    ACTION_CHOICES = [
        ('creation', 'Création'),
        ('modification', 'Modification'),
        ('suppression', 'Suppression'),
        ('restauration', 'Restauration'),
    ]

    operation = models.ForeignKey(
        Caisse,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='journal',
    )
    action = models.CharField(max_length=20, choices=ACTION_CHOICES)
    utilisateur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='journal_operations',
    )
    date_heure = models.DateTimeField(auto_now_add=True, db_index=True)
    details = models.TextField(blank=True)

    # Instantané de l'opération au moment de l'action
    type_caisse = models.CharField(max_length=20, blank=True)
    type_operation = models.CharField(max_length=10, blank=True)
    date = models.DateField(null=True, blank=True)
    motif = models.TextField(blank=True)
    somme = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)

    class Meta:
        ordering = ['-date_heure', '-id']

    def __str__(self):
        return f"{self.get_action_display()} - opération {self.operation_id} - {self.date_heure}"
