import os
import certifi
from pymongo import MongoClient
from dotenv import load_dotenv

load_dotenv()

MONGO_URI = os.environ.get("MONGO_URI", "mongodb://localhost:27017/")

client = MongoClient(MONGO_URI, tlsCAFile=certifi.where())
db = client["Suivie_db"]

utilisateurs = db["utilisateurs"]
structures = db["structures"]
rendezvous = db["rendezvous"]
fiches_reparation = db["fiches_reparation"]
notifications = db["notifications"]
factures = db["factures"]