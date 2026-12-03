"""Consultations rangées en paquets (patient, année) : A2, E2, E3."""
from datetime import date, datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from ..db import MAX_BUCKET, col, full_name, new_id, ser, to_dt, utcnow
from ..security import log_access, require

router = APIRouter(prefix="/patients/{pid}/consultations", tags=["consultations"])


class ConsultationIn(BaseModel):
    motif: str
    pathologie: Optional[str] = None
    notes: Optional[str] = None
    date: Optional[datetime] = None


class ConsultationUpdate(BaseModel):
    version: int                      # version lue par le client (verrouillage optimiste)
    motif: Optional[str] = None
    pathologie: Optional[str] = None
    notes: Optional[str] = None


@router.post("", status_code=201, summary="E2 - Enregistrer une consultation (médecin)")
def creer(pid: str, b: ConsultationIn, user=Depends(require("medecin"))):
    if not col("patients").find_one({"_id": pid}, {"_id": 1}):
        raise HTTPException(404, "Patient inconnu")
    quand = b.date or utcnow()
    cons = {"id": new_id("C"), "date": quand, "motif": b.motif, "version": 1,
            "medecin": {"id": user["_id"], "nom": full_name(user)}}
    if b.pathologie:
        cons["pathologie"] = b.pathologie
    if b.notes:
        cons["notes"] = b.notes
    debut = datetime(quand.year, 1, 1, tzinfo=timezone.utc)
    c = col("consultations")
    # on ajoute dans le paquet de l'année s'il n'est pas plein...
    res = c.update_one({"patient": pid, "debut": debut, "nbConsultations": {"$lt": MAX_BUCKET}},
                       {"$push": {"consultations": cons}, "$inc": {"nbConsultations": 1}})
    if res.matched_count == 0:
        # ... sinon on ouvre un nouveau paquet (suite)
        seq = c.count_documents({"patient": pid, "debut": debut}) + 1
        c.insert_one({"_id": f"CP-{pid}-{quand.year}-{seq}", "patient": pid, "debut": debut,
                      "fin": datetime(quand.year, 12, 31, tzinfo=timezone.utc),
                      "nbConsultations": 1, "consultations": [cons]})
    log_access(pid, user, "modification")
    return ser(cons)


@router.get("", summary="A2 - Consultations d'un patient sur une période")
def lister(pid: str, debut: Optional[date] = None, fin: Optional[date] = None,
           user=Depends(require("medecin", "infirmier"))):
    d = to_dt(debut) if debut else datetime(1900, 1, 1, tzinfo=timezone.utc)
    f = to_dt(fin).replace(hour=23, minute=59, second=59) if fin else datetime(2999, 1, 1, tzinfo=timezone.utc)
    paquets = col("consultations").find({"patient": pid, "debut": {"$lte": f}, "fin": {"$gte": d}})
    out = [x for p in paquets for x in p["consultations"] if d <= x["date"] <= f]
    out.sort(key=lambda x: x["date"], reverse=True)
    log_access(pid, user, "lecture")
    return ser(out)


@router.put("/{cid}", summary="E3 - Modifier avec contrôle de version (médecin)")
def modifier(pid: str, cid: str, b: ConsultationUpdate, user=Depends(require("medecin"))):
    champs = {k: v for k, v in b.model_dump(exclude={"version"}).items() if v is not None}
    if not champs:
        raise HTTPException(422, "Rien à modifier")
    res = col("consultations").update_one(
        {"patient": pid, "consultations": {"$elemMatch": {"id": cid, "version": b.version}}},
        {"$set": {f"consultations.$.{k}": v for k, v in champs.items()},
         "$inc": {"consultations.$.version": 1}})
    if res.modified_count == 0:
        existe = col("consultations").find_one({"patient": pid, "consultations.id": cid}, {"_id": 1})
        if not existe:
            raise HTTPException(404, "Consultation inconnue")
        raise HTTPException(409, "Version obsolète : la fiche a été modifiée entre-temps")
    log_access(pid, user, "modification")
    return {"id": cid, "version": b.version + 1}