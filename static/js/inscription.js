const cartes = document.querySelectorAll('.structure-card');
const inputStructure = document.getElementById('structure_id');

cartes.forEach(carte => {
    carte.addEventListener('click', () => {
        cartes.forEach(c => c.classList.remove('selected'));
        carte.classList.add('selected');
        inputStructure.value = carte.dataset.id;
        document.getElementById('erreur-structure').textContent = '';
    });
});

const form = document.querySelector('.login-form');

form.addEventListener('submit', function (e) {
    let erreurs = [];

    const nom = document.getElementById('nom').value.trim();
    const prenom = document.getElementById('prenom').value.trim();
    const email = document.getElementById('email').value.trim();
    const telephone = document.getElementById('telephone').value.trim();
    const mdp = document.getElementById('mot_de_passe').value;
    const confirmMdp = document.getElementById('confirmer_mdp').value;
    const structureId = inputStructure.value;

    // Réinitialiser les messages d'erreur
    document.querySelectorAll('.erreur-champ').forEach(el => el.textContent = '');

    if (nom.length < 2) {
        afficherErreur('erreur-nom', "Le nom doit contenir au moins 2 caractères.");
        erreurs.push('nom');
    }

    if (prenom.length < 2) {
        afficherErreur('erreur-prenom', "Le prénom doit contenir au moins 2 caractères.");
        erreurs.push('prenom');
    }

    const regexEmail = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    if (!regexEmail.test(email)) {
        afficherErreur('erreur-email', "Adresse email invalide.");
        erreurs.push('email');
    }

    const regexTelephone = /^[2368][0-9]{8}$/;
    if (!regexTelephone.test(telephone)) {
        afficherErreur('erreur-telephone', "Numéro invalide (9 chiffres, ex: 6XXXXXXXX).");
        erreurs.push('telephone');
    }

    if (mdp.length < 6) {
        afficherErreur('erreur-mdp', "Le mot de passe doit contenir au moins 6 caractères.");
        erreurs.push('mdp');
    }

    if (mdp !== confirmMdp) {
        afficherErreur('erreur-confirm', "Les mots de passe ne correspondent pas.");
        erreurs.push('confirm');
    }

    const questionSecrete = document.getElementById('question_secrete').value;
    const reponseSecrete = document.getElementById('reponse_secrete').value.trim();

    if (!questionSecrete) {
        afficherErreur('erreur-question', "Veuillez choisir une question secrète.");
        erreurs.push('question');
    }

    if (reponseSecrete.length < 2) {
        afficherErreur('erreur-reponse', "Veuillez répondre à la question secrète.");
        erreurs.push('reponse');
    }

    if (!structureId) {
        afficherErreur('erreur-structure', "Veuillez sélectionner une structure.");
        erreurs.push('structure');
    }

    if (erreurs.length > 0) {
        e.preventDefault();
    }
});

function afficherErreur(id, message) {
    const el = document.getElementById(id);
    if (el) el.textContent = message;
}