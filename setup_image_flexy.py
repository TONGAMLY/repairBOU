from pymongo import MongoClient

client = MongoClient("mongodb://localhost:27017/")
db = client["Suivie_db"]

db.structures.update_one(
    {"nom": {"$regex": "ECA", "$options": "i"}},
    {"$set": {"image": "/static/images/structures/Logo_ECA.jpeg"}}
)

print("Image mise à jour pour ECA Technology.")