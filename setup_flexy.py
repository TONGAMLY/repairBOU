
from pymongo import MongoClient

client = MongoClient("mongodb://localhost:27017/")
db = client["Suivie_db"]

eca = db.structures.find_one({"nom": "ECA Technology Yaoundé"})

if eca:
    db.structures.update_one(
        {"_id": eca["_id"]},
        {"$set": {
            "expertise": "Découvrez ECA Technology, une entreprise camerounaise spécialisée dans la réparation électronique et automobile, la formation professionnelle et la conception design. Depuis 2016, nous accompagnons nos clients avec expertise, précision et un engagement total envers la qualité de nos services.",
            "services": [
                {"nom": "Maintenance électronique", "image": "/static/images/services/Maintenance electronique.jpg"},
                {"nom": "Maintenance informatique", "image": "/static/images/services/Maintenance informatique.jpg"},
                {"nom": "Formation professionnelle", "image": "/static/images/services/formation.jpg"},
                {"nom": "Conception design", "image": "/static/images/services/design.jpg"}
            ]
        }}
    )
    print("ECA Technology mise à jour avec services et expertise.")
else:
    print("Structure ECA Technology introuvable. Vérifie le nom exact dans Compass.")