from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from utils.db import utilisateurs, structures, notifications
import bcrypt
import re
from datetime import datetime

auth_bp = Blueprint('auth', __name__)

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        mot_de_passe = request.form.get('mot_de_passe')

        utilisateur = utilisateurs.find_one({"email": email})

        if not utilisateur:
            flash("Email ou mot de passe incorrect.", "error")
            return redirect(url_for('auth.login'))

        mdp_hash = utilisateur['motDePasse'].encode('utf-8')
        if not bcrypt.checkpw(mot_de_passe.encode('utf-8'), mdp_hash):
            flash("Email ou mot de passe incorrect.", "error")
            return redirect(url_for('auth.login'))

        # Vérification du statut de la structure pour le personnel
        if utilisateur.get('role') in ['structure_admin', 'secretaire', 'technicien']:
            struct_id = utilisateur.get('structure_id')
            if struct_id:
                from bson import ObjectId
                try:
                    struct = structures.find_one({"_id": ObjectId(struct_id)})
                except Exception:
                    struct = structures.find_one({"_id": struct_id})
                
                if not struct or struct.get('statut') != 'actif':
                    flash("Votre structure est en attente de validation ou suspendue. Veuillez contacter l'administrateur.", "error")
                    return redirect(url_for('auth.login'))

        session['utilisateur_id'] = str(utilisateur['_id'])
        session['role'] = utilisateur['role']
        session['nom'] = utilisateur['nom']

        redirections = {
            "client": "dashboard.client_accueil",
            "secretaire": "dashboard.secretaire",
            "technicien": "dashboard.technicien",
            "structure_admin": "dashboard.structure",
            "admin": "dashboard.admin"
        }
        return redirect(url_for(redirections.get(utilisateur['role'], 'auth.login')))

    return render_template('login.html')


@auth_bp.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('accueil'))




@auth_bp.route('/inscription', methods=['GET', 'POST'])
def inscription():
    if request.method == 'POST':
        nom = request.form.get('nom', '').strip()
        prenom = request.form.get('prenom', '').strip()
        email = request.form.get('email', '').strip()
        telephone = request.form.get('telephone', '').strip()
        mot_de_passe = request.form.get('mot_de_passe', '')
        confirmer_mdp = request.form.get('confirmer_mdp', '')
        structure_id = request.form.get('structure_id', '')
        question_secrete = request.form.get('question_secrete', '')
        reponse_secrete = request.form.get('reponse_secrete', '').strip().lower()

        if len(nom) < 2 or len(prenom) < 2:
            flash("Nom et prénom doivent contenir au moins 2 caractères.", "error")
            return redirect(url_for('auth.inscription'))

        if not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", email):
            flash("Adresse email invalide.", "error")
            return redirect(url_for('auth.inscription'))

        if not re.match(r"^[2368][0-9]{8}$", telephone):
            flash("Numéro de téléphone invalide.", "error")
            return redirect(url_for('auth.inscription'))

        if len(mot_de_passe) < 6:
            flash("Le mot de passe doit contenir au moins 6 caractères.", "error")
            return redirect(url_for('auth.inscription'))

        if mot_de_passe != confirmer_mdp:
            flash("Les mots de passe ne correspondent pas.", "error")
            return redirect(url_for('auth.inscription'))

        if not structure_id:
            flash("Veuillez choisir une structure.", "error")
            return redirect(url_for('auth.inscription'))

        if not question_secrete or len(reponse_secrete) < 2:
            flash("Veuillez renseigner une question secrète et sa réponse.", "error")
            return redirect(url_for('auth.inscription'))

        if utilisateurs.find_one({"email": email}):
            flash("Un compte existe déjà avec cet email.", "error")
            return redirect(url_for('auth.inscription'))

        hash_mdp = bcrypt.hashpw(mot_de_passe.encode('utf-8'), bcrypt.gensalt())
        hash_reponse = bcrypt.hashpw(reponse_secrete.encode('utf-8'), bcrypt.gensalt())

        nouveau_client = {
            "nom": nom,
            "prenom": prenom,
            "email": email,
            "telephone": telephone,
            "motDePasse": hash_mdp.decode('utf-8'),
            "role": "client",
            "photo": None,
            "structurePreferee_id": structure_id,
            "structure_id": None,
            "disponibilites": [],
            "questionSecrete": question_secrete,
            "reponseSecrete": hash_reponse.decode('utf-8')
        }
        utilisateurs.insert_one(nouveau_client)

        flash("Compte créé avec succès. Vous pouvez vous connecter.", "success")
        return redirect(url_for('auth.login'))

    liste_structures = list(structures.find())
    return render_template('inscription.html', structures=liste_structures)

QUESTIONS_SECRETES = {
    "animal": "Quel est le nom de votre premier animal ?",
    "ville": "Dans quelle ville êtes-vous né(e) ?",
    "ecole": "Quel est le nom de votre première école ?",
    "plat": "Quel est votre plat préféré ?",
    "surnom": "Quel était votre surnom d'enfance ?"
}


@auth_bp.route('/mot-de-passe-oublie', methods=['GET', 'POST'])
def mot_de_passe_oublie():
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        utilisateur = utilisateurs.find_one({"email": email})

        if not utilisateur or 'questionSecrete' not in utilisateur:
            flash("Aucun compte trouvé avec cet email, ou question secrète non définie.", "error")
            return redirect(url_for('auth.mot_de_passe_oublie'))

        session['reset_email'] = email
        return redirect(url_for('auth.verifier_question'))

    return render_template('mot_de_passe_oublie.html')


@auth_bp.route('/verifier-question', methods=['GET', 'POST'])
def verifier_question():
    email = session.get('reset_email')
    if not email:
        return redirect(url_for('auth.mot_de_passe_oublie'))

    utilisateur = utilisateurs.find_one({"email": email})
    if not utilisateur:
        return redirect(url_for('auth.mot_de_passe_oublie'))

    question_texte = QUESTIONS_SECRETES.get(utilisateur['questionSecrete'], "Question secrète")

    if request.method == 'POST':
        reponse = request.form.get('reponse', '').strip().lower()
        hash_reponse = utilisateur['reponseSecrete'].encode('utf-8')

        if not bcrypt.checkpw(reponse.encode('utf-8'), hash_reponse):
            flash("Réponse incorrecte.", "error")
            return redirect(url_for('auth.verifier_question'))

        session['reset_verifie'] = True
        return redirect(url_for('auth.reinitialiser_motdepasse'))

    return render_template('verifier_question.html', question=question_texte)


@auth_bp.route('/reinitialiser-motdepasse', methods=['GET', 'POST'])
def reinitialiser_motdepasse():
    email = session.get('reset_email')
    verifie = session.get('reset_verifie')

    if not email or not verifie:
        return redirect(url_for('auth.mot_de_passe_oublie'))

    if request.method == 'POST':
        nouveau_mdp = request.form.get('nouveau_mdp', '')
        confirmer = request.form.get('confirmer_mdp', '')

        if len(nouveau_mdp) < 6:
            flash("Le mot de passe doit contenir au moins 6 caractères.", "error")
            return redirect(url_for('auth.reinitialiser_motdepasse'))

        if nouveau_mdp != confirmer:
            flash("Les mots de passe ne correspondent pas.", "error")
            return redirect(url_for('auth.reinitialiser_motdepasse'))

        hash_mdp = bcrypt.hashpw(nouveau_mdp.encode('utf-8'), bcrypt.gensalt())
        utilisateurs.update_one(
            {"email": email},
            {"$set": {"motDePasse": hash_mdp.decode('utf-8')}}
        )

        session.pop('reset_email', None)
        session.pop('reset_verifie', None)

        flash("Mot de passe réinitialisé avec succès. Connectez-vous.", "success")
        return redirect(url_for('auth.login'))

    return render_template('reinitialiser_motdepasse.html')


@auth_bp.route('/inscription-structure', methods=['GET', 'POST'])
def inscription_structure():
    if request.method == 'POST':
        nom_structure = request.form.get('nom_structure', '').strip()
        adresse_structure = request.form.get('adresse_structure', '').strip()
        telephone_structure = request.form.get('telephone_structure', '').strip()
        email_structure = request.form.get('email_structure', '').strip()
        
        nom_resp = request.form.get('nom_resp', '').strip()
        prenom_resp = request.form.get('prenom_resp', '').strip()
        email_resp = request.form.get('email_resp', '').strip()
        telephone_resp = request.form.get('telephone_resp', '').strip()
        sexe_resp = request.form.get('sexe_resp', '').strip()
        mot_de_passe = request.form.get('mot_de_passe', '')
        confirmer_mdp = request.form.get('confirmer_mdp', '')

        if not nom_structure or not adresse_structure or not email_resp or len(mot_de_passe) < 6:
            flash("Veuillez remplir tous les champs obligatoires (mot de passe : 6 caractères min).", "error")
            return redirect(url_for('auth.inscription_structure'))

        if mot_de_passe != confirmer_mdp:
            flash("Les mots de passe ne correspondent pas.", "error")
            return redirect(url_for('auth.inscription_structure'))

        if utilisateurs.find_one({"email": email_resp}):
            flash("Un compte existe déjà avec cet email de responsable.", "error")
            return redirect(url_for('auth.inscription_structure'))

        # Insertion de la structure
        nouvelle_structure = {
            "nom": nom_structure,
            "adresse": adresse_structure,
            "contact": telephone_structure,
            "email": email_structure,
            "image": None,
            "couleurAccent": "#0891b2",
            "statut": "En attente",
            "dateCreation": datetime.now().strftime("%d/%m/%Y %H:%M"),
            "services": [],
            "creneaux": []
        }
        struct_result = structures.insert_one(nouvelle_structure)
        struct_id = str(struct_result.inserted_id)

        # Hachage du mot de passe
        hash_mdp = bcrypt.hashpw(mot_de_passe.encode('utf-8'), bcrypt.gensalt())

        # Création du responsable
        nouveau_resp = {
            "nom": nom_resp,
            "prenom": prenom_resp,
            "email": email_resp,
            "telephone": telephone_resp,
            "sexe": sexe_resp,
            "motDePasse": hash_mdp.decode('utf-8'),
            "role": "structure_admin",
            "photo": None,
            "structurePreferee_id": None,
            "structure_id": struct_id,
            "disponibilites": [],
            "statut": "En attente"
        }
        utilisateurs.insert_one(nouveau_resp)

        # Notification pour le Super Administrateur
        super_admins = list(utilisateurs.find({"role": "admin"}))
        for admin in super_admins:
            notifications.insert_one({
                "destinataire_id": str(admin['_id']),
                "message": f"Nouvelle structure '{nom_structure}' enregistrée par {prenom_resp} {nom_resp}. En attente de validation.",
                "date": datetime.now().strftime("%d/%m/%Y %H:%M"),
                "type": "nouvelle-structure",
                "lu": False,
                "structure_id": struct_id
            })

        flash("Votre structure a été enregistrée avec succès ! Elle est en attente de validation par le Super Administrateur.", "success")
        return redirect(url_for('auth.login'))

    return render_template('inscription_structure.html')