import json
from datetime import date
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile

from django.test import TestCase, override_settings
from django.urls import reverse

from tresorerie.google_sheets import construire_onglets, construire_requetes, synchroniser
from tresorerie.journal import enregistrer_journal, filtrer_journal
from tresorerie.models import Caisse, CustomUser
from tresorerie.ocr import analyser_texte
from tresorerie.statistiques import rapport_mensuel


def valeurs(ligne):
    return [next(iter(c['userEnteredValue'].values())) for c in ligne]


class JournalFiltresTests(TestCase):
    def setUp(self):
        self.admin = CustomUser.objects.create_superuser('admin@example.com', 'x')
        for caisse, jour in [
            ('Grande Caisse', date(2026, 11, 15)),
            ('Grande Caisse', date(2026, 12, 5)),
            ('Petite Caisse', date(2026, 12, 10)),
        ]:
            operation = Caisse.objects.create(
                type_caisse=caisse, type_operation='Entrée',
                date=jour, motif='Offrande', somme=1000)
            enregistrer_journal(operation, 'creation', self.admin)

    def test_filtre_caisse(self):
        self.assertEqual(len(filtrer_journal(caisse='Petite Caisse')), 1)
        self.assertEqual(len(filtrer_journal(caisse='Grande Caisse')), 2)

    def test_filtre_dates(self):
        self.assertEqual(len(filtrer_journal(debut='2026-12-01', fin='2026-12-31')), 2)
        self.assertEqual(len(filtrer_journal(debut='2026-12-01')), 2)
        self.assertEqual(len(filtrer_journal(fin='2026-11-30')), 1)

    def test_filtres_combines(self):
        self.assertEqual(len(filtrer_journal(debut='2026-12-01', caisse='Grande Caisse')), 1)

    def test_dates_invalides_ignorees(self):
        self.assertEqual(len(filtrer_journal(debut='xx', fin='2026-99-99', caisse='Autre')), 3)


class JournalRechercheTests(TestCase):
    def setUp(self):
        admin = CustomUser.objects.create_superuser('admin@example.com', 'x')
        for motif, details in [('Achat farine', 'Dépense'), ('Offrande dominicale', 'Reçu')]:
            operation = Caisse.objects.create(
                type_caisse='Grande Caisse', type_operation='Sortie',
                date=date(2026, 12, 1), motif=motif, somme=1000)
            enregistrer_journal(operation, 'creation', admin, details)

    def test_recherche_dans_motif_et_details(self):
        self.assertEqual(len(filtrer_journal(recherche='farine')), 1)
        self.assertEqual(len(filtrer_journal(recherche='reçu')), 1)
        self.assertEqual(len(filtrer_journal(recherche='inconnu')), 0)
        self.assertEqual(len(filtrer_journal(recherche='  ')), 2)


class RapportMensuelTests(TestCase):
    def setUp(self):
        Caisse.objects.create(type_caisse='Grande Caisse', type_operation='Entrée',
                              date=date(2026, 12, 5), motif='Offrande', somme=10000)
        Caisse.objects.create(type_caisse='Grande Caisse', type_operation='Sortie',
                              date=date(2026, 12, 10), motif='Achat', somme=2500)
        Caisse.objects.create(type_caisse='Petite Caisse', type_operation='Entrée',
                              date=date(2026, 12, 20), motif='Don', somme=500)
        Caisse.objects.create(type_caisse='Grande Caisse', type_operation='Entrée',
                              date=date(2026, 11, 30), motif='Novembre', somme=9999)

    def test_bilan_du_mois(self):
        rapport = rapport_mensuel('2026-12')
        grande, petite = rapport['caisses']
        self.assertEqual((grande['entrees'], grande['sorties'], grande['solde']),
                         (10000, 2500, 7500))
        self.assertEqual((petite['entrees'], petite['sorties'], petite['solde']),
                         (500, 0, 500))
        self.assertEqual(rapport['total_entrees'], 10500)
        self.assertEqual(rapport['total_sorties'], 2500)
        self.assertEqual(rapport['total_solde'], 8000)
        self.assertEqual(rapport['operations'].count(), 3)
        self.assertEqual(rapport['mois'], '2026-12')

    def test_mois_invalide_retombe_sur_le_mois_courant(self):
        aujourd_hui = date.today()
        rapport = rapport_mensuel('nimporte')
        self.assertEqual((rapport['debut'].year, rapport['debut'].month),
                         (aujourd_hui.year, aujourd_hui.month))
        rapport = rapport_mensuel('2026-13')
        self.assertEqual(rapport['mois'], aujourd_hui.strftime('%Y-%m'))


class UtilisateursTests(TestCase):
    def setUp(self):
        self.admin = CustomUser.objects.create_superuser('admin@example.com', 'x')
        self.client.force_login(self.admin, backend='tresorerie.backends.EmailAuthBackend')

    def poster(self, **donnees):
        return self.client.post(reverse('gestion_utilisateurs'), donnees)

    def test_creer_utilisateur(self):
        reponse = self.poster(action='creer', prenom='Jean', nom='Rakoto',
                              email='jean@example.com', mdp='secret1', mdp2='secret1')
        self.assertEqual(reponse.status_code, 302)
        utilisateur = CustomUser.objects.get(email='jean@example.com')
        self.assertEqual(utilisateur.first_name, 'Jean')
        self.assertTrue(utilisateur.is_active)
        self.assertFalse(utilisateur.is_superuser)
        self.assertTrue(utilisateur.check_password('secret1'))

    def test_email_deja_utilise(self):
        self.poster(action='creer', prenom='Jean', nom='Rakoto',
                    email='ADMIN@example.com', mdp='secret1', mdp2='secret1')
        self.assertEqual(CustomUser.objects.count(), 1)

    def test_mots_de_passe_differents(self):
        self.poster(action='creer', prenom='Jean', nom='Rakoto',
                    email='jean@example.com', mdp='secret1', mdp2='secret2')
        self.assertEqual(CustomUser.objects.count(), 1)

    def test_modifier_et_changer_mot_de_passe(self):
        utilisateur = CustomUser.objects.create_user(
            'jean@example.com', 'secret1', first_name='Jean', last_name='R')
        self.poster(action='modifier', id=utilisateur.id, prenom='Jean', nom='Rakoto',
                    email='jean.rakoto@example.com')
        utilisateur.refresh_from_db()
        self.assertEqual(utilisateur.email, 'jean.rakoto@example.com')
        self.assertEqual(utilisateur.get_full_name(), 'Jean Rakoto')
        self.poster(action='mot_de_passe', id=utilisateur.id,
                    mdp='nouveau1', mdp2='nouveau1')
        utilisateur.refresh_from_db()
        self.assertTrue(utilisateur.check_password('nouveau1'))

    def test_desactiver_et_reactiver(self):
        utilisateur = CustomUser.objects.create_user('jean@example.com', 'secret1')
        self.poster(action='basculer', id=utilisateur.id)
        utilisateur.refresh_from_db()
        self.assertFalse(utilisateur.is_active)
        self.poster(action='basculer', id=utilisateur.id)
        utilisateur.refresh_from_db()
        self.assertTrue(utilisateur.is_active)

    def test_ne_pas_desactiver_son_propre_compte(self):
        self.poster(action='basculer', id=self.admin.id)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

    def test_acces_reserve_admin(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse('gestion_utilisateurs')).status_code, 302)
        membre = CustomUser.objects.create_user('membre@example.com', 'secret1')
        self.client.force_login(membre, backend='tresorerie.backends.EmailAuthBackend')
        self.assertEqual(self.client.get(reverse('gestion_utilisateurs')).status_code, 302)


class SynchronisationManuelleTests(TestCase):
    def setUp(self):
        self.client.force_login(
            CustomUser.objects.create_superuser('admin@example.com', 'x'),
            backend='tresorerie.backends.EmailAuthBackend')

    @override_settings(GOOGLE_SHEETS_ID='abc')
    @patch('administrateur.views.synchroniser')
    def test_bouton_synchronise(self, sync):
        reponse = self.client.post(reverse('synchroniser_google_sheets'))
        self.assertEqual(reponse.status_code, 302)
        sync.assert_called_once_with()

    @override_settings(GOOGLE_SHEETS_ID='abc')
    @patch('administrateur.views.synchroniser', side_effect=OSError('hors ligne'))
    def test_echec_signale(self, sync):
        reponse = self.client.post(reverse('synchroniser_google_sheets'))
        self.assertEqual(reponse.status_code, 302)

    @override_settings(GOOGLE_SHEETS_ID='')
    def test_non_configure(self):
        reponse = self.client.post(reverse('synchroniser_google_sheets'))
        self.assertEqual(reponse.status_code, 302)


class OcrAnalyseTests(TestCase):
    def test_lignes_manuscrites(self):
        texte = (
            'Grande Caisse\n'
            '12/12/2026 Achat farine 10 000 Ar\n'
            '13/12/2026 Offrande 50000\n'
            'Total 60000\n'
        )
        ops = analyser_texte(texte, date(2026, 12, 20))
        self.assertEqual(len(ops), 2)
        self.assertEqual(ops[0]['type_caisse'], 'Grande Caisse')
        self.assertEqual(ops[0]['date'], '2026-12-12')
        self.assertEqual(ops[0]['type'], 'Sortie')
        self.assertEqual(ops[0]['montant'], 10000)
        self.assertEqual(ops[0]['motif'], 'Achat farine')
        self.assertEqual(ops[1]['type'], 'Entrée')
        self.assertEqual(ops[1]['montant'], 50000)
        self.assertEqual(ops[1]['motif'], 'Offrande')

    def test_date_par_defaut_et_petite_caisse(self):
        ops = analyser_texte('Petite Caisse\nAchat craie 2 500', date(2026, 12, 20))
        self.assertEqual(len(ops), 1)
        self.assertEqual(ops[0]['date'], '2026-12-20')
        self.assertEqual(ops[0]['type_caisse'], 'Petite Caisse')
        self.assertEqual(ops[0]['montant'], 2500)

    def test_montant_avant_une_quantite(self):
        ops = analyser_texte('10 000 Ar pour 3 sacs de riz')
        self.assertEqual(len(ops), 1)
        self.assertEqual(ops[0]['montant'], 10000)

    def test_ligne_sans_montant_ignoree(self):
        self.assertEqual(analyser_texte('Dimanche ordinaire\nAucun chiffre ici'), [])


class OcrVueTests(TestCase):
    def setUp(self):
        self.client.force_login(
            CustomUser.objects.create_superuser('admin@example.com', 'x'),
            backend='tresorerie.backends.EmailAuthBackend')

    def photo(self):
        return SimpleUploadedFile('page.jpg', b'\xff\xd8\xff\xd9', content_type='image/jpeg')

    @override_settings(OCR_SPACE_API_KEY='')
    def test_cle_absente(self):
        reponse = self.client.post(reverse('ocr_photo'), {'photo': self.photo()})
        self.assertEqual(reponse.status_code, 400)
        self.assertIn('OCR non configuré', reponse.json()['error'])

    def test_sans_photo(self):
        reponse = self.client.post(reverse('ocr_photo'), {})
        self.assertEqual(reponse.status_code, 400)

    @override_settings(OCR_SPACE_API_KEY='cle-test')
    @patch('tresorerie.ocr.requests.post')
    def test_photo_lue(self, post):
        post.return_value.json.return_value = {
            'OCRExitCode': 1,
            'IsErroredOnProcessing': False,
            'ParsedResults': [{'ParsedText': '12/12/2026 Achat farine 10 000 Ar'}],
        }
        reponse = self.client.post(reverse('ocr_photo'), {
            'photo': self.photo(), 'date': '2026-12-20'})
        self.assertEqual(reponse.status_code, 200)
        donnees = reponse.json()
        self.assertTrue(donnees['success'])
        self.assertEqual(donnees['operations'][0]['type'], 'Sortie')
        self.assertEqual(donnees['operations'][0]['motif'], 'Achat farine')
        self.assertEqual(donnees['operations'][0]['montant'], 10000)
        params = post.call_args.kwargs['data']
        self.assertEqual(params['OCREngine'], '3')
        self.assertEqual(params['language'], 'fre')

    @override_settings(OCR_SPACE_API_KEY='cle-test')
    @patch('tresorerie.ocr.requests.post')
    def test_erreur_api(self, post):
        post.return_value.json.return_value = {
            'IsErroredOnProcessing': True,
            'ErrorMessage': ['Timed out waiting for results.'],
        }
        reponse = self.client.post(reverse('ocr_photo'), {'photo': self.photo()})
        self.assertEqual(reponse.status_code, 400)
        self.assertFalse(reponse.json()['success'])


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

    @override_settings(GOOGLE_SHEETS_ID='abc')
    @patch('tresorerie.google_sheets.synchroniser')
    def test_modifier_supprimer_restaurer(self, sync):
        self.ajouter()
        op = Caisse.objects.get()

        reponse = self.client.post(reverse('modifier_caisse'), {
            'id': op.id, 'type_caisse': 'Grande Caisse', 'type': 'Entrée',
            'date': '2026-01-01', 'motif': 'Offrande', 'montant': '3000'}).json()
        self.assertTrue(reponse['google_sheets_ok'])
        self.assertEqual(reponse['totaux']['total_caisse'], 3000)

        reponse = self.client.post(reverse('supprimer_caisse'), {'id': op.id}).json()
        self.assertTrue(reponse['google_sheets_ok'])
        self.assertEqual(len(construire_onglets()['Grande Caisse']), 1)  # en-tête seul

        reponse = self.client.post(reverse('restaurer_caisse'), {'id': op.id}).json()
        self.assertTrue(reponse['google_sheets_ok'])
        self.assertEqual(Caisse.objects.count(), 1)
        self.assertEqual(len(construire_onglets()['Grande Caisse']), 2)
        self.assertEqual(sync.call_count, 4)

    @override_settings(STATICFILES_STORAGE='django.contrib.staticfiles.storage.StaticFilesStorage')
    def test_pages_admin(self):
        self.ajouter_sans_google()
        # Python 3.14 + Django 4.2 : le test client ne peut pas copier le contexte
        # des gabarits rendus. On neutralise uniquement cette capture de contexte.
        with patch('django.test.client.store_rendered_templates'):
            for nom in ('admin_dashboard', 'journal_operations'):
                self.assertEqual(self.client.get(reverse(nom)).status_code, 200)

    def ajouter_sans_google(self):
        with override_settings(GOOGLE_SHEETS_ID=''):
            return self.ajouter()
