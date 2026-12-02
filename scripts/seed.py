import os
import random
import time
from datetime import datetime, timedelta, timezone
from faker import Faker
from pymongo import MongoClient
import redis

SEED = 42
random.seed(SEED)
fake = Faker("fr_FR")
Faker.seed(SEED)

mongo = MongoClient(os.environ["MONGO_URI"])
db = mongo[os.environ["MONGO_DB"]]
r = redis.Redis.from_url(os.environ["REDIS_URL"], decode_responses=True)

t0 = time.time()
print("1. Nettoyage des collections et de Redis...")
for col in ["aires", "centres", "personnel", "vaccins", "patients", "consultations", "rendezvous", "audits"]:
    db[col].delete_many({})
r.flushdb()

# 1. Aires de santé (4) et Centres (12)
aires = [
    {"_id": "AIR-NGD1", "nom": "Aire de santé de Ngaoundéré Urbain"},
    {"_id": "AIR-NGD2", "nom": "Aire de santé de Dang - Bini"},
    {"_id": "AIR-MBE", "nom": "Aire de santé de Mbé"},
    {"_id": "AIR-TIB", "nom": "Aire de santé de Tibati"},
]
db.aires.insert_many(aires)

centres = []
for i in range(1, 13):
    aire = aires[(i - 1) % len(aires)]
    centres.append({
        "_id": f"CTR-{i:02d}",
        "nom": f"Centre de Santé Intégré {i}",
        "localite": aire["nom"].replace("Aire de santé de ", ""),
        "aire": aire["_id"],
    })
db.centres.insert_many(centres)

# 2. Personnel (36 : 1 médecin, 1 infirmier, 1 agent d'accueil par centre)
personnel = []
medecins, infirmiers, accueils = [], [], []
idx_p = 1
for c in centres:
    for role in ["medecin", "infirmier", "accueil"]:
        p = {
            "_id": f"PER-{idx_p:03d}",
            "nom": fake.last_name().upper(),
            "prenom": fake.first_name(),
            "login": f"user{idx_p:03d}",
            "role": role,
            "centre": c["_id"],
        }
        personnel.append(p)
        if role == "medecin":
            medecins.append(p)
        elif role == "infirmier":
            infirmiers.append(p)
        else:
            accueils.append(p)
        idx_p += 1
db.personnel.insert_many(personnel)

# 3. Vaccins (6)
vaccins = [
    {"_id": "VAC-BCG", "nom": "BCG", "maladieCible": "tuberculose"},
    {"_id": "VAC-POLIO", "nom": "VPO", "maladieCible": "polio"},
    {"_id": "VAC-TETANOS", "nom": "VAT", "maladieCible": "tetanos"},
    {"_id": "VAC-ROUGEOLE", "nom": "VAR", "maladieCible": "rougeole"},
    {"_id": "VAC-FJAUNE", "nom": "VAA", "maladieCible": "fievre_jaune"},
    {"_id": "VAC-HEPB", "nom": "VHB", "maladieCible": "hepatite_b"},
]
db.vaccins.insert_many(vaccins)

# 4. Patients (50 000 avec vaccinations imbriquées)
print("2. Génération de 50 000 patients...")
ANTECEDENTS_POOL = ["asthme", "hypertension", "diabete", "drepanocytose", "ulcere"]
ALLERGIES_POOL = ["penicilline", "aspirine", "arachides", "sulfamides", "iode"]

patients_batch = []
patients_meta = []  # garde (id, nom_complet, centre, aire) pour consultations/rdv/audits

for i in range(1, 50_001):
    pid = f"PAT-{i:06d}"
    nom = fake.last_name().upper()
    prenom = fake.first_name()
    centre = random.choice(centres)
    agent = random.choice(accueils)

    # Vaccinations imbriquées (0 à 4 vaccins distincts par patient)
    nb_vac = random.randint(0, 4)
    vac_choisis = random.sample(vaccins, nb_vac)
    vaccinations_doc = []
    for v in vac_choisis:
        inf = random.choice(infirmiers)
        vaccinations_doc.append({
            "vaccin": {"id": v["_id"], "nom": v["nom"], "maladie": v["maladieCible"]},
            "date": datetime(random.randint(2020, 2026), random.randint(1, 12), random.randint(1, 28), tzinfo=timezone.utc),
            "lot": f"L-{random.randint(20, 26)}-{random.randint(1, 999):03d}",
            "infirmier": {"id": inf["_id"], "nom": f"{inf['nom']} {inf['prenom']}"},
        })

    doc = {
        "_id": pid,
        "nom": nom,
        "prenom": prenom,
        "sexe": random.choice(["M", "F"]),
        "dateNaissance": datetime(random.randint(1950, 2025), random.randint(1, 12), random.randint(1, 28), tzinfo=timezone.utc),
        "dateCreation": datetime(2025, random.randint(1, 12), random.randint(1, 28), tzinfo=timezone.utc),
        "antecedents": random.sample(ANTECEDENTS_POOL, random.randint(0, 2)),
        "allergies": random.sample(ALLERGIES_POOL, random.randint(0, 1)),
        "creePar": agent["_id"],
        "centre": centre["_id"],
        "aire": centre["aire"],
        "vaccinations": vaccinations_doc,
    }
    patients_batch.append(doc)
    patients_meta.append((pid, f"{nom} {prenom}", centre["_id"]))

    if len(patients_batch) == 5000:
        db.patients.insert_many(patients_batch, ordered=False)
        patients_batch.clear()

# 5. Consultations (500 000 = 10 par patient en moyenne, rangées en paquets par année, max 50)
print("3. Génération de 500 000 consultations en paquets (bucket)...")
PATHOLOGIES = ["paludisme", "bronchite", "gastro_enterite", "hypertension", "angine", "dermatose", "typhoide"]
MOTIFS = ["fièvre", "toux", "douleurs abdominales", "céphalées", "fatigue", "contrôle"]

paquets_batch = []
cid_counter = 1

for pid, _, _ in patients_meta:
    # Répartir 10 consultations sur 2 années (ex: 2025 et 2026 -> 5 par paquet, bien sous le plafond de 50)
    for annee in (2025, 2026):
        liste_c = []
        for _ in range(5):
            med = random.choice(medecins)
            c_doc = {
                "id": f"C-{cid_counter:07d}",
                "date": datetime(annee, random.randint(1, 12), random.randint(1, 28), random.randint(8, 17), 0, tzinfo=timezone.utc),
                "motif": random.choice(MOTIFS),
                "pathologie": random.choice(PATHOLOGIES),
                "notes": "Traitement prescrit",
                "version": 1,
                "medecin": {"id": med["_id"], "nom": f"{med['nom']} {med['prenom']}"},
            }
            liste_c.append(c_doc)
            cid_counter += 1

        paquets_batch.append({
            "_id": f"CP-{pid}-{annee}-1",
            "patient": pid,
            "debut": datetime(annee, 1, 1, tzinfo=timezone.utc),
            "fin": datetime(annee, 12, 31, 23, 59, 59, tzinfo=timezone.utc),
            "nbConsultations": len(liste_c),
            "consultations": liste_c,
        })

    if len(paquets_batch) >= 5000:
        db.consultations.insert_many(paquets_batch, ordered=False)
        paquets_batch.clear()

if paquets_batch:
    db.consultations.insert_many(paquets_batch, ordered=False)

# 6. Rendez-vous (2 000 dont 60 aujourd'hui dans la file Redis)
print("4. Génération des rendez-vous et de la file Redis du jour...")
aujourdhui = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
jour_str = aujourdhui.strftime("%Y-%m-%d")
rdv_batch = []

for i in range(1, 2001):
    pid, pnom, cid = random.choice(patients_meta)
    est_aujourdhui = i <= 60
    date_rdv = aujourdhui if est_aujourdhui else aujourdhui - timedelta(days=random.randint(1, 30))
    arrivee = date_rdv + timedelta(hours=random.randint(7, 15), minutes=random.randint(0, 59))
    statut = "en_attente" if est_aujourdhui else "termine"
    rdv_id = f"RDV-{date_rdv.strftime('%Y%m%d')}-{i:04d}"

    doc_rdv = {
        "_id": rdv_id,
        "patient": {"id": pid, "nom": pnom},
        "centre": cid,
        "date": date_rdv,
        "statut": statut,
        "heureArrivee": arrivee,
    }
    if statut == "termine":
        attente = random.randint(5, 65)
        doc_rdv["heureService"] = arrivee + timedelta(minutes=attente)
        doc_rdv["attenteMinutes"] = attente
    else:
        # Synchronisation avec la file d'attente Redis du jour (A4)
        r.zadd(f"file:{cid}:{jour_str}", {rdv_id: arrivee.timestamp()})
        r.hset(f"rdv:{rdv_id}", mapping={"patient": pid, "nom": pnom})
        r.expire(f"file:{cid}:{jour_str}", 86400)
        r.expire(f"rdv:{rdv_id}", 86400)

    rdv_batch.append(doc_rdv)

db.rendezvous.insert_many(rdv_batch, ordered=False)

# 7. Audits (10 000 entrées)
print("5. Génération de 10 000 entrées d'audit...")
audits_batch = []
for i in range(10_000):
    pid, _, _ = random.choice(patients_meta)
    user = random.choice(personnel)
    audits_batch.append({
        "patient": pid,
        "date": aujourdhui - timedelta(minutes=random.randint(1, 40000)),
        "action": random.choice(["creation", "lecture", "modification"]),
        "utilisateur": {"id": user["_id"], "nom": f"{user['nom']} {user['prenom']}", "role": user["role"]},
    })
db.audits.insert_many(audits_batch, ordered=False)

duree = round(time.time() - t0, 2)
print(f"\nChargement terminé en {duree}s :")
print(f" - Centres       : {db.centres.count_documents({})}")
print(f" - Patients      : {db.patients.count_documents({})}")
print(f" - Paquets cons. : {db.consultations.count_documents({})} (500 000 consultations)")
print(f" - Rendez-vous   : {db.rendezvous.count_documents({})}")
print(f" - Audits        : {db.audits.count_documents({})}")

