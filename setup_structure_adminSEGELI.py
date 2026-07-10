from pymongo import MongoClient
import bcrypt

client = MongoClient("mongodb://localhost:27017/")
db = client["Suivie_db"]

segeli = db.structures.find_one({"nom": {"$regex": "SEGELI", "$options": "i"}})

if segeli:
    hash_mdp = bcrypt.hashpw("structure123".encode('utf-8'), bcrypt.gensalt())
    db.utilisateurs.delete_many({"role": "structure_admin", "structure_id": str(segeli['_id'])})
    db.utilisateurs.insert_one({
        "nom": "ADMIN",
        "prenom": "Segeli",
        "email": "adminsegeli@gmail.com",
        "motDePasse": hash_mdp.decode('utf-8'),
        "telephone": "696336288",
        "role": "structure_admin",
        "photo": None,
        "structurePreferee_id": None,
        "structure_id": str(segeli['_id']),
        "sexe":"",
        "disponibilites": []
    })
    print("Compte structure_admin créé : adminsegeli@gmail.com / structure123")
else:
    print("Structure SEGELI introuvable.")


    