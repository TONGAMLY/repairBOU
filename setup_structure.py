from pymongo import MongoClient

client = MongoClient("mongodb://localhost:27017/")
db = client["Suivie_db"]

structure = {
    "nom": "FLEXY TECH Douala",
    "adresse": "Quartier Logbessou, Douala, ",
    "contact": "650696895",
    "image": "Logo_ECA.jpeg",
    "grilleTarifaire": [
        {"typePanne": "Écran cassé", "prix": 15000},
        {"typePanne": "Batterie", "prix": 8000}
    ]
}
result = db.structures.insert_one(structure)
print("Structure créée avec _id:", result.inserted_id)
db.structures.update_many({}, {"$set": {"couleurAccent":"#0891b2"}})