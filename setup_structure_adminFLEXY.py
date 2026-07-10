from pymongo import MongoClient
import bcrypt

client = MongoClient("mongodb://localhost:27017/")
db = client["Suivie_db"]

eca = db.structures.find_one({"nom": {"$regex": "ECA", "$options": "i"}})

if eca:
    hash_mdp = bcrypt.hashpw("structure123".encode('utf-8'), bcrypt.gensalt())
    db.utilisateurs.delete_many({"role": "structure_admin", "structure_id": str(eca['_id'])})
    db.utilisateurs.insert_one({
        "nom": "ADMIN",
        "prenom": "ECA",
        "email": "admineca@gmail.com",
        "motDePasse": hash_mdp.decode('utf-8'),
        "telephone": "678675423",
        "role": "structure_admin",
        "photo": None,
        "structurePreferee_id": None,
        "structure_id": str(eca['_id']),
        "sexe":"sexe",
        "disponibilites": []
    })
    print("Compte structure_admin créé : admineca@gmail.com / structure123")
else:
    print("Structure ECA introuvable.")