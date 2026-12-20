from django.core.management.base import BaseCommand, CommandError

from tresorerie.google_sheets import est_configure, synchroniser


class Command(BaseCommand):
    help = 'Recopie toute la trésorerie vers Google Sheets.'

    def handle(self, *args, **options):
        if not est_configure():
            raise CommandError('GOOGLE_SHEETS_ID est vide dans tresorerie/settings.py.')
        try:
            synchroniser()
        except Exception as e:
            raise CommandError(f'Synchronisation impossible : {type(e).__name__} {e}') from e
        self.stdout.write(self.style.SUCCESS('Google Sheets est à jour.'))
