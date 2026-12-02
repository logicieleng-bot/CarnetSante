import os
from pymongo import MongoClient

client = MongoClient(os.environ["MONGO_URI"])
db = client[os.environ["MONGO_DB"]]

SCHEMAS = {
    "aires": {
        "bsonType": "object",
        "required": ["nom"],
        "properties": {"nom": {"bsonType": "string"}},
    },
    "centres": {
        "bsonType": "object",
        "required": ["nom", "localite", "aire"],
        "properties": {
            "nom": {"bsonType": "string"},
            "localite": {"bsonType": "string"},
            "aire": {"bsonType": "string"},
        },
    },
    "personnel": {
        "bsonType": "object",
        "required": ["nom", "prenom", "login", "role", "centre"],
        "properties": {
            "nom": {"bsonType": "string"},
            "prenom": {"bsonType": "string"},
            "login": {"bsonType": "string"},
            "role": {"enum": ["medecin", "infirmier", "accueil"]},
            "centre": {"bsonType": "string"},
        },
    },
    "vaccins": {
        "bsonType": "object",
        "required": ["nom", "maladieCible"],
        "properties": {
            "nom": {"bsonType": "string"},
            "maladieCible": {"bsonType": "string"},
        },
    },
    "patients": {
        "bsonType": "object",
        "required": ["nom", "prenom", "dateNaissance", "sexe", "creePar", "centre", "aire"],
        "properties": {
            "nom": {"bsonType": "string"},
            "prenom": {"bsonType": "string"},
            "sexe": {"enum": ["M", "F"]},
            "antecedents": {"bsonType": "array"},
            "allergies": {"bsonType": "array"},
            "vaccinations": {"bsonType": "array", "maxItems": 50},
        },
    },
    "consultations": {
        "bsonType": "object",
        "required": ["patient", "debut", "fin", "nbConsultations", "consultations"],
        "properties": {
            "patient": {"bsonType": "string"},
            "nbConsultations": {"bsonType": "int", "minimum": 0, "maximum": 50},
            "consultations": {"bsonType": "array", "maxItems": 50},
        },
    },
    "rendezvous": {
        "bsonType": "object",
        "required": ["patient", "centre", "date", "statut", "heureArrivee"],
        "properties": {
            "centre": {"bsonType": "string"},
            "statut": {"enum": ["en_attente", "en_cours", "termine", "annule"]},
        },
    },
    "audits": {
        "bsonType": "object",
        "required": ["patient", "date", "action", "utilisateur"],
        "properties": {
            "patient": {"bsonType": "string"},
            "action": {"enum": ["creation", "lecture", "modification"]},
        },
    },
}

existantes = set(db.list_collection_names())

for nom, schema in SCHEMAS.items():
    if nom not in existantes:
        db.create_collection(nom, validator={"$jsonSchema": schema})
        print(f"+ Collection créée : {nom}")
    else:
        db.command({"collMod": nom, "validator": {"$jsonSchema": schema}})
        print(f"~ Validateur mis à jour : {nom}")

print("Schéma initialisé avec succès (sans index pour les mesures E8).")
