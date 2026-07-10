from pymongo import MongoClient
import bcrypt

client = MongoClient("mongodb://localhost:27017/")
db = client["Suivie_db"]

flexy = db.structures.find_one({"nom": {"$regex": "FLEXY", "$options": "i"}})

if flexy:
    hash_mdp = bcrypt.hashpw("structure123".encode('utf-8'), bcrypt.gensalt())
    db.utilisateurs.delete_many({"role": "structure_admin", "structure_id": str(flexy['_id'])})
    db.utilisateurs.insert_one({
        "nom": "TCHAMBA",
        "prenom": "Yves",
        "email": "tchambayves@gmail.com",
        "motDePasse": hash_mdp.decode('utf-8'),
        "telephone": "696336286",
        "role": "structure_admin",
        "photo": None,
        "structurePreferee_id": None,
        "structure_id": str(flexy['_id']),
        "sexe":"sexe",
        "disponibilites": []
    })
    print("Compte structure_admin créé : tchambayves@gmail.com / structure123")
else:
    print("Structure FLEXY introuvable.")