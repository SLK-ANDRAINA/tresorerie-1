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
            afficherNotification('✅ Opération ajoutée avec succès !', 'success');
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
 * Ajoute une nouvelle ligne au tableau spécifique + tableau récent
 * Utilise l'API DataTables pour rester compatible avec le tri/pagination
 */
function ajouterLigneTableau(type, data) {
    const typeCaisseComplet = type === 'gc' ? 'Grande Caisse' : 'Petite Caisse';
    const montantFormate = formaterMontant(data.somme) + ' Ar';
    const classeOperation = data.type_operation === 'Entrée' ? 'entree' : 'sortie';
    const typeOperationHtml = '<span class="badge-operation ' + classeOperation + '">' + data.type_operation + '</span>';

    // 1. Tableau spécifique (Grande Caisse ou Petite Caisse)
    const tableSpecifiqueId = type === 'gc' ? 'table-grande-caisse' : 'table-petite-caisse';
    const tableSpecifique = document.getElementById(tableSpecifiqueId);

    if (tableSpecifique && $.fn.DataTable.isDataTable(tableSpecifique)) {
        const tableApi = $(tableSpecifique).DataTable();
        const nouvelleLigne = tableApi.row.add([
            typeOperationHtml,
            data.date,
            data.motif,
            montantFormate
        ]);
        nouvelleLigne.draw(false);
        $(nouvelleLigne.node()).addClass('ligne-nouvelle');
    }

    // 2. Tableau des opérations récentes (dashboard)
    const tableRecent = document.getElementById('table-recent');
    if (tableRecent && $.fn.DataTable.isDataTable(tableRecent)) {
        const tableApi = $(tableRecent).DataTable();
        const nouvelleLigne = tableApi.row.add([
            typeCaisseComplet,
            typeOperationHtml,
            data.date,
            data.motif,
            montantFormate
        ]);
        // Garder seulement les 5 dernières opérations dans l'aperçu du dashboard
        const nbLignes = tableApi.rows().count();
        if (nbLignes > 5) {
            tableApi.row(nbLignes - 1).remove();
        }
        nouvelleLigne.draw(false);
        $(nouvelleLigne.node()).addClass('ligne-nouvelle');
    }

    // 3. Tableau consolidé de la section Caisse
    const tableToutes = document.getElementById('table-caisse-toutes');
    if (tableToutes && $.fn.DataTable.isDataTable(tableToutes)) {
        const tableApi = $(tableToutes).DataTable();
        const nouvelleLigne = tableApi.row.add([
            typeCaisseComplet,
            typeOperationHtml,
            data.date,
            data.motif,
            montantFormate
        ]);
        nouvelleLigne.draw(false);
        $(nouvelleLigne.node()).addClass('ligne-nouvelle');
    }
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
 * Affiche une notification en haut à droite
 * @param {string} message - Le message à afficher
 * @param {string} type - 'success' ou 'error'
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
    notif.style.background = type === 'error' ? '#ff7782' : '#41f1b6';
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