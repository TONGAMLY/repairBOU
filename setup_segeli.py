from pymongo import MongoClient

client = MongoClient("mongodb://localhost:27017/")
db = client["Suivie_db"]

segeli = db.structures.find_one({"nom": {"$regex": "SEGELI", "$options": "i"}})

if segeli:
    db.structures.update_one(
        {"_id": segeli["_id"]},
        {"$set": {
            "expertise": "SEGELI Sarl, Service Général Électronique Informatique, basé à Douala. La qualité du matériel utilisé et le savoir-faire mis en place nous ont toujours permis de fournir les meilleurs résultats, avec un excellent rapport qualité-prix pour nos clients.",
            "services": [
                {
                    "nom": "Dépannage",
                    "description": "Après diagnostic de votre appareil, nous vous proposons un service de dépannage fiable à 99% et peu onéreux.",
                    "image": "/static/images/services/depannage.jpeg"
                },
                {
                    "nom": "Installation électronique",
                    "description": "L'installation des équipements est un art pour nous puisque propreté, esthétique et adaptation sont les maîtres de nos œuvres.",
                    "image": "/static/images/services/installation-electronique.jpeg"
                },
                {
                    "nom": "Installation informatique",
                    "description": "Nous gérons vos systèmes informatiques tant matériels que logiciels en mettant à votre disposition notre génie et savoir-faire.",
                    "image": "/static/images/services/installation-informatique.jpeg"
                }
            ]
        }}
    )
    print("SEGELI Sarl Douala mise à jour avec descriptions.")
else:
    print("Structure SEGELI introuvable.")