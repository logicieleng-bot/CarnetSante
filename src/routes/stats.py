"""Traitements analytiques (E6) : pipelines d'agrégation."""
from fastapi import APIRouter, Depends

from ..db import col, ser
from ..security import require

router = APIRouter(prefix="/stats", tags=["analytique"])
AUTH = Depends(require("medecin"))


@router.get("/pathologies-par-mois", summary="A6 - Consultations par pathologie et par mois")
def pathologies_par_mois(user=AUTH):
    pipe = [
        {"$unwind": "$consultations"},
        {"$match": {"consultations.pathologie": {"$exists": True}}},
        {"$group": {"_id": {"pathologie": "$consultations.pathologie",
                            "mois": {"$dateToString": {"format": "%Y-%m", "date": "$consultations.date"}}},
                    "total": {"$sum": 1}}},
        {"$sort": {"_id.mois": 1, "total": -1}},
        {"$project": {"_id": 0, "pathologie": "$_id.pathologie", "mois": "$_id.mois", "total": 1}},
    ]
    return list(col("consultations").aggregate(pipe))


@router.get("/couverture-vaccinale", summary="A7 - Couverture vaccinale par aire de santé")
def couverture(maladie: str, user=AUTH):
    pipe = [
        {"$group": {"_id": "$aire", "patients": {"$sum": 1},
                    "vaccines": {"$sum": {"$cond": [
                        {"$in": [maladie, {"$ifNull": ["$vaccinations.vaccin.maladie", []]}]}, 1, 0]}}}},
        {"$project": {"_id": 0, "aire": "$_id", "patients": 1, "vaccines": 1,
                      "taux": {"$round": [{"$multiply": [{"$divide": ["$vaccines", "$patients"]}, 100]}, 1]}}},
        {"$sort": {"aire": 1}},
    ]
    return {"maladie": maladie, "aires": list(col("patients").aggregate(pipe))}


@router.get("/attente-par-centre", summary="A8 - Temps d'attente moyen par centre")
def attente(user=AUTH):
    pipe = [
        {"$match": {"attenteMinutes": {"$exists": True}}},
        {"$group": {"_id": "$centre", "rendezVous": {"$sum": 1}, "attenteMoyenne": {"$avg": "$attenteMinutes"}}},
        {"$project": {"_id": 0, "centre": "$_id", "rendezVous": 1,
                      "attenteMoyenne": {"$round": ["$attenteMoyenne", 1]}}},
        {"$sort": {"attenteMoyenne": -1}},
    ]
    return list(col("rendezvous").aggregate(pipe))


@router.get("/acces-par-utilisateur", summary="Accès au dossier par utilisateur et par action (audit)")
def acces(user=AUTH):
    pipe = [
        {"$group": {"_id": {"utilisateur": "$utilisateur.id", "role": "$utilisateur.role", "action": "$action"},
                    "total": {"$sum": 1}}},
        {"$sort": {"total": -1}}, {"$limit": 50},
        {"$project": {"_id": 0, "utilisateur": "$_id.utilisateur", "role": "$_id.role",
                      "action": "$_id.action", "total": 1}},
    ]
    return list(col("audits").aggregate(pipe))