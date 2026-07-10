from pymongo import MongoClient

client = MongoClient("mongodb://localhost:27017/")
db = client["Suivie_db"]

flexy = db.structures.find_one({"nom": {"$regex": "FLEXY", "$options": "i"}})

if flexy:
    db.structures.update_one(
        {"_id": flexy["_id"]},
        {"$set": {
            "expertise": "Découvrez FLEXY TECH, votre partenaire de confiance pour la réparation et la maintenance de vos appareils électroniques. Notre équipe de techniciens qualifiés met son savoir-faire à votre service pour garantir des interventions rapides, fiables et durables, avec un suivi personnalisé à chaque étape.",
            "services": [
                {"nom": "Ventes des ordinateurs", "image": "/static/images/services/venteOrdinateurs.jpeg"},
                {"nom": "Réparation ordinateurs", "image": "/static/images/services/reparaOrdinateurs.jpeg"},
                {"nom": "Maintenance des télévisions", "image": "/static/images/services/Télé.jpeg"},
                {"nom": "Vente de pièces détachées", "image": "/static/images/services/vente.jpeg"}
            ]
        }}
    )
    print("FLEXY TECH mise à jour avec services et expertise.")
else:
    print("Structure FLEXY TECH introuvable. Vérifie le nom exact dans Compass.")