// ===================================================================
// UTILITAIRES
// ===================================================================

/**
 * Récupère un cookie par son nom (pour le token CSRF Django)
 */
function getCookie(name) {
    let cookieValue = null;
    if (document.cookie && document.cookie !== '') {
        const cookies = document.cookie.split(';');
        for (let i = 0; i < cookies.length; i++) {
            const cookie = cookies[i].trim();
            if (cookie.substring(0, name.length + 1) === (name + '=')) {
                cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                break;
            }
        }
    }
    return cookieValue;
}

/**
 * Formate un nombre avec séparateurs de milliers (ex: 1000000 → "1 000 000")
 */
function formaterMontant(nombre) {
    // Espaces simples pour un rendu identique au filtre Django 'ar' (ex: 1 250 000 Ar)
    return Math.round(nombre).toLocaleString('fr-FR').replace(/[\u202f\u00a0,]/g, ' ');
}

// ===================================================================
// GESTION DES POP-UPS
// ===================================================================

/**
 * Affiche le pop-up correspondant au type de caisse
 * @param {string} typeCaisse - 'Grande Caisse' ou 'Petite Caisse'
 */
function showPopup(typeCaisse) {
    let popupId, dateId;

    if (typeCaisse === 'Grande Caisse') {
        popupId = 'popup-container-gc';
        dateId = 'date-gc';
    } else if (typeCaisse === 'Petite Caisse') {
        popupId = 'popup-container-pc';
        dateId = 'date-pc';
    } else {
        return;
    }

    const popup = document.getElementById(popupId);
    if (popup) {
        popup.classList.remove('popup-hidden');
    }

    // Pré-remplir la date avec aujourd'hui
    const dateInput = document.getElementById(dateId);
    if (dateInput && !dateInput.value) {
        dateInput.value = new Date().toISOString().split('T')[0];
    }

    mettreAJourApercuSolde(typeCaisse === 'Grande Caisse' ? 'gc' : 'pc');
}

/**
 * Cache le pop-up et réinitialise le formulaire
 * @param {string} type - 'gc' ou 'pc'
 */
function hidePopup(type) {
    const container = document.getElementById('popup-container-' + type);
    const form = document.getElementById('form-' + type);

    if (container) {
        container.classList.add('popup-hidden');
    }
    if (form) {
        form.reset();
        effacerErreurs(form);
    }
}

// ===================================================================
// MESSAGES D'ERREUR SOUS LES CHAMPS
// ===================================================================

function afficherErreurChamp(input, message) {
    let erreur = input.nextElementSibling;
    if (!erreur || !erreur.classList.contains('field-error')) {
        erreur = document.createElement('small');
        erreur.className = 'field-error';
        input.insertAdjacentElement('afterend', erreur);
    }
    erreur.textContent = message;
    input.classList.add('champ-invalide');
}

function effacerErreurs(form) {
    form.querySelectorAll('.field-error').forEach(el => el.remove());
    form.querySelectorAll('.champ-invalide').forEach(el => el.classList.remove('champ-invalide'));
}

// ===================================================================
// APERÇU DU SOLDE DANS LE POP-UP
// ===================================================================

function lireTotalAffiche(elementId) {
    const el = document.getElementById(elementId);
    if (!el) return 0;
    const chiffres = el.textContent.replace(/[^0-9-]/g, '');
    return chiffres ? Number(chiffres) : 0;
}

function mettreAJourApercuSolde(type) {
    const form = document.getElementById('form-' + type);
    const zone = document.getElementById('apercu-solde-' + type);
    if (!form || !zone) return;

    const idTotal = type === 'gc' ? 'total-grande-caisse-affichage' : 'total-petite-caisse-affichage';
    const actuel = lireTotalAffiche(idTotal);
    const montant = parseFloat(form.querySelector('[name="montant"]').value) || 0;
    const operation = form.querySelector('[name="type"]').value;
    const nouveau = operation === 'Entrée' ? actuel + montant : actuel - montant;

    if (montant <= 0) {
        zone.textContent = 'Solde actuel : ' + formaterMontant(actuel) + ' Ar';
    } else {
        zone.textContent = 'Solde actuel : ' + formaterMontant(actuel) + ' Ar → Après opération : ' + formaterMontant(nouveau) + ' Ar';
    }
    zone.classList.toggle('negatif', nouveau < 0);
}

document.addEventListener('DOMContentLoaded', () => {
    ['gc', 'pc'].forEach(type => {
        const form = document.getElementById('form-' + type);
        if (!form) return;
        form.querySelector('[name="montant"]').addEventListener('input', () => mettreAJourApercuSolde(type));
        form.querySelector('[name="type"]').addEventListener('change', () => mettreAJourApercuSolde(type));
        form.querySelectorAll('input, select').forEach(champ => {
            champ.addEventListener('input', () => effacerErreurs(form));
        });
    });

    const inputPhoto = document.getElementById('photo-ocr');
    if (inputPhoto) {
        inputPhoto.addEventListener('change', () => {
            const fichier = inputPhoto.files && inputPhoto.files[0];
            const nom = document.getElementById('ocr-nom-fichier');
            const apercu = document.getElementById('ocr-apercu');
            if (!fichier) {
                if (nom) nom.textContent = 'Choisir une photo';
                if (apercu) apercu.hidden = true;
                return;
            }
            if (nom) nom.textContent = fichier.name;
            if (apercu && fichier.type.startsWith('image/')) {
                const url = URL.createObjectURL(fichier);
                apercu.src = url;
                apercu.hidden = false;
                apercu.onload = () => URL.revokeObjectURL(url);
            }
        });
    }
});

// ===================================================================
// SOUMISSION DU FORMULAIRE (AJAX)
// ===================================================================

/**
 * Envoie le formulaire en AJAX et met à jour l'interface sans recharger
 * @param {string} type - 'gc' (Grande Caisse) ou 'pc' (Petite Caisse)
 */
function submitForm(type) {
    const form = document.getElementById('form-' + type);

    if (!form) {
        console.error('Formulaire introuvable : form-' + type);
        return;
    }

    // Validation côté client avec messages sous les champs
    effacerErreurs(form);
    const champMontant = form.querySelector('[name="montant"]');
    const champMotif = form.querySelector('[name="motif"]');
    const champDate = form.querySelector('[name="date"]');
    const montant = champMontant.value;
    const motif = champMotif.value.trim();
    const date = champDate.value;
    let valide = true;

    if (!montant || parseFloat(montant) <= 0) {
        afficherErreurChamp(champMontant, 'Veuillez entrer un montant supérieur à zéro.');
        valide = false;
    }
    if (!motif) {
        afficherErreurChamp(champMotif, 'Veuillez entrer un motif.');
        valide = false;
    }
    if (!date) {
        afficherErreurChamp(champDate, 'Veuillez entrer une date.');
        valide = false;
    }
    if (!valide) return;

    const formData = new FormData(form);
    const submitBtn = form.querySelector('button[type="button"]');
    const originalText = submitBtn.textContent;
    submitBtn.disabled = true;
    submitBtn.textContent = 'Envoi en cours...';

    fetch(AJOUTER_CAISSE_URL, {
        method: 'POST',
        body: formData,
        headers: {
            'X-CSRFToken': getCookie('csrftoken'),
        }
    })
    .then(response => response.json())
    .then(data => {
        if (data.success) {
            // ✅ Ajouter la ligne aux tableaux concernés
            ajouterLigneTableau(type, data.data);

            // ✅ Mettre à jour les totaux affichés
            if (data.totaux) {
                mettreAJourTotaux(data.totaux);
            }

            // ✅ Fermer le popup
            hidePopup(type);

            // ✅ Notification de succès
            notifierEnregistrement(data, '✅ Opération ajoutée avec succès !');
        } else {
            afficherNotification('❌ Erreur : ' + (data.error || 'Une erreur est survenue.'), 'error');
        }
    })
    .catch(error => {
        console.error('Erreur réseau :', error);
        afficherNotification('❌ Erreur réseau, veuillez réessayer.', 'error');
    })
    .finally(() => {
        submitBtn.disabled = false;
        submitBtn.textContent = originalText;
    });
}

// ===================================================================
// MISE À JOUR DYNAMIQUE DES TABLEAUX ET TOTAUX
// ===================================================================

/**
 * Échappe le texte pour l'insérer dans du HTML
 */
function echapperHtml(valeur) {
    return String(valeur === null || valeur === undefined ? '' : valeur)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;');
}

/**
 * Échappe le texte pour l'insérer dans un attribut HTML
 */
function echapperAttribut(valeur) {
    return echapperHtml(valeur).replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

function htmlActionsOperation(data) {
    return '<button type="button" class="btn-action btn-modifier" title="Modifier l\'opération"' +
        ' data-id="' + data.id + '"' +
        ' data-type-caisse="' + echapperAttribut(data.type_caisse) + '"' +
        ' data-type-operation="' + echapperAttribut(data.type_operation) + '"' +
        ' data-date="' + echapperAttribut(data.date_iso) + '"' +
        ' data-motif="' + echapperAttribut(data.motif) + '"' +
        ' data-montant="' + Number(data.somme).toFixed(2) + '"' +
        ' onclick="ouvrirModification(this)">Modifier</button>' +
        '<button type="button" class="btn-action btn-supprimer" title="Supprimer l\'opération"' +
        ' onclick="supprimerOperation(' + data.id + ')">Supprimer</button>';
}

/**
 * Construit les cellules d'une ligne selon les en-têtes du tableau
 */
function construireCellules(table, data) {
    const badge = '<span class="badge-operation ' + (data.type_operation === 'Entrée' ? 'entree' : 'sortie') + '">' + echapperHtml(data.type_operation) + '</span>';
    const montant = formaterMontant(data.somme) + ' Ar';
    const entetes = Array.from(table.querySelectorAll('thead th'));
    return entetes.map(th => {
        const texte = th.textContent.trim().toLowerCase();
        switch (texte) {
            case 'type': return '<td class="cell-type">' + badge + '</td>';
            case 'type caisse': return '<td class="cell-type-caisse">' + echapperHtml(data.type_caisse) + '</td>';
            case 'type opération': return '<td class="cell-type">' + badge + '</td>';
            case 'date': return '<td class="cell-date">' + echapperHtml(data.date) + '</td>';
            case 'motif': return '<td class="cell-motif">' + echapperHtml(data.motif) + '</td>';
            case 'montant': return '<td class="cell-montant">' + montant + '</td>';
            case 'actions': return '<td class="col-actions">' + htmlActionsOperation(data) + '</td>';
            default: return '<td></td>';
        }
    }).join('');
}

/**
 * Ajoute une ligne à un tableau DataTables (avec limite optionnelle)
 */
function ajouterLigneDansTableau(tableId, data, maxLignes) {
    const table = document.getElementById(tableId);
    if (!table || !window.jQuery || !$.fn.DataTable.isDataTable(table)) return;
    const tableApi = $(table).DataTable();
    if (maxLignes && tableApi.rows().count() >= maxLignes) {
        tableApi.row(tableApi.rows().count() - 1).remove();
    }
    const tr = $('<tr data-operation-id="' + data.id + '">' + construireCellules(table, data) + '</tr>');
    const nouvelleLigne = tableApi.row.add(tr);
    nouvelleLigne.draw(false);
    $(nouvelleLigne.node()).addClass('ligne-nouvelle');
}

/**
 * Ajoute une nouvelle ligne aux tableaux concernés
 */
function ajouterLigneTableau(type, data) {
    const tableSpecifiqueId = type === 'gc' ? 'table-grande-caisse' : 'table-petite-caisse';
    ajouterLigneDansTableau(tableSpecifiqueId, data);
    ajouterLigneDansTableau('table-recent', data, 5);
    ajouterLigneDansTableau('table-caisse-toutes', data);
}

/**
 * Met à jour toutes les lignes d'une opération après modification
 */
function mettreAJourLignes(data) {
    const badge = '<span class="badge-operation ' + (data.type_operation === 'Entrée' ? 'entree' : 'sortie') + '">' + echapperHtml(data.type_operation) + '</span>';
    document.querySelectorAll('tr[data-operation-id="' + data.id + '"]').forEach(tr => {
        const cellules = {
            '.cell-type-caisse': echapperHtml(data.type_caisse),
            '.cell-type': badge,
            '.cell-date': echapperHtml(data.date),
            '.cell-motif': echapperHtml(data.motif),
            '.cell-montant': formaterMontant(data.somme) + ' Ar',
        };
        Object.keys(cellules).forEach(selecteur => {
            const cellule = tr.querySelector(selecteur);
            if (cellule) cellule.innerHTML = cellules[selecteur];
        });
        const boutonModifier = tr.querySelector('.btn-modifier');
        if (boutonModifier) {
            boutonModifier.dataset.typeCaisse = data.type_caisse;
            boutonModifier.dataset.typeOperation = data.type_operation;
            boutonModifier.dataset.date = data.date_iso;
            boutonModifier.dataset.motif = data.motif;
            boutonModifier.dataset.montant = Number(data.somme).toFixed(2);
        }
    });
    if (window.jQuery && $.fn && $.fn.DataTable) {
        $('.datatable').each(function () {
            if ($.fn.DataTable.isDataTable(this)) {
                $(this).DataTable().rows().invalidate().draw(false);
            }
        });
    }
}

/**
 * Retire toutes les lignes d'une opération des tableaux
 */
function supprimerLignesDesTableaux(id) {
    document.querySelectorAll('tr[data-operation-id="' + id + '"]').forEach(tr => {
        const table = tr.closest('table');
        if (table && window.jQuery && $.fn.DataTable.isDataTable(table)) {
            $(table).DataTable().row(tr).remove().draw(false);
        } else {
            tr.remove();
        }
    });
}

// ===================================================================
// MODIFICATION ET SUPPRESSION D'UNE OPÉRATION (ADMIN)
// ===================================================================

function ouvrirModification(button) {
    const form = document.getElementById('form-modifier');
    const container = document.getElementById('popup-container-modifier');
    if (!form || !container) return;
    form.querySelector('[name="id"]').value = button.dataset.id;
    form.querySelector('[name="type_caisse"]').value = button.dataset.typeCaisse;
    form.querySelector('[name="type"]').value = button.dataset.typeOperation;
    form.querySelector('[name="date"]').value = button.dataset.date;
    form.querySelector('[name="motif"]').value = button.dataset.motif;
    form.querySelector('[name="montant"]').value = button.dataset.montant;
    effacerErreurs(form);
    container.classList.remove('popup-hidden');
}

function submitModification() {
    const form = document.getElementById('form-modifier');
    if (!form) return;
    effacerErreurs(form);

    const champMontant = form.querySelector('[name="montant"]');
    const champMotif = form.querySelector('[name="motif"]');
    const champDate = form.querySelector('[name="date"]');
    let valide = true;

    if (!champMontant.value || parseFloat(champMontant.value) <= 0) {
        afficherErreurChamp(champMontant, 'Veuillez entrer un montant supérieur à zéro.');
        valide = false;
    }
    if (!champMotif.value.trim()) {
        afficherErreurChamp(champMotif, 'Veuillez entrer un motif.');
        valide = false;
    }
    if (!champDate.value) {
        afficherErreurChamp(champDate, 'Veuillez entrer une date.');
        valide = false;
    }
    if (!valide) return;

    const formData = new FormData(form);
    const submitBtn = form.querySelector('button[type="button"]');
    const originalText = submitBtn.textContent;
    submitBtn.disabled = true;
    submitBtn.textContent = 'Enregistrement...';

    fetch(MODIFIER_CAISSE_URL, {
        method: 'POST',
        body: formData,
        headers: { 'X-CSRFToken': getCookie('csrftoken') },
    })
    .then(response => response.json())
    .then(data => {
        if (data.success) {
            if (!data.aucune_modification) {
                mettreAJourLignes(data.data);
                if (data.totaux) mettreAJourTotaux(data.totaux);
            }
            hidePopup('modifier');
            notifierEnregistrement(data, data.aucune_modification ? 'ℹ️ Aucune modification.' : '✅ Opération modifiée avec succès !');
        } else {
            afficherNotification('❌ Erreur : ' + (data.error || 'Une erreur est survenue.'), 'error');
        }
    })
    .catch(error => {
        console.error('Erreur réseau :', error);
        afficherNotification('❌ Erreur réseau, veuillez réessayer.', 'error');
    })
    .finally(() => {
        submitBtn.disabled = false;
        submitBtn.textContent = originalText;
    });
}

function supprimerOperation(id) {
    if (typeof SUPPRIMER_CAISSE_URL === 'undefined') return;
    if (!window.confirm('Supprimer cette opération ? Elle sera placée dans la corbeille et pourra être restaurée.')) return;

    const formData = new FormData();
    formData.append('id', id);

    fetch(SUPPRIMER_CAISSE_URL, {
        method: 'POST',
        body: formData,
        headers: { 'X-CSRFToken': getCookie('csrftoken') },
    })
    .then(response => response.json())
    .then(data => {
        if (data.success) {
            supprimerLignesDesTableaux(id);
            if (data.totaux) mettreAJourTotaux(data.totaux);
            notifierEnregistrement(data, '🗑️ Opération supprimée (dans la corbeille).');
        } else {
            afficherNotification('❌ Erreur : ' + (data.error || 'Une erreur est survenue.'), 'error');
        }
    })
    .catch(error => {
        console.error('Erreur réseau :', error);
        afficherNotification('❌ Erreur réseau, veuillez réessayer.', 'error');
    });
}

function restaurerOperation(id) {
    if (typeof RESTAURER_CAISSE_URL === 'undefined') return;
    if (!window.confirm('Restaurer cette opération ? Elle réapparaîtra dans les tableaux et les totaux.')) return;

    const formData = new FormData();
    formData.append('id', id);

    fetch(RESTAURER_CAISSE_URL, {
        method: 'POST',
        body: formData,
        headers: { 'X-CSRFToken': getCookie('csrftoken') },
    })
    .then(response => response.json())
    .then(data => {
        if (data.success) {
            if (data.google_sheets_ok === false) {
                // Laisser le temps de lire l'avertissement avant de recharger
                notifierEnregistrement(data, '');
                setTimeout(() => window.location.reload(), 3000);
            } else {
                window.location.reload();
            }
        } else {
            afficherNotification('❌ Erreur : ' + (data.error || 'Une erreur est survenue.'), 'error');
        }
    })
    .catch(error => {
        console.error('Erreur réseau :', error);
        afficherNotification('❌ Erreur réseau, veuillez réessayer.', 'error');
    });
}

/**
 * Met à jour les totaux affichés (dashboard + résumé caisse)
 */
function mettreAJourTotaux(totaux) {
    const elementsToUpdate = [
        { id: 'total-caisse-affichage', valeur: totaux.total_caisse },
        { id: 'total-grande-caisse-affichage', valeur: totaux.total_grande_caisse },
        { id: 'total-petite-caisse-affichage', valeur: totaux.total_petite_caisse },
        { id: 'resume-grande-caisse', valeur: totaux.total_grande_caisse },
        { id: 'resume-petite-caisse', valeur: totaux.total_petite_caisse },
        { id: 'resume-total-caisse', valeur: totaux.total_caisse },
    ];

    elementsToUpdate.forEach(item => {
        const el = document.getElementById(item.id);
        if (el) {
            el.textContent = formaterMontant(item.valeur) + ' Ar';
        }
    });
}

// ===================================================================
// NOTIFICATION DISCRÈTE (au lieu de alert)
// ===================================================================

/**
 * Confirme une action enregistrée, ou prévient si Google Sheets n'a pas suivi
 */
function notifierEnregistrement(data, message) {
    if (data.google_sheets_ok === false) {
        afficherNotification('⚠️ Opération enregistrée, mais Google Sheets n\'a pas été mis à jour.', 'warning');
    } else {
        afficherNotification(message, 'success');
    }
}

/**
 * Affiche une notification en haut à droite
 * @param {string} message - Le message à afficher
 * @param {string} type - 'success', 'warning' ou 'error'
 */
// ===================================================================
// IMPORT D'UNE PHOTO DE PAGE MANUSCRITE (OCR.space)
// ===================================================================

function reinitialiserOcr() {
    const lignes = document.getElementById('ocr-lignes');
    const resultat = document.getElementById('ocr-resultat');
    const statut = document.getElementById('ocr-statut');
    if (lignes) lignes.innerHTML = '';
    if (resultat) resultat.hidden = true;
    if (statut) {
        statut.textContent = '';
        statut.classList.remove('erreur');
    }
}

function ouvrirOcr() {
    const container = document.getElementById('popup-container-ocr');
    if (!container) return;
    reinitialiserOcr();
    container.classList.remove('popup-hidden');
}

function chargerImage(fichier) {
    return new Promise((resolve, reject) => {
        const lecteur = new FileReader();
        lecteur.onload = () => {
            const image = new Image();
            image.onload = () => resolve(image);
            image.onerror = () => reject(new Error('Image illisible.'));
            image.src = lecteur.result;
        };
        lecteur.onerror = () => reject(new Error('Lecture du fichier impossible.'));
        lecteur.readAsDataURL(fichier);
    });
}

/**
 * Réduit la photo sous 900 Ko (limite du plan gratuit OCR.space : 1 Mo)
 */
async function preparerPhoto(fichier) {
    const limite = 900 * 1024;
    if (fichier.size <= limite && /^image\/(jpeg|png|webp)$/.test(fichier.type)) {
        return fichier;
    }
    const image = await chargerImage(fichier);
    let echelle = Math.min(1, 2200 / Math.max(image.width, image.height));
    const qualites = [0.85, 0.75, 0.65, 0.55, 0.45];
    for (let essai = 0; essai < 4; essai++) {
        const canvas = document.createElement('canvas');
        canvas.width = Math.round(image.width * echelle);
        canvas.height = Math.round(image.height * echelle);
        canvas.getContext('2d').drawImage(image, 0, 0, canvas.width, canvas.height);
        for (const qualite of qualites) {
            const blob = await new Promise(resoudre => canvas.toBlob(resoudre, 'image/jpeg', qualite));
            if (blob && blob.size <= limite) {
                return new File([blob], 'page.jpg', { type: 'image/jpeg' });
            }
        }
        echelle *= 0.75;
    }
    throw new Error('Photo trop lourde, même après compression.');
}

async function lancerOcr() {
    if (typeof OCR_URL === 'undefined') return;
    const input = document.getElementById('photo-ocr');
    const statut = document.getElementById('ocr-statut');
    const bouton = document.getElementById('ocr-lire-btn');
    const resultat = document.getElementById('ocr-resultat');
    if (!input || !input.files || !input.files[0]) {
        statut.textContent = 'Choisissez une photo.';
        statut.classList.add('erreur');
        return;
    }
    bouton.disabled = true;
    statut.classList.remove('erreur');
    statut.textContent = 'Lecture de la photo en cours...';
    resultat.hidden = true;
    try {
        const photo = await preparerPhoto(input.files[0]);
        const formData = new FormData();
        formData.append('photo', photo, photo.name || 'page.jpg');
        const reponse = await fetch(OCR_URL, {
            method: 'POST',
            body: formData,
            headers: { 'X-CSRFToken': getCookie('csrftoken') },
        });
        const data = await reponse.json();
        if (!data.success) {
            throw new Error(data.error || 'Lecture impossible.');
        }
        const lignes = document.getElementById('ocr-lignes');
        lignes.innerHTML = '';
        (data.operations || []).forEach(ajouterLigneOcr);
        if (!data.operations || !data.operations.length) {
            statut.textContent = 'Aucune opération reconnue. Le texte lu est affiché ci-dessous.';
            ajouterLigneOcr();
        } else {
            statut.textContent = data.operations.length + ' opération(s) reconnue(s). Vérifiez puis enregistrez.';
        }
        document.getElementById('ocr-texte-brut').textContent = data.texte || '';
        resultat.hidden = false;
    } catch (erreur) {
        statut.textContent = erreur.message || 'Erreur pendant la lecture.';
        statut.classList.add('erreur');
    } finally {
        bouton.disabled = false;
    }
}

function ajouterLigneOcr(operation) {
    const op = operation || {};
    const tbody = document.getElementById('ocr-lignes');
    if (!tbody) return;
    const tr = document.createElement('tr');
    const caisse = op.type_caisse === 'Petite Caisse' ? 'Petite Caisse' : 'Grande Caisse';
    const type = op.type === 'Sortie' ? 'Sortie' : 'Entrée';
    const date = op.date || new Date().toISOString().split('T')[0];
    tr.innerHTML =
        '<td class="col-caisse"><select class="ocr-caisse">' +
        '<option' + (caisse === 'Grande Caisse' ? ' selected' : '') + '>Grande Caisse</option>' +
        '<option' + (caisse === 'Petite Caisse' ? ' selected' : '') + '>Petite Caisse</option>' +
        '</select></td>' +
        '<td class="col-type"><select class="ocr-type">' +
        '<option' + (type === 'Entrée' ? ' selected' : '') + '>Entrée</option>' +
        '<option' + (type === 'Sortie' ? ' selected' : '') + '>Sortie</option>' +
        '</select></td>' +
        '<td class="col-date"><input type="date" class="ocr-date"></td>' +
        '<td class="col-motif"><input type="text" class="ocr-motif" maxlength="255"></td>' +
        '<td class="col-montant"><input type="number" class="ocr-montant" step="500" min="0"></td>' +
        '<td class="col-suppr"><button type="button" class="ocr-suppr" title="Retirer cette ligne" aria-label="Retirer cette ligne">×</button></td>';
    tr.querySelector('.ocr-date').value = date;
    tr.querySelector('.ocr-motif').value = op.motif || '';
    tr.querySelector('.ocr-montant').value = op.montant ? String(op.montant) : '';
    tr.querySelector('.ocr-suppr').addEventListener('click', () => tr.remove());
    tbody.appendChild(tr);
}

async function enregistrerOcr() {
    if (typeof AJOUTER_CAISSE_URL === 'undefined') return;
    const statut = document.getElementById('ocr-statut');
    const bouton = document.getElementById('ocr-enregistrer-btn');
    const lignes = Array.from(document.querySelectorAll('#ocr-lignes tr'));
    const aEnregistrer = [];
    for (const tr of lignes) {
        const motif = tr.querySelector('.ocr-motif').value.trim();
        const montant = tr.querySelector('.ocr-montant').value;
        const date = tr.querySelector('.ocr-date').value;
        if (!motif && !montant) continue;
        if (!motif || !montant || parseFloat(montant) <= 0 || !date) {
            statut.textContent = 'Une ligne est incomplète : motif, date et montant sont requis.';
            statut.classList.add('erreur');
            return;
        }
        aEnregistrer.push({
            type_caisse: tr.querySelector('.ocr-caisse').value,
            type: tr.querySelector('.ocr-type').value,
            date: date,
            motif: motif,
            montant: montant,
        });
    }
    if (!aEnregistrer.length) {
        statut.textContent = 'Aucune ligne à enregistrer.';
        statut.classList.add('erreur');
        return;
    }
    bouton.disabled = true;
    statut.classList.remove('erreur');
    let reussis = 0;
    let googleKo = false;
    let derniereErreur = '';
    for (let i = 0; i < aEnregistrer.length; i++) {
        statut.textContent = 'Enregistrement ' + (i + 1) + ' / ' + aEnregistrer.length + '...';
        const formData = new FormData();
        formData.append('csrfmiddlewaretoken', getCookie('csrftoken'));
        Object.keys(aEnregistrer[i]).forEach(cle => formData.append(cle, aEnregistrer[i][cle]));
        try {
            const reponse = await fetch(AJOUTER_CAISSE_URL, {
                method: 'POST',
                body: formData,
                headers: { 'X-CSRFToken': getCookie('csrftoken') },
            });
            const data = await reponse.json();
            if (!data.success) {
                derniereErreur = data.error || '';
                continue;
            }
            reussis++;
            if (data.google_sheets_ok === false) googleKo = true;
            const type = data.data.type_caisse === 'Grande Caisse' ? 'gc' : 'pc';
            ajouterLigneTableau(type, data.data);
            if (data.totaux) mettreAJourTotaux(data.totaux);
        } catch (erreur) {
            derniereErreur = 'Erreur réseau.';
        }
    }
    bouton.disabled = false;
    if (reussis === 0) {
        statut.textContent = 'Aucune opération enregistrée. ' + derniereErreur;
        statut.classList.add('erreur');
        return;
    }
    hidePopup('ocr');
    if (googleKo) {
        afficherNotification('⚠️ ' + reussis + ' opération(s) enregistrée(s), mais Google Sheets n\'a pas été mis à jour.', 'warning');
    } else if (reussis < aEnregistrer.length) {
        afficherNotification('⚠️ ' + reussis + ' opération(s) enregistrée(s), ' + (aEnregistrer.length - reussis) + ' en échec.', 'warning');
    } else {
        afficherNotification('✅ ' + reussis + ' opération(s) ajoutée(s) avec succès !', 'success');
    }
}

function afficherNotification(message, type = 'success') {
    let notif = document.getElementById('notification-popup');

    if (!notif) {
        notif = document.createElement('div');
        notif.id = 'notification-popup';
        notif.style.cssText = `
            position: fixed;
            top: 56px;
            right: 20px;
            padding: 15px 25px;
            border-radius: 8px;
            box-shadow: 0 4px 12px rgba(0,0,0,0.15);
            z-index: 9999;
            font-family: "Segoe UI", system-ui, -apple-system, Arial, sans-serif;
            font-size: 14px;
            font-weight: 600;
            color: white;
            transition: opacity 0.3s, transform 0.3s;
            opacity: 0;
            transform: translateX(100px);
            max-width: 350px;
        `;
        document.body.appendChild(notif);
    }

    // Couleur selon le type
    const couleurs = { success: '#41f1b6', warning: '#ffbb55', error: '#ff7782' };
    notif.style.background = couleurs[type] || couleurs.success;
    notif.textContent = message;

    // Animer l'apparition
    setTimeout(() => {
        notif.style.opacity = '1';
        notif.style.transform = 'translateX(0)';
    }, 10);

    // Disparaître après 3 secondes
    clearTimeout(window._notifTimeout);
    window._notifTimeout = setTimeout(() => {
        notif.style.opacity = '0';
        notif.style.transform = 'translateX(100px)';
    }, 3000);
}