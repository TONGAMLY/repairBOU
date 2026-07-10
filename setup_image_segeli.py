from pymongo import MongoClient

client = MongoClient("mongodb://localhost:27017/")
db = client["Suivie_db"]

db.structures.update_one(
    {"nom": {"$regex": "SEGELI", "$options": "i"}},
    {"$set": {"image": "/static/images/structures/Logo_segeli.jpeg"}}
)

print("Image mise à jour pour SEGELI Technology.")