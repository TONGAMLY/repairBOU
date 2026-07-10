from pymongo import MongoClient
import bcrypt

client = MongoClient("mongodb://localhost:27017/")
db = client["Suivie_db"]

# On vide uniquement la collection utilisateurs pour repartir propre
db.utilisateurs.delete_many({})

# Création du compte admin uniquement
mot_de_passe_clair = "admin123"
hash_mdp = bcrypt.hashpw(mot_de_passe_clair.encode('utf-8'), bcrypt.gensalt())

admin = {
    "nom": "TONGAMBOU",
    "prenom": "Lyns",
    "email": "tongamboulyns@icloud.com",
    "motDePasse": hash_mdp.decode('utf-8'),
    "telephone": "682132701",
    "role": "admin",
    "photo": None,
    "structurePreferee_id": None,
    "structure_id": None,
    "disponibilites": []
}
admin_id = db.utilisateurs.insert_one(admin).inserted_id
print("Admin créé avec _id:", admin_id)

print("\n✅ Compte admin initialisé avec succès.")
print("Connecte-toi avec :")
print("Email :", admin["email"])
print("Mot de passe :", mot_de_passe_clair)