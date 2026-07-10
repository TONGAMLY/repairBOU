from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify
from bson import ObjectId
from utils.db import db, utilisateurs, structures, rendezvous, fiches_reparation, notifications, factures
from datetime import datetime, timedelta
import bcrypt
import os
from werkzeug.utils import secure_filename

def log_action(utilisateur, action, details=None):
    db["logs_activite"].insert_one({
        "date": datetime.now().strftime("%d/%m/%Y"),
        "heure": datetime.now().strftime("%H:%M"),
        "utilisateur": utilisateur,
        "action": action,
        "details": details or {}
    })

def generer_numero_dossier():
    db["compteurs"].update_one(
        {"_id": "numero_dossier"},
        {"$inc": {"sequence": 1}},
        upsert=True
    )
    doc = db["compteurs"].find_one({"_id": "numero_dossier"})
    seq = doc["sequence"]
    current_year = datetime.now().year
    return f"RB-{current_year}-{seq:06d}"

def ajouter_historique_rdv(rdv_id_ou_doc, action, utilisateur="Système"):
    rdv_id = rdv_id_ou_doc if isinstance(rdv_id_ou_doc, (str, ObjectId)) else rdv_id_ou_doc.get('_id')
    now_str = datetime.now().strftime("%d/%m/%Y %H:%M")
    rendezvous.update_one(
        {"_id": ObjectId(rdv_id)},
        {"$push": {
            "historique": {
                "date": now_str,
                "utilisateur": utilisateur,
                "action": action
            }
        }}
    )

def _parse_heure(heure_str):
    if not heure_str or not isinstance(heure_str, str):
        return 0, 0
    clean = heure_str.strip().lower().replace('h', ':')
    try:
        parts = clean.split(':')
        hour = int(parts[0])
        minute = int(parts[1]) if len(parts) > 1 else 0
        return hour, minute
    except Exception:
        return 0, 0

def _get_rdv_datetime(rdv):
    dt = _parse_date_for_creneau(rdv.get('date'))
    if not dt:
        return None
    hour, minute = _parse_heure(rdv.get('heure'))
    return dt.replace(hour=hour, minute=minute, second=0, microsecond=0)

def migrer_base_de_donnees():
    try:
        if db["compteurs"].find_one({"_id": "numero_dossier"}) is None:
            count = rendezvous.count_documents({})
            db["compteurs"].insert_one({"_id": "numero_dossier", "sequence": count})
        
        for rdv in rendezvous.find({"numero_dossier": {"$exists": False}}):
            num = generer_numero_dossier()
            historique = rdv.get('historique', []) or []
            if not historique:
                historique.append({
                    "date": rdv.get('dateCreation') or datetime.now().strftime("%d/%m/%Y %H:%M"),
                    "utilisateur": "Client",
                    "action": "Rendez-vous créé (En attente)"
                })
            rendezvous.update_one(
                {"_id": rdv["_id"]},
                {"$set": {"numero_dossier": num, "historique": historique}}
            )
        print("✅ Migration de la base de données terminée avec succès.")
    except Exception as e:
        print("⚠️ Erreur lors de la migration :", e)

def verifier_rendezvous_reminders():
    now = datetime.now()
    actifs = list(rendezvous.find({
        "statut": {"$in": ["En attente", "Rendez-vous confirmé", "Présence confirmée", "Report demandé", "Confirmé"]}
    }))

    for rdv in actifs:
        rdv_dt = _get_rdv_datetime(rdv)
        if not rdv_dt:
            continue
        
        rdv_id = str(rdv['_id'])
        client_id = rdv.get('client_id')
        num_dossier = rdv.get('numero_dossier', '—')
        appareil = rdv.get('appareil', '—')
        date_str = rdv.get('date')
        heure_str = rdv.get('heure')
        statut = rdv.get('statut')
        structure_id = rdv.get('structure_id')

        # 1. Rappel 24h
        if now <= rdv_dt <= now + timedelta(hours=24):
            if not rdv.get('rappel_24h_envoye'):
                if client_id:
                    msg = f"🔔 [Rappel] Votre rendez-vous [Dossier {num_dossier}] pour votre {appareil} est prévu le {date_str} à {heure_str} (dans 24 heures)."
                    notifications.insert_one({
                        "destinataire_id": client_id,
                        "message": msg,
                        "date": now.strftime("%d/%m/%Y %H:%M"),
                        "type": "rappel",
                        "lu": False,
                        "rdv_id": rdv_id
                    })
                    ajouter_historique_rdv(rdv_id, "Client notifié (rappel 24h)", "Système")
                rendezvous.update_one({"_id": rdv["_id"]}, {"$set": {"rappel_24h_envoye": True}})

        # 2. Rappel 1h
        if now <= rdv_dt <= now + timedelta(hours=1):
            if not rdv.get('rappel_1h_envoye'):
                if client_id:
                    msg = f"🔔 [Rappel urgent] Votre rendez-vous [Dossier {num_dossier}] pour votre {appareil} est prévu dans 1 heure (à {heure_str})."
                    notifications.insert_one({
                        "destinataire_id": client_id,
                        "message": msg,
                        "date": now.strftime("%d/%m/%Y %H:%M"),
                        "type": "rappel",
                        "lu": False,
                        "rdv_id": rdv_id
                    })
                    ajouter_historique_rdv(rdv_id, "Client notifié (rappel 1h)", "Système")
                rendezvous.update_one({"_id": rdv["_id"]}, {"$set": {"rappel_1h_envoye": True}})

        # 3. Absence automatique (30 minutes de retard)
        if rdv_dt + timedelta(minutes=30) < now:
            rendezvous.update_one(
                {"_id": rdv["_id"]},
                {"$set": {"statut": "Absent"}}
            )
            ajouter_historique_rdv(rdv_id, "Non honoré - Client absent", "Système")
            
            if client_id:
                notifications.insert_one({
                    "destinataire_id": client_id,
                    "message": f"❌ Votre rendez-vous du {date_str} à {heure_str} [Dossier {num_dossier}] a été marqué comme 'Absent' car vous ne vous êtes pas présenté après 30 minutes.",
                    "date": now.strftime("%d/%m/%Y %H:%M"),
                    "type": "absence",
                    "lu": False,
                    "rdv_id": rdv_id
                })
            
            if structure_id:
                secretaires = list(utilisateurs.find({
                    "role": "secretaire",
                    **_structure_query(structure_id)
                }))
                for sec in secretaires:
                    notifications.insert_one({
                        "destinataire_id": str(sec['_id']),
                        "message": f"❌ Le rendez-vous du client [Dossier {num_dossier}] prévu le {date_str} à {heure_str} a été automatiquement marqué comme 'Absent'.",
                        "date": now.strftime("%d/%m/%Y %H:%M"),
                        "type": "absence",
                        "lu": False,
                        "rdv_id": rdv_id
                    })

import threading
import time

def start_appointment_scheduler():
    migrer_base_de_donnees()
    
    def run_scheduler():
        time.sleep(5)
        while True:
            try:
                verifier_rendezvous_reminders()
            except Exception as e:
                print("⚠️ Erreur dans le planificateur de rendez-vous :", e)
            time.sleep(30)

    t = threading.Thread(target=run_scheduler, daemon=True)
    t.start()

start_appointment_scheduler()

dashboard_bp = Blueprint('dashboard', __name__, url_prefix='/dashboard')

UPLOAD_FOLDER = os.path.join('static', 'uploads', 'profils')
EXTENSIONS_AUTORISEES = {'png', 'jpg', 'jpeg', 'gif'}


def extension_autorisee(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in EXTENSIONS_AUTORISEES


def utilisateur_connecte():
    if 'utilisateur_id' not in session:
        return None
    return utilisateurs.find_one({"_id": ObjectId(session['utilisateur_id'])})


def _normalize_structure_id(value):
    if value is None:
        return None
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, str):
        return value.strip()
    return str(value)


def _resolve_structure_doc(structure_id):
    sid = _normalize_structure_id(structure_id)
    if not sid:
        return None
    try:
        return structures.find_one({"_id": ObjectId(sid)})
    except Exception:
        return structures.find_one({"_id": sid})


def _structure_field_query(field_name, value):
    sid = _normalize_structure_id(value)
    if not sid:
        return {}
    try:
        oid = ObjectId(sid)
    except Exception:
        return {field_name: sid}
    return {"$or": [{field_name: sid}, {field_name: oid}, {field_name: str(oid)}]}


def _structure_query(value):
    return _structure_field_query("structure_id", value)


def _json_safe(value):
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, datetime):
        return value.strftime('%d/%m/%Y %H:%M')
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    return value


def _parse_date_for_creneau(date_str):
    if not date_str or not isinstance(date_str, str):
        return None
    try:
        if '-' in date_str:
            return datetime.strptime(date_str, '%Y-%m-%d')
        return datetime.strptime(date_str, '%d/%m/%Y')
    except ValueError:
        try:
            return datetime.fromisoformat(date_str)
        except Exception:
            return None


def _is_date_passee(date_str):
    date_obj = _parse_date_for_creneau(date_str)
    if not date_obj:
        return False
    return date_obj.date() < datetime.now().date()


def structure_connectee():
    user = utilisateur_connecte()
    if not user or user['role'] != 'structure_admin':
        return None, None
    structure = _resolve_structure_doc(user.get('structure_id'))
    return user, structure


# ─────────────────────────── CLIENT ───────────────────────────

@dashboard_bp.route('/client/accueil')
def client_accueil():
    user = utilisateur_connecte()
    if not user or user['role'] != 'client':
        return redirect(url_for('auth.login'))

    structure = None
    if user.get('structurePreferee_id'):
        structure = structures.find_one({"_id": ObjectId(user['structurePreferee_id'])})

    couleur_accent = structure['couleurAccent'] if structure and 'couleurAccent' in structure else "#0891b2"
    services_structure = structure.get('services', []) if structure else []
    expertise_texte = structure.get('expertise', '') if structure else ''

    return render_template(
        'structure_accueil.html',
        user=user,
        structure=structure,
        couleur_accent=couleur_accent,
        services_structure=services_structure,
        expertise_texte=expertise_texte
    )


@dashboard_bp.route('/client')
def client():
    user = utilisateur_connecte()
    if not user or user['role'] != 'client':
        return redirect(url_for('auth.login'))

    structure = None
    if user.get('structurePreferee_id'):
        structure = structures.find_one({"_id": ObjectId(user['structurePreferee_id'])})

    couleur_accent = structure['couleurAccent'] if structure and 'couleurAccent' in structure else "#0891b2"
    services_structure = structure.get('services', []) if structure else []
    expertise_texte = structure.get('expertise', '') if structure else ''

    mes_rdv = list(rendezvous.find({"client_id": str(user['_id'])}).sort("date", -1))
    mes_notifications = list(notifications.find({"destinataire_id": str(user['_id'])}).sort("date", -1))

    creneaux_libres = []
    if structure and 'creneaux' in structure:
        creneaux_libres = [c for c in structure['creneaux'] if not _is_date_passee(c.get('date')) and c.get('heure')]

    return render_template(
        'dashboard_client.html',
        user=user,
        structure=structure,
        rendezvous_list=mes_rdv,
        notifications_list=mes_notifications,
        creneaux=creneaux_libres,
        couleur_accent=couleur_accent,
        services_structure=services_structure,
        expertise_texte=expertise_texte
    )


@dashboard_bp.route('/client/profil', methods=['POST'])
def modifier_profil():
    user = utilisateur_connecte()
    if not user:
        return redirect(url_for('auth.login'))

    nom = request.form.get('nom', '').strip()
    prenom = request.form.get('prenom', '').strip()
    telephone = request.form.get('telephone', '').strip()

    utilisateurs.update_one(
        {"_id": user['_id']},
        {"$set": {"nom": nom, "prenom": prenom, "telephone": telephone}}
    )
    session['nom'] = nom
    flash("Profil mis à jour avec succès.", "success")
    return redirect(url_for('dashboard.client'))


@dashboard_bp.route('/client/photo', methods=['POST'])
def modifier_photo():
    user = utilisateur_connecte()
    if not user:
        return redirect(url_for('auth.login'))

    fichier = request.files.get('photo')

    if not fichier or fichier.filename == '':
        flash("Veuillez sélectionner une image.", "error")
        return redirect(url_for('dashboard.client'))

    if not extension_autorisee(fichier.filename):
        flash("Format d'image non supporté (png, jpg, jpeg, gif uniquement).", "error")
        return redirect(url_for('dashboard.client'))

    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    nom_fichier = secure_filename(f"{user['_id']}_{fichier.filename}")
    chemin_complet = os.path.join(UPLOAD_FOLDER, nom_fichier)
    fichier.save(chemin_complet)

    chemin_relatif = f"uploads/profils/{nom_fichier}"
    utilisateurs.update_one({"_id": user['_id']}, {"$set": {"photo": chemin_relatif}})

    flash("Photo de profil mise à jour.", "success")
    return redirect(url_for('dashboard.client'))


@dashboard_bp.route('/client/motdepasse', methods=['POST'])
def modifier_motdepasse():
    user = utilisateur_connecte()
    if not user:
        return redirect(url_for('auth.login'))

    ancien_mdp = request.form.get('ancien_mdp', '')
    nouveau_mdp = request.form.get('nouveau_mdp', '')
    confirmer_mdp = request.form.get('confirmer_mdp', '')

    mdp_hash = user['motDePasse'].encode('utf-8')
    if not bcrypt.checkpw(ancien_mdp.encode('utf-8'), mdp_hash):
        flash("Ancien mot de passe incorrect.", "error")
        return redirect(url_for('dashboard.client'))

    if len(nouveau_mdp) < 6:
        flash("Le nouveau mot de passe doit contenir au moins 6 caractères.", "error")
        return redirect(url_for('dashboard.client'))

    if nouveau_mdp != confirmer_mdp:
        flash("Les mots de passe ne correspondent pas.", "error")
        return redirect(url_for('dashboard.client'))

    nouveau_hash = bcrypt.hashpw(nouveau_mdp.encode('utf-8'), bcrypt.gensalt())
    utilisateurs.update_one({"_id": user['_id']}, {"$set": {"motDePasse": nouveau_hash.decode('utf-8')}})

    flash("Mot de passe modifié avec succès.", "success")
    return redirect(url_for('dashboard.client'))

@dashboard_bp.route('/technicien')
def technicien():
    user = utilisateur_connecte()
    if not user or user['role'] != 'technicien':
        return redirect(url_for('auth.login'))

    structure = _resolve_structure_doc(user.get('structure_id')) if user.get('structure_id') else None
    couleur_accent = structure.get('couleurAccent', '#0891b2') if structure else '#0891b2'
    technicien_id = str(user['_id'])

    mes_rdv = list(rendezvous.find({"technicien_id": technicien_id}).sort("date", 1))
    mes_notifications = list(notifications.find({"destinataire_id": technicien_id}).sort("date", -1))
    disponibilites = user.get('disponibilites', []) or []

    def _client_doc(rdv):
        return utilisateurs.find_one({"_id": ObjectId(rdv['client_id'])}) if rdv.get('client_id') else None

    clients_rows = []
    reparations_rows = []
    historique_reparations = []
    historique_rendezvous = []
    today = datetime.now().strftime('%d/%m/%Y')

    for rdv in mes_rdv:
        client = _client_doc(rdv)
        client_nom = f"{client.get('prenom', '')} {client.get('nom', '')}".strip() if client else 'Client inconnu'
        telephone = client.get('telephone', '—') if client else '—'
        type_appareil = rdv.get('service') or rdv.get('appareil') or '—'
        marque = rdv.get('marque', '—')
        modele = rdv.get('modele', rdv.get('appareil', '—'))
        statut = rdv.get('statut', 'En attente')
        date_depot = rdv.get('dateCreation') or rdv.get('date') or '—'
        priorite = rdv.get('priorite', 'Normale')

        clients_rows.append({
            'client_nom': client_nom,
            'telephone': telephone,
            'appareil': type_appareil,
            'date_depot': date_depot,
            'statut': statut,
            'rdv_id': str(rdv['_id'])
        })

        reparations_rows.append({
            'client_nom': client_nom,
            'telephone': telephone,
            'type': type_appareil,
            'marque': marque,
            'modele': modele,
            'panne': rdv.get('descriptionPanne', '—'),
            'dateDepot': date_depot,
            'priorite': priorite,
            'statut': statut,
            'rdv_id': str(rdv['_id'])
        })

        historique_rendezvous.append({
            'client_nom': client_nom,
            'date': rdv.get('date', date_depot),
            'heure': rdv.get('heure', '—'),
            'type': type_appareil,
            'statut': statut,
            'rdv_id': str(rdv['_id'])
        })

        if statut in {'Réparation terminée', 'Prêt à être récupéré', 'Appareil récupéré'}:
            historique_reparations.append({
                'client_nom': client_nom,
                'type': type_appareil,
                'dateDepot': date_depot,
                'statut': statut,
                'rdv_id': str(rdv['_id'])
            })

    rdv_aujourd_hui = [rdv for rdv in mes_rdv if rdv.get('date') == today]
    reparations_en_cours = [rdv for rdv in mes_rdv if rdv.get('statut') == 'Réparation en cours']
    reparations_terminees = [rdv for rdv in mes_rdv if rdv.get('statut') == 'Réparation terminée']
    appareils_prets = [rdv for rdv in mes_rdv if rdv.get('statut') == 'Prêt à être récupéré']

    return render_template(
        'dashboard_technicien.html',
        user=user,
        structure=structure,
        couleur_accent=couleur_accent,
        clients_count=len({rdv.get('client_id') for rdv in mes_rdv if rdv.get('client_id')}),
        clients_rows=clients_rows,
        reparations_rows=reparations_rows,
        historique_reparations=historique_reparations,
        historique_rendezvous=historique_rendezvous,
        rdv_aujourd_hui=rdv_aujourd_hui,
        reparations_en_cours=reparations_en_cours,
        reparations_terminees=reparations_terminees,
        appareils_prets=appareils_prets,
        disponibilites=disponibilites,
        notifications=mes_notifications,
    )


@dashboard_bp.route('/technicien/reparation/<rdv_id>', methods=['GET', 'POST'])
def technicien_reparation_detail(rdv_id):
    user = utilisateur_connecte()
    if not user or user['role'] != 'technicien':
        return redirect(url_for('auth.login'))

    rdv = rendezvous.find_one({"_id": ObjectId(rdv_id), "technicien_id": str(user['_id'])})
    if not rdv:
        flash('Réparation introuvable ou non attribuée à ce technicien.', 'error')
        return redirect(url_for('dashboard.technicien'))

    structure = _resolve_structure_doc(user.get('structure_id')) if user.get('structure_id') else None
    couleur_accent = structure.get('couleurAccent', '#0891b2') if structure else '#0891b2'

    if request.method == 'POST':
        statut = request.form.get('statut', '').strip()
        cause_panne = request.form.get('cause_panne', '').strip()
        tests_realises = request.form.get('tests_realises', '').strip()
        resultat_obtenu = request.form.get('resultat_obtenu', '').strip()
        temps_reparation = request.form.get('temps_reparation', '').strip()
        observations = request.form.get('observations', '').strip()

        nom_pieces = request.form.getlist('piece_nom[]')
        qtes = request.form.getlist('piece_qte[]')
        prix = request.form.getlist('piece_prix[]')

        pieces = []
        for nom, qte, pu in zip(nom_pieces, qtes, prix):
            if nom.strip() or qte.strip() or pu.strip():
                try:
                    qte_val = int(qte.strip()) if qte.strip() else 0
                except ValueError:
                    qte_val = 0
                try:
                    pu_val = float(pu.strip().replace(',', '.')) if pu.strip() else 0.0
                except ValueError:
                    pu_val = 0.0
                pieces.append({
                    'nom': nom.strip(),
                    'quantite': qte_val,
                    'prix_unitaire': pu_val
                })

        diagnostic = rdv.get('diagnostic', {}) or {}
        if cause_panne:
            diagnostic['cause'] = cause_panne
        if tests_realises:
            diagnostic['tests'] = tests_realises
        if resultat_obtenu:
            diagnostic['resultat'] = resultat_obtenu

        mise_a_jour = {}
        if diagnostic:
            mise_a_jour['diagnostic'] = diagnostic
        if pieces:
            mise_a_jour['pieces_remplacees'] = pieces
        if temps_reparation:
            mise_a_jour['temps_reparation'] = temps_reparation
        if observations:
            mise_a_jour['observations'] = observations

        event_lines = []
        if statut and statut != rdv.get('statut'):
            mise_a_jour['statut'] = statut
            event_lines.append(f"Statut modifié : {statut}")

        historique = rdv.get('historique', []) or []
        if event_lines:
            historique.append({
                'date': datetime.now().strftime('%d/%m/%Y %H:%M'),
                'utilisateur': 'Technicien',
                'action': ' - '.join(event_lines)
            })
            mise_a_jour['historique'] = historique

        if mise_a_jour:
            rendezvous.update_one({"_id": rdv['_id']}, {"$set": mise_a_jour})

            client_document = utilisateurs.find_one({"_id": ObjectId(rdv['client_id'])}) if rdv.get('client_id') else None
            client_nom = f"{client_document.get('prenom', '')} {client_document.get('nom', '')}".strip() if client_document else 'client'

            # Auto-génération de la fiche de réparation et de la facture
            if statut in {'Réparation terminée', 'Prêt à être récupéré'}:
                # Calcul du coût des pièces
                pieces_cost = 0.0
                for p in pieces:
                    pieces_cost += p.get('quantite', 0) * p.get('prix_unitaire', 0.0)
                
                # Coût de la main d'œuvre forfaitaire
                labor_cost = 5000.0
                total_cost = labor_cost + pieces_cost
                
                # 1. Génération de la fiche
                actions_list = [
                    f"Cause de la panne : {cause_panne}" if cause_panne else None,
                    f"Tests réalisés : {tests_realises}" if tests_realises else None,
                    f"Résultat : {resultat_obtenu}" if resultat_obtenu else None,
                    f"Observations : {observations}" if observations else None
                ]
                actions_str = " | ".join([a for a in actions_list if a])
                
                fiche_doc = {
                    "structure_id": user.get('structure_id'),
                    "client_id": rdv.get('client_id'),
                    "technicien_id": str(user['_id']),
                    "rdv_id": str(rdv['_id']),
                    "appareil": rdv.get('appareil', '—'),
                    "descriptionPanne": rdv.get('descriptionPanne', '—'),
                    "date": datetime.now().strftime('%d/%m/%Y'),
                    "duree": temps_reparation or "1h",
                    "prix": total_cost,
                    "actions_faites": actions_str or "Réparation terminée avec succès.",
                    "numero_dossier": rdv.get('numero_dossier')
                }
                fiches_reparation.update_one(
                    {"rdv_id": str(rdv['_id'])},
                    {"$set": fiche_doc},
                    upsert=True
                )
                
                # 2. Génération de la facture
                facture_doc = {
                    "structure_id": user.get('structure_id'),
                    "client_id": rdv.get('client_id'),
                    "rdv_id": str(rdv['_id']),
                    "main_oeuvre": labor_cost,
                    "pieces_remplacees": pieces_cost,
                    "total": total_cost,
                    "date_generation": datetime.now().strftime('%d/%m/%Y %H:%M'),
                    "statut": "Émise",
                    "numero_dossier": rdv.get('numero_dossier')
                }
                factures.update_one(
                    {"rdv_id": str(rdv['_id'])},
                    {"$set": facture_doc},
                    upsert=True
                )

            num_dossier = rdv.get('numero_dossier', '—')

            # Notification à la secrétaire
            if statut in {'Réparation en cours', 'En attente de pièces', 'Réparation terminée', 'Prêt à être récupéré'}:
                secretaires = list(utilisateurs.find({"role": "secretaire", **_structure_query(user.get('structure_id'))}))
                for secretaire in secretaires:
                    message = {
                        'Réparation en cours': f"Le technicien a lancé la réparation du client {client_nom}.",
                        'En attente de pièces': f"La réparation du client {client_nom} est en attente de pièces.",
                        'Réparation terminée': f"La réparation du client {client_nom} est terminée et prête à être récupérée.",
                        'Prêt à être récupéré': f"Le technicien a terminé la réparation et l'appareil de {client_nom} est prêt à être récupéré."
                    }.get(statut)
                    if message:
                        full_message = f"[{num_dossier}] {message}"
                        notifications.insert_one({
                            'destinataire_id': str(secretaire['_id']),
                            'message': full_message,
                            'date': datetime.now().strftime('%d/%m/%Y %H:%M'),
                            'type': 'technicien-notification',
                            'lu': False,
                            'rdv_id': str(rdv['_id']),
                            'client_id': rdv.get('client_id')
                        })

            # Notification au client
            if rdv.get('client_id'):
                client_messages = {
                    'Réparation en cours': ('Votre réparation est maintenant en cours.', 'mise-à-jour'),
                    'Réparation terminée': ('Votre réparation est terminée.', 'mise-à-jour'),
                    'Prêt à être récupéré': ('Votre appareil est prêt à être récupéré.', 'pret-recuperer'),
                }
                msg, notif_type = client_messages.get(statut, (None, None))
                if msg:
                    full_client_msg = f"[{num_dossier}] {msg}"
                    notifications.insert_one({
                        'destinataire_id': rdv['client_id'],
                        'message': full_client_msg,
                        'date': datetime.now().strftime('%d/%m/%Y %H:%M'),
                        'type': notif_type,
                        'lu': False,
                        'rdv_id': str(rdv['_id'])
                    })
                    ajouter_historique_rdv(rdv['_id'], "Client notifié", "Système")

            flash('Fiche de réparation mise à jour.', 'success')
            return redirect(url_for('dashboard.technicien_reparation_detail', rdv_id=rdv_id))

    client = utilisateurs.find_one({"_id": ObjectId(rdv['client_id'])}) if rdv.get('client_id') else {}
    rdv_view = {
        'rdv_id': str(rdv['_id']),
        'type': rdv.get('service') or rdv.get('appareil') or '—',
        'marque': rdv.get('marque', '—'),
        'modele': rdv.get('modele', rdv.get('appareil', '—')),
        'numero_serie': rdv.get('numero_serie', '—'),
        'panne': rdv.get('descriptionPanne', '—'),
        'dateDepot': rdv.get('dateCreation') or rdv.get('date') or '—',
        'statut': rdv.get('statut', 'En attente'),
        'diagnostic': rdv.get('diagnostic', {}) or {},
        'temps_reparation': rdv.get('temps_reparation', ''),
        'observations': rdv.get('observations', ''),
        'pieces_remplacees': rdv.get('pieces_remplacees', []) or [],
        'historique': rdv.get('historique', []) or []
    }
    client_view = {
        'nom': f"{client.get('prenom', '')} {client.get('nom', '')}".strip() if client else 'Client inconnu',
        'telephone': client.get('telephone', '—') if client else '—',
        'adresse': client.get('adresse', '—') if client else '—'
    }

    return render_template(
        'technicien_reparation_detail.html',
        user=user,
        structure=structure,
        couleur_accent=couleur_accent,
        rdv=rdv_view,
        client=client_view
    )


@dashboard_bp.route('/technicien/disponibilite/modification', methods=['POST'])
def demander_modification_disponibilite():
    user = utilisateur_connecte()
    if not user or user['role'] != 'technicien':
        return redirect(url_for('auth.login'))

    demande = request.form.get('demande_modification', '').strip()
    if demande:
        secretaires = list(utilisateurs.find({"role": "secretaire", **_structure_query(user.get('structure_id'))}))
        for secretaire in secretaires:
            notifications.insert_one({
                'destinataire_id': str(secretaire['_id']),
                'message': f"Demande de modification de disponibilité du technicien {user.get('prenom', '')} {user.get('nom', '')} : {demande}",
                'date': datetime.now().strftime('%d/%m/%Y %H:%M'),
                'type': 'demande-disponibilite',
                'lu': False,
                'technicien_id': str(user['_id'])
            })
        flash('Votre demande a été transmise à la secrétaire.', 'success')
    else:
        flash('Veuillez préciser votre demande de modification.', 'error')
    return redirect(url_for('dashboard.technicien'))


@dashboard_bp.route('/technicien/profil', methods=['POST'])
def modifier_profil_technicien():
    user = utilisateur_connecte()
    if not user or user['role'] != 'technicien':
        return redirect(url_for('auth.login'))

    telephone = request.form.get('telephone', '').strip()
    adresse = request.form.get('adresse', '').strip()

    utilisateurs.update_one({"_id": user['_id']}, {"$set": {"telephone": telephone, "adresse": adresse}})
    flash('Profil mis à jour avec succès.', 'success')
    return redirect(url_for('dashboard.technicien'))


@dashboard_bp.route('/technicien/photo', methods=['POST'])
def modifier_photo_technicien():
    user = utilisateur_connecte()
    if not user or user['role'] != 'technicien':
        return redirect(url_for('auth.login'))

    fichier = request.files.get('photo')
    if not fichier or fichier.filename == '':
        flash('Veuillez sélectionner une image.', 'error')
        return redirect(url_for('dashboard.technicien'))

    if not extension_autorisee(fichier.filename):
        flash('Format non supporté (png, jpg, jpeg, gif).', 'error')
        return redirect(url_for('dashboard.technicien'))

    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    nom_fichier = secure_filename(f"{user['_id']}_{fichier.filename}")
    chemin_complet = os.path.join(UPLOAD_FOLDER, nom_fichier)
    fichier.save(chemin_complet)
    chemin_relatif = f"uploads/profils/{nom_fichier}"

    utilisateurs.update_one({"_id": user['_id']}, {"$set": {"photo": chemin_relatif}})
    flash('Photo de profil mise à jour.', 'success')
    return redirect(url_for('dashboard.technicien'))


@dashboard_bp.route('/technicien/motdepasse', methods=['POST'])
def modifier_motdepasse_technicien():
    user = utilisateur_connecte()
    if not user or user['role'] != 'technicien':
        return redirect(url_for('auth.login'))

    ancien_mdp = request.form.get('ancien_mdp', '')
    nouveau_mdp = request.form.get('nouveau_mdp', '')
    confirmer_mdp = request.form.get('confirmer_mdp', '')

    if not bcrypt.checkpw(ancien_mdp.encode('utf-8'), user['motDePasse'].encode('utf-8')):
        flash('Ancien mot de passe incorrect.', 'error')
        return redirect(url_for('dashboard.technicien'))
    if len(nouveau_mdp) < 6:
        flash('Le nouveau mot de passe doit contenir au moins 6 caractères.', 'error')
        return redirect(url_for('dashboard.technicien'))
    if nouveau_mdp != confirmer_mdp:
        flash('Les mots de passe ne correspondent pas.', 'error')
        return redirect(url_for('dashboard.technicien'))

    nouveau_hash = bcrypt.hashpw(nouveau_mdp.encode('utf-8'), bcrypt.gensalt())
    utilisateurs.update_one({"_id": user['_id']}, {"$set": {"motDePasse": nouveau_hash.decode('utf-8')}})
    flash('Mot de passe modifié avec succès.', 'success')
    return redirect(url_for('dashboard.technicien'))

@dashboard_bp.route('/client/rendezvous', methods=['POST'])
def prendre_rendezvous():
    user = utilisateur_connecte()
    if not user:
        return redirect(url_for('auth.login'))

    panne = request.form.get('panne', '').strip()
    appareil = request.form.get('appareil', '').strip()
    service_choisi = request.form.get('service_choisi', '')
    date_choisie = request.form.get('date_creneau')
    heure_choisie = request.form.get('heure_creneau')

    if not panne or not appareil or not date_choisie or not heure_choisie:
        flash("Veuillez remplir tous les champs et choisir un créneau.", "error")
        return redirect(url_for('dashboard.client'))

    structure_id = user.get('structurePreferee_id')
    numero_dossier = generer_numero_dossier()
    now_str = datetime.now().strftime("%d/%m/%Y %H:%M")

    nouveau_rdv = {
        "client_id": str(user['_id']),
        "structure_id": structure_id,
        "technicien_id": None,
        "date": date_choisie,
        "heure": heure_choisie,
        "appareil": appareil,
        "service": service_choisi,
        "descriptionPanne": panne,
        "statut": "En attente",
        "dateCreation": now_str,
        "numero_dossier": numero_dossier,
        "historique": [{
            "date": now_str,
            "utilisateur": "Client",
            "action": "Rendez-vous créé (En attente)"
        }]
    }
    rdv_insere = rendezvous.insert_one(nouveau_rdv)
    rdv_id = str(rdv_insere.inserted_id)

    structures.update_one(
        {"_id": ObjectId(structure_id), "creneaux.date": date_choisie, "creneaux.heure": heure_choisie},
        {"$set": {"creneaux.$.disponible": False}}
    )

    # Notification au client
    notifications.insert_one({
        "destinataire_id": str(user['_id']),
        "message": f"[{numero_dossier}] Votre rendez-vous du {date_choisie} à {heure_choisie} a été enregistré et est en attente de confirmation.",
        "date": now_str,
        "type": "rendez-vous",
        "lu": False,
        "rdv_id": rdv_id
    })

    # Notification aux secrétaires de la structure
    secretaires = list(utilisateurs.find({
        "role": "secretaire",
        **_structure_query(structure_id)
    }))
    for secretaire in secretaires:
        notifications.insert_one({
            "destinataire_id": str(secretaire['_id']),
            "message": f"[{numero_dossier}] Nouveau rendez-vous : {user.get('prenom')} {user.get('nom')} — Appareil : {appareil} — Panne : {panne} — Date : {date_choisie} à {heure_choisie}.",
            "date": now_str,
            "type": "nouveau-rdv",
            "lu": False,
            "client_nom": f"{user.get('prenom')} {user.get('nom')}",
            "appareil": appareil,
            "panne": panne,
            "date_rdv": date_choisie,
            "heure_rdv": heure_choisie
        })

    flash("Rendez-vous pris avec succès ! Vous recevrez une confirmation.", "success")
    return redirect(url_for('dashboard.client'))


@dashboard_bp.route('/client/rendezvous/confirmer/<rdv_id>', methods=['POST'])
def client_confirmer_rdv(rdv_id):
    user = utilisateur_connecte()
    if not user or user['role'] != 'client':
        return redirect(url_for('auth.login'))
        
    rdv = rendezvous.find_one({"_id": ObjectId(rdv_id), "client_id": str(user['_id'])})
    if not rdv:
        flash("Rendez-vous introuvable.", "error")
        return redirect(url_for('dashboard.client'))

    if rdv.get('statut') not in ['En attente', 'Rendez-vous confirmé', 'Report demandé', 'Confirmé']:
        flash("Impossible de confirmer ce rendez-vous dans son statut actuel.", "error")
        return redirect(url_for('dashboard.client'))

    rendezvous.update_one(
        {"_id": ObjectId(rdv_id)},
        {"$set": {"statut": "Présence confirmée"}}
    )
    ajouter_historique_rdv(rdv_id, "Présence confirmée", "Client")
    
    # Notification à la secrétaire
    secretaires = list(utilisateurs.find({
        "role": "secretaire",
        **_structure_query(rdv.get('structure_id'))
    }))
    for sec in secretaires:
        notifications.insert_one({
            "destinataire_id": str(sec['_id']),
            "message": f"✅ Le client {user.get('prenom')} {user.get('nom')} a confirmé sa présence pour le rendez-vous [Dossier {rdv.get('numero_dossier')}] du {rdv.get('date')} à {rdv.get('heure')}.",
            "date": datetime.now().strftime("%d/%m/%Y %H:%M"),
            "type": "presence-confirmee",
            "lu": False,
            "rdv_id": rdv_id
        })
        
    flash("Présence confirmée avec succès !", "success")
    return redirect(url_for('dashboard.client'))


@dashboard_bp.route('/client/rendezvous/annuler/<rdv_id>', methods=['POST'])
def client_annuler_rdv(rdv_id):
    user = utilisateur_connecte()
    if not user or user['role'] != 'client':
        return redirect(url_for('auth.login'))
        
    rdv = rendezvous.find_one({"_id": ObjectId(rdv_id), "client_id": str(user['_id'])})
    if not rdv:
        flash("Rendez-vous introuvable.", "error")
        return redirect(url_for('dashboard.client'))

    if rdv.get('statut') not in ['En attente', 'Rendez-vous confirmé', 'Report demandé', 'Présence confirmée', 'Confirmé']:
        flash("Impossible d'annuler ce rendez-vous dans son statut actuel.", "error")
        return redirect(url_for('dashboard.client'))

    # Libérer le créneau
    structures.update_one(
        {"_id": ObjectId(rdv['structure_id']), "creneaux.date": rdv['date'], "creneaux.heure": rdv['heure']},
        {"$set": {"creneaux.$.disponible": True}}
    )

    rendezvous.update_one(
        {"_id": ObjectId(rdv_id)},
        {"$set": {"statut": "Annulé"}}
    )
    ajouter_historique_rdv(rdv_id, "Rendez-vous annulé", "Client")

    # Notification à la secrétaire
    secretaires = list(utilisateurs.find({
        "role": "secretaire",
        **_structure_query(rdv.get('structure_id'))
    }))
    for sec in secretaires:
        notifications.insert_one({
            "destinataire_id": str(sec['_id']),
            "message": f"❌ Le client {user.get('prenom')} {user.get('nom')} a annulé son rendez-vous [Dossier {rdv.get('numero_dossier')}] prévu le {rdv.get('date')} à {rdv.get('heure')}.",
            "date": datetime.now().strftime("%d/%m/%Y %H:%M"),
            "type": "annulation-rdv",
            "lu": False,
            "rdv_id": rdv_id
        })
        
    flash("Rendez-vous annulé avec succès.", "success")
    return redirect(url_for('dashboard.client'))


@dashboard_bp.route('/client/rendezvous/reporter/<rdv_id>', methods=['POST'])
def client_reporter_rdv(rdv_id):
    user = utilisateur_connecte()
    if not user or user['role'] != 'client':
        return redirect(url_for('auth.login'))
        
    rdv = rendezvous.find_one({"_id": ObjectId(rdv_id), "client_id": str(user['_id'])})
    if not rdv:
        flash("Rendez-vous introuvable.", "error")
        return redirect(url_for('dashboard.client'))

    if rdv.get('statut') not in ['En attente', 'Rendez-vous confirmé', 'Report demandé', 'Présence confirmée', 'Confirmé']:
        flash("Impossible de reporter ce rendez-vous dans son statut actuel.", "error")
        return redirect(url_for('dashboard.client'))

    nouveau_creneau = request.form.get('nouveau_creneau', '').strip()
    if not nouveau_creneau or '|' not in nouveau_creneau:
        flash("Créneau invalide.", "error")
        return redirect(url_for('dashboard.client'))

    nouvelle_date, nouvelle_heure = nouveau_creneau.split('|')

    # Libérer l'ancien créneau
    structures.update_one(
        {"_id": ObjectId(rdv['structure_id']), "creneaux.date": rdv['date'], "creneaux.heure": rdv['heure']},
        {"$set": {"creneaux.$.disponible": True}}
    )

    # Réserver le nouveau créneau
    structures.update_one(
        {"_id": ObjectId(rdv['structure_id']), "creneaux.date": nouvelle_date, "creneaux.heure": nouvelle_heure},
        {"$set": {"creneaux.$.disponible": False}}
    )

    # Mettre à jour le rendez-vous
    rendezvous.update_one(
        {"_id": ObjectId(rdv_id)},
        {"$set": {
            "date": nouvelle_date,
            "heure": nouvelle_heure,
            "statut": "Report demandé",
            "rappel_24h_envoye": False,
            "rappel_1h_envoye": False
        }}
    )
    
    ajouter_historique_rdv(rdv_id, f"Report demandé pour le {nouvelle_date} à {nouvelle_heure}", "Client")

    # Notification aux secrétaires
    secretaires = list(utilisateurs.find({
        "role": "secretaire",
        **_structure_query(rdv.get('structure_id'))
    }))
    for sec in secretaires:
        notifications.insert_one({
            "destinataire_id": str(sec['_id']),
            "message": f"📅 Le client {user.get('prenom')} {user.get('nom')} a demandé le report de son rendez-vous [Dossier {rdv.get('numero_dossier')}] au {nouvelle_date} à {nouvelle_heure}.",
            "date": datetime.now().strftime("%d/%m/%Y %H:%M"),
            "type": "report-rdv",
            "lu": False,
            "rdv_id": rdv_id
        })
        
    flash(f"Demande de report enregistrée pour le {nouvelle_date} à {nouvelle_heure}.", "success")
    return redirect(url_for('dashboard.client'))


@dashboard_bp.route('/client/notification/lue/<notif_id>')
def marquer_notification_lue(notif_id):
    user = utilisateur_connecte()
    if not user or user['role'] != 'client':
        return redirect(url_for('auth.login'))
    notifications.update_one({"_id": ObjectId(notif_id), "destinataire_id": str(user['_id'])}, {"$set": {"lu": True}})
    return redirect(url_for('dashboard.client'))


@dashboard_bp.route('/secretaire/notification/lue/<notif_id>')
def secretaire_notification_lue(notif_id):
    user = utilisateur_connecte()
    if not user or user['role'] != 'secretaire':
        return redirect(url_for('auth.login'))
    notifications.update_one({"_id": ObjectId(notif_id), "destinataire_id": str(user['_id'])}, {"$set": {"lu": True}})
    return redirect(url_for('dashboard.secretaire'))


@dashboard_bp.route('/technicien/notification/lue/<notif_id>')
def technicien_notification_lue(notif_id):
    user = utilisateur_connecte()
    if not user or user['role'] != 'technicien':
        return redirect(url_for('auth.login'))
    notifications.update_one({"_id": ObjectId(notif_id), "destinataire_id": str(user['_id'])}, {"$set": {"lu": True}})
    return redirect(url_for('dashboard.technicien'))


@dashboard_bp.route('/notification/supprimer/<notif_id>', methods=['POST'])
def supprimer_notification(notif_id):
    user = utilisateur_connecte()
    if not user:
        return redirect(url_for('auth.login'))
    notifications.delete_one({"_id": ObjectId(notif_id), "destinataire_id": str(user['_id'])})
    return redirect(request.referrer or url_for('dashboard.client'))


@dashboard_bp.route('/client/notification/valider/<notif_id>', methods=['POST'])
def valider_notification_retrait(notif_id):
    user = utilisateur_connecte()
    if not user or user['role'] != 'client':
        return jsonify({"success": False, "error": "Non connecté"}), 401

    notif = notifications.find_one({"_id": ObjectId(notif_id), "destinataire_id": str(user['_id'])})
    if not notif:
        return jsonify({"success": False, "error": "Notification introuvable"}), 404

    rdv_id = notif.get('rdv_id')
    if rdv_id:
        rendezvous.update_one(
            {"_id": ObjectId(rdv_id)},
            {"$set": {"client_valide": True, "statut": "Prêt à être récupéré"}}
        )
        notifications.update_one(
            {"_id": ObjectId(notif_id)},
            {"$set": {"lu": True, "client_valide": True}}
        )

        rdv = rendezvous.find_one({"_id": ObjectId(rdv_id)})
        secretaires = list(utilisateurs.find({"role": "secretaire", **_structure_query(rdv.get('structure_id'))}))
        for sec in secretaires:
            notifications.insert_one({
                'destinataire_id': str(sec['_id']),
                'message': f"Le client {user.get('prenom')} {user.get('nom')} a validé le retrait pour l'appareil {rdv.get('appareil')}.",
                'date': datetime.now().strftime('%d/%m/%Y %H:%M'),
                'type': 'client-validation',
                'lu': False,
                'rdv_id': str(rdv['_id'])
            })

        if rdv.get('technicien_id'):
            notifications.insert_one({
                'destinataire_id': rdv.get('technicien_id'),
                'message': f"Le client {user.get('prenom')} {user.get('nom')} a validé le retrait du dispositif {rdv.get('appareil')}.",
                'date': datetime.now().strftime('%d/%m/%Y %H:%M'),
                'type': 'client-validation',
                'lu': False,
                'rdv_id': str(rdv['_id'])
            })
        return jsonify({"success": True})
@dashboard_bp.route('/client/notification/marquer-tout-lu', methods=['POST'])
def client_marquer_tout_lu():
    user = utilisateur_connecte()
    if not user or user['role'] != 'client':
        return jsonify({"success": False, "error": "Non connecté"}), 401
    notifications.update_many({"destinataire_id": str(user['_id']), "lu": False}, {"$set": {"lu": True}})
    return jsonify({"success": True})


@dashboard_bp.route('/api/client/notifications')
def api_client_notifications():
    user = utilisateur_connecte()
    if not user or user['role'] != 'client':
        return jsonify({"success": False, "error": "Non connecté"}), 401

    mes_notifications = list(notifications.find({"destinataire_id": str(user['_id'])}).sort("date", -1))
    safe_notifs = []
    for n in mes_notifications:
        safe_notifs.append({
            "_id": str(n['_id']),
            "message": n.get('message', ''),
            "date": n.get('date', ''),
            "lu": n.get('lu', False),
            "type": n.get('type', ''),
            "rdv_id": n.get('rdv_id', ''),
            "client_valide": n.get('client_valide', False)
        })
    return jsonify({"success": True, "notifications": safe_notifs})

@dashboard_bp.route('/api/secretaire/notifications')
def api_secretaire_notifications():
    user = utilisateur_connecte()
    if not user or user['role'] != 'secretaire':
        return jsonify({"success": False, "error": "Non connecté"}), 401
        
    mes_notifications = list(notifications.find({"destinataire_id": str(user['_id'])}).sort("date", -1))
    safe_notifs = []
    for n in mes_notifications:
        safe_notifs.append({
            "_id": str(n['_id']),
            "message": n.get('message', ''),
            "date": n.get('date', ''),
            "lu": n.get('lu', False),
            "type": n.get('type', ''),
            "client_nom": n.get('client_nom', ''),
            "appareil": n.get('appareil', ''),
            "panne": n.get('panne', ''),
            "date_rdv": n.get('date_rdv', ''),
            "heure_rdv": n.get('heure_rdv', '')
        })
    return jsonify({"success": True, "notifications": safe_notifs})

@dashboard_bp.route('/secretaire/notification/marquer-tout-lu', methods=['POST'])
def secretaire_marquer_tout_lu():
    user = utilisateur_connecte()
    if not user or user['role'] != 'secretaire':
        return jsonify({"success": False, "error": "Non connecté"}), 401
    notifications.update_many({"destinataire_id": str(user['_id']), "lu": False}, {"$set": {"lu": True}})
    return jsonify({"success": True})

@dashboard_bp.route('/api/technicien/notifications')
def api_technicien_notifications():
    user = utilisateur_connecte()
    if not user or user['role'] != 'technicien':
        return jsonify({"success": False, "error": "Non connecté"}), 401
        
    mes_notifications = list(notifications.find({"destinataire_id": str(user['_id'])}).sort("date", -1))
    safe_notifs = []
    for n in mes_notifications:
        safe_notifs.append({
            "_id": str(n['_id']),
            "message": n.get('message', ''),
            "date": n.get('date', ''),
            "lu": n.get('lu', False),
            "type": n.get('type', ''),
            "rdv_id": n.get('rdv_id', '')
        })
    return jsonify({"success": True, "notifications": safe_notifs})

@dashboard_bp.route('/technicien/notification/marquer-tout-lu', methods=['POST'])
def technicien_marquer_tout_lu():
    user = utilisateur_connecte()
    if not user or user['role'] != 'technicien':
        return jsonify({"success": False, "error": "Non connecté"}), 401
    notifications.update_many({"destinataire_id": str(user['_id']), "lu": False}, {"$set": {"lu": True}})
    return jsonify({"success": True})


# ─────────────────────────── SECRETAIRE ───────────────────────────

@dashboard_bp.route('/secretaire')
def secretaire():
    user = utilisateur_connecte()
    if not user or user['role'] != 'secretaire':
        return redirect(url_for('auth.login'))

    structure = _resolve_structure_doc(user.get('structure_id')) if user.get('structure_id') else None
    couleur_accent = structure.get('couleurAccent', '#0891b2') if structure else '#0891b2'

    structure_id = user.get('structure_id')
    
    # Automatique suppression des créneaux passés
    if structure:
        creneaux_initiaux = structure.get('creneaux', [])
        creneaux_actifs = [c for c in creneaux_initiaux if not _is_date_passee(c.get('date'))]
        if len(creneaux_actifs) != len(creneaux_initiaux):
            structures.update_one({"_id": structure['_id']}, {"$set": {"creneaux": creneaux_actifs}})
            structure['creneaux'] = creneaux_actifs

    mes_rdv = list(rendezvous.find(_structure_query(structure_id)).sort("date", 1)) if structure_id else []
    mes_notifications = list(notifications.find({"destinataire_id": str(user['_id'])}).sort("date", -1))

    techniciens = list(utilisateurs.find({"role": "technicien", **_structure_query(structure_id)})) if structure_id else []
    clients = list(utilisateurs.find({"role": "client", **_structure_field_query("structurePreferee_id", structure_id)})) if structure_id else []
    creneaux_structure = structure.get('creneaux', []) if structure else []
    creneaux_structure = [c for c in creneaux_structure if not _is_date_passee(c.get('date'))]
    creneaux_structure = sorted(creneaux_structure, key=lambda c: (_parse_date_for_creneau(c.get('date')) or datetime.max, c.get('heure', '')))
    factures_raw = list(factures.find(_structure_query(structure_id)).sort("date_generation", -1)) if structure_id else []
    
    # Résolution des fiches de réparation
    fiches_raw = list(fiches_reparation.find(_structure_query(structure_id))) if structure_id else []
    fiches = []
    for f in fiches_raw:
        f_dict = _json_safe(f)
        client_doc = utilisateurs.find_one({"_id": ObjectId(f.get('client_id'))}) if f.get('client_id') else None
        tech_doc = utilisateurs.find_one({"_id": ObjectId(f.get('technicien_id'))}) if f.get('technicien_id') else None
        f_dict['client_nom'] = f"{client_doc.get('prenom', '')} {client_doc.get('nom', '')}".strip() if client_doc else f.get('client_nom', 'Client inconnu')
        f_dict['technicien_nom'] = f"{tech_doc.get('prenom', '')} {tech_doc.get('nom', '')}".strip() if tech_doc else f.get('technicien_nom', '—')
        fiches.append(f_dict)

    clients_global = list(utilisateurs.find({"role": "client"}))
    clients_global_map = {str(c['_id']): f"{c.get('prenom', '')} {c.get('nom', '')}".strip() for c in clients_global}

    factures_structure = []
    for fact in factures_raw:
        fact_dict = _json_safe(fact)
        fact_dict['client_nom'] = clients_global_map.get(str(fact.get('client_id', '')), 'Client inconnu')
        factures_structure.append(fact_dict)

    current_month = datetime.now().strftime('%m/%Y')
    notifications_mois = [notif for notif in mes_notifications if str(notif.get('date', '')).endswith(current_month)]

    clients_map = {str(client['_id']): client for client in clients}
    techniciens_map = {str(tech['_id']): tech for tech in techniciens}

    rdv_affiches = []
    for rdv in mes_rdv:
        client_doc = clients_map.get(rdv.get('client_id'))
        technicien_doc = techniciens_map.get(str(rdv.get('technicien_id', ''))) if rdv.get('technicien_id') else None
        rdv_affiches.append({
            **rdv,
            'client_nom': f"{client_doc.get('prenom', '')} {client_doc.get('nom', '')}".strip() if client_doc else 'Client inconnu',
            'technicien_nom': f"{technicien_doc.get('prenom', '')} {technicien_doc.get('nom', '')}".strip() if technicien_doc else '—'
        })

    # Charge de travail = réparations en cours
    for tech in techniciens:
        tech['charge'] = sum(
            1 for rdv in mes_rdv
            if rdv.get('technicien_id') == str(tech['_id'])
            and rdv.get('statut') == 'Réparation en cours'
        )

    techniciens_disponibles = [tech for tech in techniciens if tech.get('charge', 0) == 0]

    # Séparer les actifs de l'historique
    rdv_actifs = [r for r in rdv_affiches if r.get('statut') != 'Appareil récupéré']
    rdv_historique = [r for r in rdv_affiches if r.get('statut') == 'Appareil récupéré']

    appareils = []
    for rdv in rdv_actifs:
        appareils.append({
            'client': rdv['client_nom'],
            'telephone': next((c.get('telephone', '—') for c in clients if str(c['_id']) == rdv.get('client_id')), '—'),
            'type': rdv.get('service', '—'),
            'dateDepot': rdv.get('dateCreation', '—'),
            'marque': '—',
            'modele': rdv.get('appareil', '—'),
            'statut': rdv.get('statut', 'En attente'),
            'details': rdv.get('descriptionPanne', '—'),
            'id': str(rdv['_id']),
        })

    aujourd_hui_dd = datetime.now().strftime('%d/%m/%Y')
    aujourd_hui_yyyy = datetime.now().strftime('%Y-%m-%d')
    rdv_aujourd_hui = [rdv for rdv in mes_rdv if rdv.get('date') in {aujourd_hui_dd, aujourd_hui_yyyy}]
    appareils_recus = [rdv for rdv in mes_rdv if rdv.get('statut') in {'Appareil reçu', 'Diagnostic effectué', 'Réparation en cours'}]
    reparations_en_cours = [rdv for rdv in mes_rdv if rdv.get('statut') == 'Réparation en cours']
    
    # Terminé et prêt ne filtrent plus par validation client, se mettent à jour avec les techniciens
    reparations_terminees = [rdv for rdv in mes_rdv if rdv.get('statut') in {'Réparation terminée', 'Prêt à être récupéré'}]
    appareils_prets = [rdv for rdv in mes_rdv if rdv.get('statut') == 'Prêt à être récupéré']

    actions_prioritaires = [
        'Attribuer un technicien aux nouveaux rendez-vous',
        'Informer les clients dont la réparation est prête',
        'Générer les factures de fin de réparation'
    ]

    return render_template(
        'dashboard_secretaire.html',
        user=user,
        structure=structure,
        couleur_accent=couleur_accent,
        rendezvous_list=rdv_actifs,
        rendezvous_historique=rdv_historique,
        notifications=mes_notifications,
        techniciens=techniciens,
        clients=clients,
        appareils=appareils,
        rdv_aujourd_hui=rdv_aujourd_hui,
        appareils_recus=appareils_recus,
        reparations_en_cours=reparations_en_cours,
        reparations_terminees=reparations_terminees,
        appareils_prets=appareils_prets,
        techniciens_disponibles=techniciens_disponibles,
        actions_prioritaires=actions_prioritaires,
        creneaux_structure=creneaux_structure,
        factures_structure=factures_structure,
        fiches_reparation_list=fiches,
        notifications_mois=notifications_mois,
        date_aujourdhui=datetime.now().strftime('%Y-%m-%d')
    )


@dashboard_bp.route('/secretaire/rendezvous/<rdv_id>', methods=['POST'])
def mettre_a_jour_rdv(rdv_id):
    user = utilisateur_connecte()
    if not user or user['role'] != 'secretaire':
        return redirect(url_for('auth.login'))

    nouveau_statut = request.form.get('statut', '').strip()
    technicien_id = request.form.get('technicien_id', '').strip()

    rdv = rendezvous.find_one({"_id": ObjectId(rdv_id)})
    if not rdv:
        flash("Rendez-vous introuvable.", "error")
        return redirect(url_for('dashboard.secretaire'))

    num_dossier = rdv.get('numero_dossier', '—')
    mise_a_jour = {}
    
    if nouveau_statut:
        mise_a_jour['statut'] = nouveau_statut
        if nouveau_statut == 'Appareil reçu':
            now_dt = datetime.now()
            mise_a_jour['date_depot_reel'] = now_dt.strftime("%d/%m/%Y")
            mise_a_jour['heure_depot_reel'] = now_dt.strftime("%H:%M")
            rdv_dt = _get_rdv_datetime(rdv)
            if rdv_dt:
                delta = now_dt - rdv_dt
                minutes = int(delta.total_seconds() / 60)
                if minutes > 0:
                    mise_a_jour['retard_minutes'] = minutes
                    mise_a_jour['retard_texte'] = f"{minutes} min"
                else:
                    mise_a_jour['retard_minutes'] = 0
                    mise_a_jour['retard_texte'] = "À l'heure"
            else:
                mise_a_jour['retard_texte'] = "À l'heure"
    
    if technicien_id:
        mise_a_jour['technicien_id'] = technicien_id
        tech_doc = utilisateurs.find_one({"_id": ObjectId(technicien_id)})
        tech_nom = f"{tech_doc.get('prenom', '')} {tech_doc.get('nom', '')}".strip() if tech_doc else "Inconnu"
        ajouter_historique_rdv(rdv_id, f"Technicien assigné : {tech_nom}", "Secrétaire")

    if mise_a_jour:
        rendezvous.update_one({"_id": ObjectId(rdv_id)}, {"$set": mise_a_jour})

        if nouveau_statut:
            ajouter_historique_rdv(rdv_id, f"Statut modifié : {nouveau_statut}", "Secrétaire")
            
            if rdv.get('client_id'):
                message_map = {
                    'Rendez-vous confirmé': ('Votre rendez-vous a été confirmé.', 'mise-à-jour'),
                    'Appareil reçu': ('Votre appareil a bien été enregistré par la secrétaire.', 'mise-à-jour'),
                    'Diagnostic effectué': ('Le diagnostic de votre appareil a été effectué.', 'mise-à-jour'),
                    'Réparation en cours': ('Votre réparation est maintenant en cours.', 'mise-à-jour'),
                    'Réparation terminée': ('Votre réparation est terminée.', 'mise-à-jour'),
                    'Prêt à être récupéré': ('Votre appareil est prêt à être récupéré.', 'pret-recuperer'),
                    'Appareil récupéré': ('Votre appareil a été récupéré.', 'retrait-confirme')
                }
                message, notif_type = message_map.get(nouveau_statut, (None, 'mise-à-jour'))
                if message:
                    full_message = f"[{num_dossier}] {message}"
                    notifications.insert_one({
                        'destinataire_id': rdv['client_id'],
                        'message': full_message,
                        'date': datetime.now().strftime('%d/%m/%Y %H:%M'),
                        'type': notif_type,
                        'lu': False,
                        'rdv_id': str(rdv['_id'])
                    })
                    ajouter_historique_rdv(rdv_id, "Client notifié", "Système")

    flash('Rendez-vous mis à jour avec succès.', 'success')
    return redirect(url_for('dashboard.secretaire'))


@dashboard_bp.route('/secretaire/rendezvous/retrait/<rdv_id>', methods=['POST'])
def confirmer_retrait(rdv_id):
    user = utilisateur_connecte()
    if not user or user['role'] != 'secretaire':
        return redirect(url_for('auth.login'))

    rendezvous.update_one(
        {"_id": ObjectId(rdv_id)},
        {"$set": {"statut": "Appareil récupéré"}}
    )
    
    ajouter_historique_rdv(rdv_id, "Statut modifié : Appareil récupéré", "Secrétaire")

    rdv = rendezvous.find_one({"_id": ObjectId(rdv_id)})
    if rdv:
        num_dossier = rdv.get('numero_dossier', '—')
        if rdv.get('client_id'):
            notifications.insert_one({
                'destinataire_id': rdv['client_id'],
                'message': f"[{num_dossier}] Votre appareil {rdv.get('appareil')} a été retiré avec succès. Merci de votre confiance !",
                'date': datetime.now().strftime('%d/%m/%Y %H:%M'),
                'type': 'retrait-confirme',
                'lu': False,
                'rdv_id': str(rdv['_id'])
            })
            ajouter_historique_rdv(rdv_id, "Client notifié", "Système")

    flash("Le retrait de l'appareil a été confirmé avec succès.", "success")
    return redirect(url_for('dashboard.secretaire'))


@dashboard_bp.route('/secretaire/facture', methods=['POST'])
def generer_facture():
    user = utilisateur_connecte()
    if not user or user['role'] != 'secretaire':
        return redirect(url_for('auth.login'))

    rdv_id = request.form.get('rdv_id', '').strip()
    main_oeuvre = request.form.get('main_oeuvre', '0').strip()
    pieces = request.form.get('pieces', '0').strip()

    try:
        main_oeuvre_val = float(main_oeuvre)
        pieces_val = float(pieces)
    except ValueError:
        flash('Montants invalides.', 'error')
        return redirect(url_for('dashboard.secretaire'))

    rdv = rendezvous.find_one({"_id": ObjectId(rdv_id)}) if rdv_id else None
    if not rdv:
        flash('Rendez-vous introuvable.', 'error')
        return redirect(url_for('dashboard.secretaire'))

    facture = {
        'structure_id': user.get('structure_id'),
        'client_id': rdv.get('client_id'),
        'rdv_id': str(rdv['_id']),
        'main_oeuvre': main_oeuvre_val,
        'pieces_remplacees': pieces_val,
        'total': main_oeuvre_val + pieces_val,
        'date_generation': datetime.now().strftime('%d/%m/%Y %H:%M'),
        'statut': 'Émise'
    }
    factures.insert_one(facture)

    flash('Facture générée avec succès.', 'success')
    return redirect(url_for('dashboard.secretaire'))


@dashboard_bp.route('/secretaire/api/details/<doc_type>/<doc_id>')
def get_detail(doc_type, doc_id):
    if doc_type == 'rdv':
        rdv = rendezvous.find_one({"_id": ObjectId(doc_id)})
        if not rdv:
            return jsonify({"error": "Introuvable"}), 404
        client = utilisateurs.find_one({"_id": ObjectId(rdv['client_id'])}) if rdv.get('client_id') else None
        tech = utilisateurs.find_one({"_id": ObjectId(rdv['technicien_id'])}) if rdv.get('technicien_id') else None
        return jsonify({
            "type": "rendezvous",
            "client": f"{client.get('prenom', '')} {client.get('nom', '')}".strip() if client else "Client inconnu",
            "telephone": client.get('telephone', '—') if client else '—',
            "appareil": rdv.get('appareil', '—'),
            "service": rdv.get('service', '—'),
            "panne": rdv.get('descriptionPanne', '—'),
            "date": rdv.get('date', '—'),
            "heure": rdv.get('heure', '—'),
            "technicien": f"{tech.get('prenom', '')} {tech.get('nom', '')}".strip() if tech else '—',
            "statut": rdv.get('statut', '—')
        })

    if doc_type == 'appareil':
        rdv = rendezvous.find_one({"_id": ObjectId(doc_id)})
        if not rdv:
            return jsonify({"error": "Introuvable"}), 404
        client = utilisateurs.find_one({"_id": ObjectId(rdv['client_id'])}) if rdv.get('client_id') else None
        return jsonify({
            "type": "appareil",
            "client": f"{client.get('prenom', '')} {client.get('nom', '')}".strip() if client else 'Client inconnu',
            "appareil": rdv.get('appareil', '—'),
            "service": rdv.get('service', '—'),
            "panne": rdv.get('descriptionPanne', '—'),
            "date": rdv.get('date', '—'),
            "heure": rdv.get('heure', '—'),
            "statut": rdv.get('statut', '—')
        })

    if doc_type == 'client':
        client = utilisateurs.find_one({"_id": ObjectId(doc_id)})
        if not client:
            return jsonify({"error": "Introuvable"}), 404
        return jsonify({
            "type": "client",
            "nom": f"{client.get('prenom', '')} {client.get('nom', '')}".strip(),
            "telephone": client.get('telephone', '—'),
            "email": client.get('email', '—'),
        })

    if doc_type == 'technicien':
        tech = utilisateurs.find_one({"_id": ObjectId(doc_id)})
        if not tech:
            return jsonify({"error": "Introuvable"}), 404
        return jsonify({
            "type": "technicien",
            "nom": f"{tech.get('prenom', '')} {tech.get('nom', '')}".strip(),
            "telephone": tech.get('telephone', '—'),
            "specialite": tech.get('specialite', '—'),
            "disponibilites": tech.get('disponibilites', []),
            "charge": sum(
                1 for rdv in rendezvous.find({"technicien_id": str(tech['_id'])})
                if rdv.get('statut') not in {'Réparation terminée', 'Appareil récupéré', 'Prêt à être récupéré'}
            )
        })

    if doc_type == 'fiche':
        fiche = fiches_reparation.find_one({"_id": ObjectId(doc_id)})
        if not fiche:
            return jsonify({"error": "Introuvable"}), 404
        client = utilisateurs.find_one({"_id": ObjectId(fiche.get('client_id'))}) if fiche.get('client_id') else None
        tech = utilisateurs.find_one({"_id": ObjectId(fiche.get('technicien_id'))}) if fiche.get('technicien_id') else None
        return jsonify({
            "type": "fiche",
            "client": f"{client.get('prenom', '')} {client.get('nom', '')}".strip() if client else "Client inconnu",
            "technicien": f"{tech.get('prenom', '')} {tech.get('nom', '')}".strip() if tech else "—",
            "appareil": fiche.get('appareil', '—'),
            "panne": fiche.get('descriptionPanne', '—'),
            "date": fiche.get('date', '—'),
            "duree": fiche.get('duree', '—'),
            "cout": fiche.get('prix', 0),
            "solutions": fiche.get('actions_faites', '—')
        })

    return jsonify({"error": "Type inconnu"}), 400


@dashboard_bp.route('/secretaire/creneaux', methods=['POST'])
def ajouter_creneaux():
    user = utilisateur_connecte()
    if not user or user['role'] != 'secretaire':
        return redirect(url_for('auth.login'))

    structure = structures.find_one({"_id": ObjectId(user['structure_id'])}) if user.get('structure_id') else None
    if not structure:
        flash("Aucune structure associée à ce compte.", "error")
        return redirect(url_for('dashboard.secretaire'))

    date_valeur = request.form.get('date', '').strip()
    heure_valeur = request.form.get('heure', '').strip()

    if not date_valeur or not heure_valeur:
        flash("Veuillez renseigner une date et une heure.", "error")
        return redirect(url_for('dashboard.secretaire'))

    nouveau_creneau = {
        "date": date_valeur,
        "heure": heure_valeur,
        "disponible": True
    }

    structures.update_one(
        {"_id": structure['_id']},
        {"$push": {"creneaux": nouveau_creneau}}
    )

    flash("Créneau ajouté avec succès.", "success")
    return redirect(url_for('dashboard.secretaire'))


# ─────────────────────────── ADMIN GÉNÉRAL ───────────────────────────

@dashboard_bp.route('/admin')
def admin():
    user = utilisateur_connecte()
    if not user or user['role'] != 'admin':
        return redirect(url_for('auth.login'))

    structures_list = list(structures.find())
    structures_summary = []
    for structure_doc in structures_list:
        structure_id_str = str(structure_doc['_id'])
        resp = utilisateurs.find_one({"role": "structure_admin", "structure_id": structure_id_str})
        resp_nom = f"{resp.get('prenom', '')} {resp.get('nom', '')}".strip() if resp else "—"
        
        structures_summary.append({
            '_id': structure_id_str,
            'nom': structure_doc.get('nom', '—'),
            'adresse': structure_doc.get('adresse', '—'),
            'contact': structure_doc.get('contact', '—'),
            'email': structure_doc.get('email', '—'),
            'responsable': resp_nom,
            'dateCreation': structure_doc.get('dateCreation', '—'),
            'statut': structure_doc.get('statut', 'actif'),
            'image': structure_doc.get('image', None)
        })

    # Fetch logs
    logs = list(db["logs_activite"].find().sort([("date", -1), ("heure", -1)]).limit(100))
    # Fetch settings config
    config = db.settings.find_one({"key": "app_config"}) or {"app_name": "repairBOU", "primary_color": "#0891b2"}

    return render_template(
        'dashboard_admin.html',
        user=user,
        structures_summary=structures_summary,
        logs=logs,
        config=config,
        nb_structures=len(structures_list),
        nb_actives=structures.count_documents({"statut": "actif"}),
        nb_en_attente=structures.count_documents({"statut": "En attente"}),
        nb_utilisateurs=utilisateurs.count_documents({})
    )

@dashboard_bp.route('/admin/structure/valider/<struct_id>', methods=['POST'])
def admin_structure_valider(struct_id):
    user = utilisateur_connecte()
    if not user or user['role'] != 'admin':
        return redirect(url_for('auth.login'))
    
    structures.update_one({"_id": ObjectId(struct_id)}, {"$set": {"statut": "actif"}})
    utilisateurs.update_many({"structure_id": struct_id}, {"$set": {"statut": "actif"}})
    
    struct = structures.find_one({"_id": ObjectId(struct_id)})
    log_action(f"{user['prenom']} {user['nom']}", f"Validation de la structure '{struct['nom']}'", {"structure_id": struct_id})
    
    flash(f"La structure '{struct['nom']}' a été validée avec succès.", "success")
    return redirect(url_for('dashboard.admin'))

@dashboard_bp.route('/admin/structure/refuser/<struct_id>', methods=['POST'])
def admin_structure_refuser(struct_id):
    user = utilisateur_connecte()
    if not user or user['role'] != 'admin':
        return redirect(url_for('auth.login'))
    
    struct = structures.find_one({"_id": ObjectId(struct_id)})
    structures.update_one({"_id": ObjectId(struct_id)}, {"$set": {"statut": "refusé"}})
    utilisateurs.update_many({"structure_id": struct_id}, {"$set": {"statut": "refusé"}})
    
    log_action(f"{user['prenom']} {user['nom']}", f"Refus de la structure '{struct['nom']}'", {"structure_id": struct_id})
    flash(f"La structure '{struct['nom']}' a été refusée.", "warning")
    return redirect(url_for('dashboard.admin'))

@dashboard_bp.route('/admin/structure/suspendre/<struct_id>', methods=['POST'])
def admin_structure_suspendre(struct_id):
    user = utilisateur_connecte()
    if not user or user['role'] != 'admin':
        return redirect(url_for('auth.login'))
    
    struct = structures.find_one({"_id": ObjectId(struct_id)})
    structures.update_one({"_id": ObjectId(struct_id)}, {"$set": {"statut": "suspendu"}})
    utilisateurs.update_many({"structure_id": struct_id}, {"$set": {"statut": "suspendu"}})
    
    log_action(f"{user['prenom']} {user['nom']}", f"Suspension de la structure '{struct['nom']}'", {"structure_id": struct_id})
    flash(f"La structure '{struct['nom']}' a été suspendue.", "warning")
    return redirect(url_for('dashboard.admin'))

@dashboard_bp.route('/admin/structure/reactiver/<struct_id>', methods=['POST'])
def admin_structure_reactiver(struct_id):
    user = utilisateur_connecte()
    if not user or user['role'] != 'admin':
        return redirect(url_for('auth.login'))
    
    struct = structures.find_one({"_id": ObjectId(struct_id)})
    structures.update_one({"_id": ObjectId(struct_id)}, {"$set": {"statut": "actif"}})
    utilisateurs.update_many({"structure_id": struct_id}, {"$set": {"statut": "actif"}})
    
    log_action(f"{user['prenom']} {user['nom']}", f"Réactivation de la structure '{struct['nom']}'", {"structure_id": struct_id})
    flash(f"La structure '{struct['nom']}' a été réactivée.", "success")
    return redirect(url_for('dashboard.admin'))

@dashboard_bp.route('/admin/structure/supprimer/<struct_id>', methods=['POST'])
def admin_structure_supprimer(struct_id):
    user = utilisateur_connecte()
    if not user or user['role'] != 'admin':
        return redirect(url_for('auth.login'))
    
    struct = structures.find_one({"_id": ObjectId(struct_id)})
    structures.delete_one({"_id": ObjectId(struct_id)})
    utilisateurs.delete_many({"structure_id": struct_id})
    
    log_action(f"{user['prenom']} {user['nom']}", f"Suppression de la structure '{struct['nom']}'", {"structure_id": struct_id})
    flash(f"La structure '{struct['nom']}' et tous ses employés ont été supprimés.", "danger")
    return redirect(url_for('dashboard.admin'))

@dashboard_bp.route('/admin/structure/ajouter', methods=['POST'])
def admin_structure_ajouter():
    user = utilisateur_connecte()
    if not user or user['role'] != 'admin':
        return redirect(url_for('auth.login'))
    
    nom = request.form.get('nom', '').strip()
    adresse = request.form.get('adresse', '').strip()
    contact = request.form.get('contact', '').strip()
    email = request.form.get('email', '').strip()
    nom_resp = request.form.get('nom_resp', '').strip()
    prenom_resp = request.form.get('prenom_resp', '').strip()
    email_resp = request.form.get('email_resp', '').strip()
    telephone_resp = request.form.get('telephone_resp', '').strip()
    sexe_resp = request.form.get('sexe_resp', '').strip()
    mot_de_passe = request.form.get('mot_de_passe', '')
    
    if not nom or not email_resp or len(mot_de_passe) < 6:
        flash("Veuillez renseigner tous les champs obligatoires.", "error")
        return redirect(url_for('dashboard.admin'))
        
    if utilisateurs.find_one({"email": email_resp}):
        flash("Email de responsable déjà utilisé.", "error")
        return redirect(url_for('dashboard.admin'))
        
    nouvelle_structure = {
        "nom": nom,
        "adresse": adresse,
        "contact": contact,
        "email": email,
        "image": None,
        "couleurAccent": "#0891b2",
        "statut": "actif",
        "dateCreation": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "services": [],
        "creneaux": []
    }
    struct_result = structures.insert_one(nouvelle_structure)
    struct_id = str(struct_result.inserted_id)
    
    hash_mdp = bcrypt.hashpw(mot_de_passe.encode('utf-8'), bcrypt.gensalt())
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
        "statut": "actif"
    }
    utilisateurs.insert_one(nouveau_resp)
    
    log_action(f"{user['prenom']} {user['nom']}", f"Création manuelle de la structure '{nom}'", {"structure_id": struct_id})
    flash(f"La structure '{nom}' a été créée.", "success")
    return redirect(url_for('dashboard.admin'))

@dashboard_bp.route('/admin/api/structure/details/<struct_id>')
def admin_api_structure_details(struct_id):
    user = utilisateur_connecte()
    if not user or user['role'] != 'admin':
        return jsonify({"error": "Non autorisé"}), 403
    
    struct = structures.find_one({"_id": ObjectId(struct_id)})
    if not struct:
        return jsonify({"error": "Structure introuvable"}), 404
        
    resp = utilisateurs.find_one({"role": "structure_admin", "structure_id": struct_id})
    resp_nom = f"{resp.get('prenom', '')} {resp.get('nom', '')}".strip() if resp else "—"
    
    nb_sec = utilisateurs.count_documents({"role": "secretaire", "structure_id": struct_id})
    nb_tech = utilisateurs.count_documents({"role": "technicien", "structure_id": struct_id})
    
    return jsonify({
        "nom": struct.get('nom', '—'),
        "adresse": struct.get('adresse', '—'),
        "contact": struct.get('contact', '—'),
        "email": struct.get('email', '—'),
        "responsable": resp_nom,
        "date_inscription": struct.get('dateCreation', '—'),
        "statut": struct.get('statut', '—'),
        "nb_secretaires": nb_sec,
        "nb_techniciens": nb_tech,
        "couleur_accent": struct.get('couleurAccent', '#0891b2')
    })

@dashboard_bp.route('/admin/notification/generale', methods=['POST'])
def admin_notification_generale():
    user = utilisateur_connecte()
    if not user or user['role'] != 'admin':
        return redirect(url_for('auth.login'))
        
    msg = request.form.get('message', '').strip()
    if not msg:
        flash("Le message ne peut pas être vide.", "error")
        return redirect(url_for('dashboard.admin'))
        
    destinataires = list(utilisateurs.find({"role": {"$in": ["structure_admin", "secretaire", "technicien"]}}))
    for dest in destinataires:
        notifications.insert_one({
            "destinataire_id": str(dest['_id']),
            "message": f"[ADMIN] {msg}",
            "date": datetime.now().strftime("%d/%m/%Y %H:%M"),
            "type": "general-admin",
            "lu": False
        })
        
    log_action(f"{user['prenom']} {user['nom']}", "Envoi d'une notification générale", {"message": msg})
    flash("Notification générale envoyée avec succès.", "success")
    return redirect(url_for('dashboard.admin'))

@dashboard_bp.route('/admin/profil', methods=['POST'])
def admin_profil_modifier():
    user = utilisateur_connecte()
    if not user or user['role'] != 'admin':
        return redirect(url_for('auth.login'))
        
    email = request.form.get('email', '').strip()
    telephone = request.form.get('telephone', '').strip()
    mot_de_passe = request.form.get('mot_de_passe', '')
    confirmer_mdp = request.form.get('confirmer_mdp', '')
    
    mise_a_jour = {}
    if email:
        mise_a_jour['email'] = email
    if telephone:
        mise_a_jour['telephone'] = telephone
        
    if mot_de_passe:
        if len(mot_de_passe) < 6:
            flash("Le mot de passe doit faire au moins 6 caractères.", "error")
            return redirect(url_for('dashboard.admin'))
        if mot_de_passe != confirmer_mdp:
            flash("Les mots de passe ne correspondent pas.", "error")
            return redirect(url_for('dashboard.admin'))
        hash_mdp = bcrypt.hashpw(mot_de_passe.encode('utf-8'), bcrypt.gensalt())
        mise_a_jour['motDePasse'] = hash_mdp.decode('utf-8')
        
    if mise_a_jour:
        utilisateurs.update_one({"_id": user['_id']}, {"$set": mise_a_jour})
        log_action(f"{user['prenom']} {user['nom']}", "Mise à jour de son profil")
        
    flash("Profil administrateur mis à jour.", "success")
    return redirect(url_for('dashboard.admin'))

@dashboard_bp.route('/admin/settings/backup', methods=['POST'])
def admin_settings_backup():
    user = utilisateur_connecte()
    if not user or user['role'] != 'admin':
        return redirect(url_for('auth.login'))
    
    import json
    from bson import json_util
    
    backup_data = {}
    collections = ["structures", "utilisateurs", "notifications", "logs_activite"]
    for col_name in collections:
        backup_data[col_name] = list(db[col_name].find())
        
    backup_dir = os.path.join('static', 'uploads', 'backups')
    os.makedirs(backup_dir, exist_ok=True)
    backup_file = os.path.join(backup_dir, "backup_suivie_db.json")
    
    with open(backup_file, "w", encoding="utf-8") as f:
        json.dump(backup_data, f, default=json_util.default, indent=2)
        
    log_action(f"{user['prenom']} {user['nom']}", "Sauvegarde de la base de données")
    flash("Sauvegarde de la base de données effectuée avec succès.", "success")
    return redirect(url_for('dashboard.admin'))

@dashboard_bp.route('/admin/settings/restore', methods=['POST'])
def admin_settings_restore():
    user = utilisateur_connecte()
    if not user or user['role'] != 'admin':
        return redirect(url_for('auth.login'))
        
    backup_file = os.path.join('static', 'uploads', 'backups', "backup_suivie_db.json")
    if not os.path.exists(backup_file):
        flash("Aucun fichier de sauvegarde trouvé.", "error")
        return redirect(url_for('dashboard.admin'))
        
    import json
    from bson import json_util
    
    try:
        with open(backup_file, "r", encoding="utf-8") as f:
            backup_data = json.load(f, object_hook=json_util.object_hook)
            
        for col_name, docs in backup_data.items():
            if docs:
                db[col_name].delete_many({})
                db[col_name].insert_many(docs)
                
        log_action(f"{user['prenom']} {user['nom']}", "Restauration de la base de données")
        flash("Restauration de la base de données effectuée avec succès.", "success")
    except Exception as e:
        flash(f"Erreur lors de la restauration : {str(e)}", "error")
        
    return redirect(url_for('dashboard.admin'))

@dashboard_bp.route('/admin/settings/update', methods=['POST'])
def admin_settings_update():
    user = utilisateur_connecte()
    if not user or user['role'] != 'admin':
        return redirect(url_for('auth.login'))
        
    app_name = request.form.get('app_name', '').strip()
    primary_color = request.form.get('primary_color', '').strip()
    
    db.settings.update_one(
        {"key": "app_config"},
        {"$set": {"app_name": app_name, "primary_color": primary_color}},
        upsert=True
    )
    
    log_action(f"{user['prenom']} {user['nom']}", "Mise à jour des paramètres système")
    flash("Paramètres de l'application mis à jour.", "success")
    return redirect(url_for('dashboard.admin'))

@dashboard_bp.route('/admin/api/search')
def admin_api_search():
    user = utilisateur_connecte()
    if not user or user['role'] != 'admin':
        return jsonify({"error": "Non autorisé"}), 403
        
    query = request.args.get('q', '').strip()
    if not query:
        return jsonify({"results": []})
        
    matching_structs = list(structures.find({
        "$or": [
            {"nom": {"$regex": query, "$options": "i"}},
            {"adresse": {"$regex": query, "$options": "i"}},
            {"contact": {"$regex": query, "$options": "i"}}
        ]
    }))
    
    matching_users = list(utilisateurs.find({
        "role": {"$in": ["client", "structure_admin"]},
        "$or": [
            {"nom": {"$regex": query, "$options": "i"}},
            {"prenom": {"$regex": query, "$options": "i"}},
            {"email": {"$regex": query, "$options": "i"}},
            {"telephone": {"$regex": query, "$options": "i"}}
        ]
    }))
    
    results = []
    for s in matching_structs:
        results.append({
            "type": "Structure",
            "title": s.get('nom', '—'),
            "subtitle": f"Adresse: {s.get('adresse', '—')} | Contact: {s.get('contact', '—')}",
            "statut": s.get('statut', 'actif'),
            "id": str(s['_id'])
        })
        
    for u in matching_users:
        results.append({
            "type": u.get('role').replace('structure_admin', 'Responsable').replace('client', 'Client'),
            "title": f"{u.get('prenom', '')} {u.get('nom', '')}".strip(),
            "subtitle": f"Email: {u.get('email', '—')} | Tel: {u.get('telephone', '—')}",
            "statut": u.get('statut', 'actif'),
            "id": str(u['_id'])
        })
        
    return jsonify({"results": results})


# ─────────────────────────── STRUCTURE ADMIN ───────────────────────────

@dashboard_bp.route('/structure')
def structure():
    user, structure_doc = structure_connectee()
    if not user:
        return redirect(url_for('auth.login'))

    couleur_accent = structure_doc.get('couleurAccent', '#0891b2') if structure_doc else '#0891b2'

    structure_id_value = structure_doc['_id'] if structure_doc else None
    secretaires = list(utilisateurs.find({"role": "secretaire", **_structure_query(structure_id_value)})) if structure_doc else []
    techniciens = list(utilisateurs.find({"role": "technicien", **_structure_query(structure_id_value)})) if structure_doc else []
    clients_structure = list(utilisateurs.find({"role": "client", **_structure_field_query("structurePreferee_id", structure_id_value)})) if structure_doc else []
    tous_rdv = [_json_safe(rdv) for rdv in rendezvous.find(_structure_query(structure_id_value))] if structure_doc else []

    # Fusion de tous les utilisateurs de la structure pour l'onglet "Utilisateurs"
    role_labels = {"secretaire": "Secrétaire", "technicien": "Technicien", "client": "Client"}
    tous_utilisateurs = []
    for u in secretaires + techniciens + clients_structure:
        statut_u = u.get('statut', 'actif')
        tous_utilisateurs.append({
            '_id': str(u['_id']),
            'nom_complet': f"{u.get('prenom', '')} {u.get('nom', '')}".strip(),
            'email': u.get('email', '—'),
            'telephone': u.get('telephone', '—'),
            'role': u.get('role'),
            'role_label': role_labels.get(u.get('role'), u.get('role', '—')),
            'statut': statut_u,
            'photo': u.get('photo')
        })

    nb_clients = len(clients_structure)
    total_utilisateurs = len(secretaires) + len(techniciens) + len(clients_structure)
    comptes_actifs = sum(1 for u in tous_utilisateurs if u['statut'] not in ('suspendu', 'inactif', 'refusé'))
    comptes_inactifs = total_utilisateurs - comptes_actifs

    # Résoudre les noms des clients et des techniciens
    clients_list = list(utilisateurs.find({"role": "client"}))
    techs_list = list(utilisateurs.find({"role": "technicien"}))
    clients_map = {str(c['_id']): f"{c.get('prenom', '')} {c.get('nom', '')}".strip() for c in clients_list}
    techs_map = {str(t['_id']): f"{t.get('prenom', '')} {t.get('nom', '')}".strip() for t in techs_list}

    for rdv in tous_rdv:
        rdv['client_nom'] = clients_map.get(str(rdv.get('client_id', '')), 'Client inconnu')
        rdv['technicien_nom'] = techs_map.get(str(rdv.get('technicien_id', '')), '—')

    aujourdhui_date = datetime.now().date()
    debut_semaine_date = (datetime.now() - timedelta(days=datetime.now().weekday())).date()
    fin_semaine_date = debut_semaine_date + timedelta(days=6)
    mois_actuel_num = datetime.now().month
    annee_actuelle = datetime.now().year

    rdv_aujourdhui = []
    rdv_semaine = []
    rdv_mois = []
    for r in tous_rdv:
        r_date_obj = _parse_date_for_creneau(r.get('date'))
        if not r_date_obj:
            continue
        r_date = r_date_obj.date()
        if r_date == aujourdhui_date:
            rdv_aujourdhui.append(r)
        if debut_semaine_date <= r_date <= fin_semaine_date:
            rdv_semaine.append(r)
        if r_date.month == mois_actuel_num and r_date.year == annee_actuelle:
            rdv_mois.append(r)

    return render_template(
        'dashboard_structure.html',
        user=user,
        structure=structure_doc,
        couleur_accent=couleur_accent,
        nb_secretaires=len(secretaires),
        nb_techniciens=len(techniciens),
        nb_rdv_total=len(tous_rdv),
        nb_rdv_aujourdhui=len(rdv_aujourdhui),
        nb_rdv_semaine=len(rdv_semaine),
        nb_rdv_mois=len(rdv_mois),
        secretaires=secretaires,
        techniciens=techniciens,
        rendezvous_list=tous_rdv,
        clients_structure=clients_structure,
        tous_utilisateurs=tous_utilisateurs,
        nb_clients=nb_clients,
        total_utilisateurs=total_utilisateurs,
        comptes_actifs=comptes_actifs,
        comptes_inactifs=comptes_inactifs,
        date_rapport=datetime.now().strftime('%d/%m/%Y %H:%M')
    )


@dashboard_bp.route('/structure/personnel/ajouter', methods=['POST'])
def ajouter_personnel():
    user, structure_doc = structure_connectee()
    if not user:
        return redirect(url_for('auth.login'))

    role = request.form.get('role')
    nom = request.form.get('nom', '').strip()
    prenom = request.form.get('prenom', '').strip()
    email = request.form.get('email', '').strip()
    telephone = request.form.get('telephone', '').strip()
    mot_de_passe = request.form.get('mot_de_passe', '')
    specialite = request.form.get('specialite', '').strip()
    sexe = request.form.get('sexe', '').strip()

    if role not in ['secretaire', 'technicien']:
        flash("Rôle invalide.", "error")
        return redirect(url_for('dashboard.structure'))

    if not nom or not prenom or not email or len(mot_de_passe) < 6:
        flash("Veuillez remplir tous les champs (mot de passe : 6 caractères minimum).", "error")
        return redirect(url_for('dashboard.structure'))

    if utilisateurs.find_one({"email": email}):
        flash("Un compte existe déjà avec cet email.", "error")
        return redirect(url_for('dashboard.structure'))

    hash_mdp = bcrypt.hashpw(mot_de_passe.encode('utf-8'), bcrypt.gensalt())

    nouveau = {
        "nom": nom,
        "prenom": prenom,
        "email": email,
        "telephone": telephone,
        "motDePasse": hash_mdp.decode('utf-8'),
        "role": role,
        "specialite": specialite,
        "sexe": sexe,
        "photo": None,
        "structurePreferee_id": None,
        "structure_id": str(structure_doc['_id']),
        "disponibilites": []
    }
    utilisateurs.insert_one(nouveau)

    flash(f"{'Secrétaire' if role == 'secretaire' else 'Technicien'} ajouté(e) avec succès.", "success")
    return redirect(url_for('dashboard.structure'))


@dashboard_bp.route('/structure/personnel/supprimer/<personnel_id>')
def supprimer_personnel(personnel_id):
    user, structure_doc = structure_connectee()
    if not user:
        return redirect(url_for('auth.login'))

    utilisateurs.delete_one({"_id": ObjectId(personnel_id), "structure_id": str(structure_doc['_id'])})
    flash("Compte supprimé.", "success")
    return redirect(url_for('dashboard.structure'))


@dashboard_bp.route('/structure/profil', methods=['POST'])
def modifier_profil_structure():
    user, structure_doc = structure_connectee()
    if not user:
        return redirect(url_for('auth.login'))

    nom = request.form.get('nom', '').strip()
    adresse = request.form.get('adresse', '').strip()
    contact = request.form.get('contact', '').strip()

    structures.update_one(
        {"_id": structure_doc['_id']},
        {"$set": {"nom": nom, "adresse": adresse, "contact": contact}}
    )

    flash("Informations de la structure mises à jour.", "success")
    return redirect(url_for('dashboard.structure'))


@dashboard_bp.route('/structure/motdepasse', methods=['POST'])
def modifier_motdepasse_structure():
    user, structure_doc = structure_connectee()
    if not user:
        return redirect(url_for('auth.login'))

    ancien_mdp = request.form.get('ancien_mdp', '')
    nouveau_mdp = request.form.get('nouveau_mdp', '')
    confirmer_mdp = request.form.get('confirmer_mdp', '')

    if not bcrypt.checkpw(ancien_mdp.encode('utf-8'), user['motDePasse'].encode('utf-8')):
        flash("Ancien mot de passe incorrect.", "error")
        return redirect(url_for('dashboard.structure'))

    if len(nouveau_mdp) < 6:
        flash("Le nouveau mot de passe doit contenir au moins 6 caractères.", "error")
        return redirect(url_for('dashboard.structure'))

    if nouveau_mdp != confirmer_mdp:
        flash("Les mots de passe ne correspondent pas.", "error")
        return redirect(url_for('dashboard.structure'))

    nouveau_hash = bcrypt.hashpw(nouveau_mdp.encode('utf-8'), bcrypt.gensalt())
    utilisateurs.update_one({"_id": user['_id']}, {"$set": {"motDePasse": nouveau_hash.decode('utf-8')}})

    flash("Mot de passe modifié avec succès.", "success")
    return redirect(url_for('dashboard.structure'))


@dashboard_bp.route('/secretaire/profil', methods=['POST'])
def modifier_profil_secretaire():
    user = utilisateur_connecte()
    if not user or user['role'] != 'secretaire':
        return redirect(url_for('auth.login'))

    nom = request.form.get('nom', '').strip()
    prenom = request.form.get('prenom', '').strip()
    telephone = request.form.get('telephone', '').strip()
    sexe = request.form.get('sexe', '').strip()

    utilisateurs.update_one(
        {"_id": user['_id']},
        {"$set": {"nom": nom, "prenom": prenom, "telephone": telephone, "sexe": sexe}}
    )
    session['nom'] = nom
    flash("Profil mis à jour avec succès.", "success")
    return redirect(url_for('dashboard.secretaire'))


@dashboard_bp.route('/secretaire/photo', methods=['POST'])
def modifier_photo_secretaire():
    user = utilisateur_connecte()
    if not user or user['role'] != 'secretaire':
        return redirect(url_for('auth.login'))

    fichier = request.files.get('photo')
    if not fichier or fichier.filename == '':
        flash("Veuillez sélectionner une image.", "error")
        return redirect(url_for('dashboard.secretaire'))

    if not extension_autorisee(fichier.filename):
        flash("Format non supporté (png, jpg, jpeg, gif).", "error")
        return redirect(url_for('dashboard.secretaire'))

    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    nom_fichier = secure_filename(f"{user['_id']}_{fichier.filename}")
    chemin_complet = os.path.join(UPLOAD_FOLDER, nom_fichier)
    fichier.save(chemin_complet)

    chemin_relatif = f"uploads/profils/{nom_fichier}"
    utilisateurs.update_one({"_id": user['_id']}, {"$set": {"photo": chemin_relatif}})

    flash("Photo de profil mise à jour.", "success")
    return redirect(url_for('dashboard.secretaire'))


@dashboard_bp.route('/secretaire/motdepasse', methods=['POST'])
def modifier_motdepasse_secretaire():
    user = utilisateur_connecte()
    if not user or user['role'] != 'secretaire':
        return redirect(url_for('auth.login'))

    ancien_mdp = request.form.get('ancien_mdp', '')
    nouveau_mdp = request.form.get('nouveau_mdp', '')
    confirmer_mdp = request.form.get('confirmer_mdp', '')

    if not bcrypt.checkpw(ancien_mdp.encode('utf-8'), user['motDePasse'].encode('utf-8')):
        flash("Ancien mot de passe incorrect.", "error")
        return redirect(url_for('dashboard.secretaire'))

    if len(nouveau_mdp) < 6:
        flash("Le nouveau mot de passe doit contenir au moins 6 caractères.", "error")
        return redirect(url_for('dashboard.secretaire'))

    if nouveau_mdp != confirmer_mdp:
        flash("Les mots de passe ne correspondent pas.", "error")
        return redirect(url_for('dashboard.secretaire'))

    nouveau_hash = bcrypt.hashpw(nouveau_mdp.encode('utf-8'), bcrypt.gensalt())
    utilisateurs.update_one({"_id": user['_id']}, {"$set": {"motDePasse": nouveau_hash.decode('utf-8')}})

    flash("Mot de passe modifié avec succès.", "success")
    return redirect(url_for('dashboard.secretaire'))