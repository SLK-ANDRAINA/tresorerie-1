import json
from datetime import date
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.urls import reverse

from tresorerie.google_sheets import construire_onglets, construire_requetes, synchroniser
from tresorerie.models import Caisse, CustomUser


def valeurs(ligne):
    return [next(iter(c['userEnteredValue'].values())) for c in ligne]


class ContenuTests(TestCase):
    def setUp(self):
        for jour, (caisse, operation, motif, somme) in enumerate([
            ('Grande Caisse', 'Entrée', 'Offrande', 10000),
            ('Grande Caisse', 'Sortie', '=1+1', 2500),
            ('Petite Caisse', 'Entrée', 'Don', 500),
        ], start=1):
            Caisse.objects.create(type_caisse=caisse, type_operation=operation,
                                  date=date(2026, 1, jour), motif=motif, somme=somme)

    def test_totaux(self):
        resume = construire_onglets()['Résumé']
        self.assertEqual(valeurs(resume[1]), ['Grande Caisse', 10000, 2500, 7500])
        self.assertEqual(valeurs(resume[2]), ['Petite Caisse', 500, 0, 500])
        self.assertEqual(valeurs(resume[3]), ['Total', 10500, 2500, 8000])

    def test_lignes_et_motif_en_texte(self):
        lignes = construire_onglets()['Grande Caisse']
        self.assertEqual(len(lignes), 3)
        self.assertEqual(valeurs(lignes[1]), [46024, 'Sortie', '=1+1', 2500])
        self.assertIn('stringValue', lignes[1][2]['userEnteredValue'])

    def test_cree_seulement_les_onglets_manquants(self):
        requetes = construire_requetes(construire_onglets(), {'Feuille 1': 0, 'Résumé': 7})
        crees = [r['addSheet']['properties'] for r in requetes if 'addSheet' in r]
        self.assertEqual([(p['title'], p['sheetId']) for p in crees],
                         [('Grande Caisse', 8), ('Petite Caisse', 9)])
        modifies = {r['updateCells']['range']['sheetId'] for r in requetes if 'updateCells' in r}
        self.assertEqual(modifies, {7, 8, 9})

    @override_settings(GOOGLE_SHEETS_ID='abc')
    @patch('tresorerie.google_sheets.gspread.service_account')
    def test_envoi_en_un_seul_lot(self, service_account):
        classeur = service_account.return_value.open_by_key.return_value
        classeur.worksheets.return_value = []
        synchroniser()
        service_account.return_value.open_by_key.assert_called_once_with('abc')
        classeur.batch_update.assert_called_once()
        json.dumps(classeur.batch_update.call_args.args[0])  # doit être sérialisable


class AjoutTests(TestCase):
    def setUp(self):
        self.client.force_login(
            CustomUser.objects.create_superuser('admin@example.com', 'x'),
            backend='tresorerie.backends.EmailAuthBackend')

    def ajouter(self):
        return self.client.post(reverse('ajouter_caisse'), {
            'type_caisse': 'Grande Caisse', 'type': 'Entrée',
            'date': '2026-01-01', 'motif': 'Offrande', 'montant': '1000'})

    @override_settings(GOOGLE_SHEETS_ID='abc')
    @patch('tresorerie.google_sheets.synchroniser')
    def test_ajout_synchronise(self, sync):
        self.assertTrue(self.ajouter().json()['google_sheets_ok'])
        sync.assert_called_once_with()

    @override_settings(GOOGLE_SHEETS_ID='abc')
    @patch('tresorerie.google_sheets.synchroniser', side_effect=OSError('hors ligne'))
    def test_panne_google_ne_bloque_pas(self, sync):
        with self.assertLogs('tresorerie.google_sheets', 'ERROR'):
            donnees = self.ajouter().json()
        self.assertTrue(donnees['success'])
        self.assertFalse(donnees['google_sheets_ok'])
        self.assertEqual(Caisse.objects.count(), 1)

    @override_settings(GOOGLE_SHEETS_ID='')
    @patch('tresorerie.google_sheets.synchroniser')
    def test_non_configure(self, sync):
        self.assertTrue(self.ajouter().json()['google_sheets_ok'])
        sync.assert_not_called()
