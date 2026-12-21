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