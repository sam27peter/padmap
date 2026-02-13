from fastapi import FastAPI, Depends
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from pydantic import BaseModel
import math

from database import engine, SessionLocal, Base
import models

Base.metadata.create_all(bind=engine)

app = FastAPI()

# Serve frontend
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/app", response_class=HTMLResponse)
def serve_app():
    with open("static/index.html", "r", encoding="utf-8") as f:
        return f.read()

# Dependency
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

class UserCreate(BaseModel):
    name: str

class LocationUpdate(BaseModel):
    latitude: float
    longitude: float

class EmergencyCreate(BaseModel):
    requester_id: int
    latitude: float
    longitude: float

# Haversine
def haversine(lat1, lon1, lat2, lon2):
    R = 6371
    dLat = math.radians(lat2 - lat1)
    dLon = math.radians(lon2 - lon1)

    a = (
        math.sin(dLat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(dLon / 2) ** 2
    )

    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c

@app.post("/create-user")
def create_user(user: UserCreate, db: Session = Depends(get_db)):
    new_user = models.User(name=user.name)
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user

@app.post("/update-location/{user_id}")
def update_location(user_id: int, location: LocationUpdate, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.id == user_id).first()
    user.latitude = location.latitude
    user.longitude = location.longitude
    db.commit()
    return {"message": "Location updated"}

@app.post("/request-emergency")
def request_emergency(data: EmergencyCreate, db: Session = Depends(get_db)):
    request = models.EmergencyRequest(
        requester_id=data.requester_id,
        latitude=data.latitude,
        longitude=data.longitude
    )
    db.add(request)
    db.commit()
    db.refresh(request)

    helpers = db.query(models.User).filter(models.User.is_available == True).all()

    nearby_helpers = []
    for helper in helpers:
        if helper.latitude and helper.longitude:
            distance = haversine(
                data.latitude, data.longitude,
                helper.latitude, helper.longitude
            )
            if distance <= 5:
                nearby_helpers.append({
                    "helper_id": helper.id,
                    "distance_km": round(distance, 2)
                })

    return {
        "request_id": request.id,
        "nearby_helpers": nearby_helpers
    }

@app.post("/accept-request/{request_id}/{helper_id}")
def accept_request(request_id: int, helper_id: int, db: Session = Depends(get_db)):
    request = db.query(models.EmergencyRequest).filter(models.EmergencyRequest.id == request_id).first()

    if request.status != "pending":
        return {"message": "Request already taken"}

    request.helper_id = helper_id
    request.status = "accepted"

    helper = db.query(models.User).filter(models.User.id == helper_id).first()
    helper.is_available = False

    db.commit()

    return {"message": "Request accepted"}
