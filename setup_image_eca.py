from pymongo import MongoClient

client = MongoClient("mongodb://localhost:27017/")
db = client["Suivie_db"]

db.structures.update_one(
    {"nom": {"$regex": "FLEXY", "$options": "i"}},
    {"$set": {"image": "/static/images/structures/Logo_flexy.jpeg"}}
)

print("Image mise à jour pour FLEXY Technology.")