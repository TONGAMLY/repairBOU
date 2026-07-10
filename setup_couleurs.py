from pymongo import MongoClient

client = MongoClient("mongodb://localhost:27017/")
db = client["Suivie_db"]

# Couleur pour FLEXY TECH (cyan)
db.structures.update_one(
    {"nom": {"$regex": "FLEXY", "$options": "i"}},
    {"$set": {"couleurAccent": "#238199"}}
)

# Couleur pour ECA Technology (violet)
db.structures.update_one(
    {"nom": {"$regex": "ECA", "$options": "i"}},
    {"$set": {"couleurAccent": "#ac8ff0c2"}}
)

# Couleur pour SEGELI Sarl Douala (orange)
db.structures.update_one(
    {"nom": {"$regex": "SEGELI", "$options": "i"}},
    {"$set": {"couleurAccent": "#f97416"}}
)

print("Couleurs mises à jour.")
for s in db.structures.find():
    print(f"- {s['nom']} : {s.get('couleurAccent', 'non définie')}")