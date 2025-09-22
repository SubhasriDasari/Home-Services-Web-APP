from fastapi import FastAPI, Request, Form, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, EmailStr
from typing import Optional, List
from datetime import datetime, date, time
import uvicorn
from passlib.context import CryptContext
import json
import uuid
import os
import secrets

# Initialize FastAPI app
app = FastAPI(title="ServiceHub - Home Services Booking Platform")

# Mount static files only if folder exists (avoid startup crash)
if os.path.isdir("static"):
    app.mount("/static", StaticFiles(directory="static"), name="static")
else:
    print("Warning: static/ folder not found. Create it if you need static assets.")

# Templates (templates folder must exist)
templates = Jinja2Templates(directory="templates")

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# JWT settings (not used yet)
SECRET_KEY = "your-secret-key-here"
ALGORITHM = "HS256"

# Pydantic models
class User(BaseModel):
    id: str
    email: str
    first_name: str
    last_name: str
    phone: Optional[str] = None
    user_type: str  # "customer" or "provider"
    is_verified: bool = False
    created_at: datetime

class UserCreate(BaseModel):
    email: EmailStr
    password: str
    first_name: str
    last_name: str
    phone: Optional[str] = None
    user_type: str

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class ServiceCategory(BaseModel):
    id: str
    name: str
    description: str
    icon: str
    color: str
    provider_count: int = 0

class ServiceProvider(BaseModel):
    id: str
    user_id: str
    business_name: Optional[str] = None
    specialty: str
    experience: str
    hourly_rate: float
    rating: float = 0.0
    total_jobs: int = 0
    is_available: bool = True
    location: Optional[str] = None
    bio: Optional[str] = None

class Booking(BaseModel):
    id: str
    customer_id: str
    provider_id: str
    service_type: str
    description: Optional[str] = None
    scheduled_date: datetime
    time_slot: str
    status: str = "pending"  # pending, confirmed, in_progress, completed, cancelled
    estimated_cost: Optional[float] = None
    actual_cost: Optional[float] = None
    payment_status: str = "pending"  # pending, paid, refunded
    created_at: datetime

class BookingCreate(BaseModel):
    provider_id: str
    service_type: str
    description: Optional[str] = None
    scheduled_date: str
    time_slot: str
    estimated_cost: Optional[float] = None

# In-memory storage (for simplicity)
users_db = {}
providers_db = {}
bookings_db = {}
sessions = {}
service_categories: List[ServiceCategory] = []

# Initialize sample data
def init_sample_data():
    categories = [
        {"name": "Plumbing", "description": "Repairs, installations, emergencies", "icon": "🔧", "color": "blue", "provider_count": 127},
        {"name": "Electrical", "description": "Wiring, fixtures, troubleshooting", "icon": "⚡", "color": "yellow", "provider_count": 89},
        {"name": "House Cleaning", "description": "Regular, deep, move-in cleaning", "icon": "🧹", "color": "green", "provider_count": 203},
        {"name": "Handyman", "description": "Repairs, assembly, maintenance", "icon": "🔨", "color": "red", "provider_count": 156},
        {"name": "Painting", "description": "Interior, exterior, touch-ups", "icon": "🎨", "color": "purple", "provider_count": 94},
        {"name": "HVAC", "description": "Heating, cooling, maintenance", "icon": "❄️", "color": "indigo", "provider_count": 67},
        {"name": "Landscaping", "description": "Design, maintenance, installation", "icon": "🌱", "color": "teal", "provider_count": 112},
    ]

    global service_categories
    service_categories = [ServiceCategory(id=str(uuid.uuid4()), **cat) for cat in categories]

    # Sample users and providers
    sample_users = [
        {"email": "mike.johnson@example.com", "password": "password123", "first_name": "Mike", "last_name": "Johnson", "phone": "(555) 123-4567", "user_type": "provider"},
        {"email": "sarah.miller@example.com", "password": "password123", "first_name": "Sarah", "last_name": "Miller", "phone": "(555) 234-5678", "user_type": "provider"},
        {"email": "david.chen@example.com", "password": "password123", "first_name": "David", "last_name": "Chen", "phone": "(555) 345-6789", "user_type": "provider"},
    ]

    for i, user_data in enumerate(sample_users):
        user_id = str(uuid.uuid4())
        hashed_password = pwd_context.hash(user_data["password"])

        user = User(
            id=user_id,
            email=user_data["email"],
            first_name=user_data["first_name"],
            last_name=user_data["last_name"],
            phone=user_data["phone"],
            user_type=user_data["user_type"],
            is_verified=True,
            created_at=datetime.now()
        )
        users_db[user_id] = {"user": user, "password": hashed_password}

        provider_data = [
            {"business_name": "Johnson Plumbing", "specialty": "Plumbing", "experience": "8+ years experience • 200+ jobs completed", "hourly_rate": 75.00, "rating": 4.9, "total_jobs": 200, "location": "Downtown Area", "bio": "Expert plumber with 8 years of experience"},
            {"business_name": "Miller Electric", "specialty": "Electrical", "experience": "12+ years experience • 350+ jobs completed", "hourly_rate": 85.00, "rating": 4.8, "total_jobs": 350, "location": "Metro Area", "bio": "Master electrician specializing in residential and commercial work"},
            {"business_name": "Chen Cleaning Services", "specialty": "House Cleaning", "experience": "5+ years experience • 180+ jobs completed", "hourly_rate": 40.00, "rating": 4.9, "total_jobs": 180, "location": "City Center", "bio": "Professional house cleaning with eco-friendly products"},
        ][i]

        provider = ServiceProvider(
            id=str(uuid.uuid4()),
            user_id=user_id,
            **provider_data
        )
        providers_db[provider.id] = provider

# Utility functions
def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)

def get_user_by_email(email: str):
    """Return the stored dict {'user': User(...), 'password': hashed} or None"""
    for user_data in users_db.values():
        if user_data["user"].email == email:
            return user_data
    return None

def get_current_user(request: Request):
    """
    Return the User object if a valid session cookie exists, otherwise None.
    """
    session_id = request.cookies.get("session_id")
    if not session_id:
        return None

    user_id = sessions.get(session_id)
    if not user_id:
        return None

    user_data = users_db.get(user_id)
    if not user_data:
        return None

    return user_data["user"]


# Routes
@app.on_event("startup")
async def startup_event():
    init_sample_data()

from fastapi import status

@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    current_user = get_current_user(request)
    # If not logged in, send them to login page (so they see login/register first)
    if not current_user:
        return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)

    # Logged-in users see the normal home page
    return templates.TemplateResponse("index.html", {
        "request": request,
        "current_user": current_user,
        "categories": service_categories,
        "providers": list(providers_db.values())[:3]
    })

@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})

@app.post("/login")
async def login(request: Request, email: str = Form(...), password: str = Form(...)):
    user_data = get_user_by_email(email)
    if not user_data:
        return templates.TemplateResponse("login.html", {
            "request": request,
            "error": "Invalid email or password"
        }, status_code=401)

    hashed = user_data["password"]
    if not verify_password(password, hashed):
        return templates.TemplateResponse("login.html", {
            "request": request,
            "error": "Invalid email or password"
        }, status_code=401)

    # Create session
    session_id = secrets.token_urlsafe(32)
    sessions[session_id] = user_data["user"].id

    response = RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    response.set_cookie(key="session_id", value=session_id, httponly=True, max_age=60*60*24*7)
    return response

@app.get("/register", response_class=HTMLResponse)
async def register_page(request: Request):
    return templates.TemplateResponse("register.html", {"request": request})

@app.post("/register")
async def register(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    first_name: str = Form(...),
    last_name: str = Form(...),
    phone: str = Form(""),
    user_type: str = Form(...)
):
    # Check if user already exists
    if get_user_by_email(email):
        return templates.TemplateResponse("register.html", {
            "request": request,
            "error": "User with this email already exists"
        })

    # Create new user
    user_id = str(uuid.uuid4())
    hashed_password = get_password_hash(password)

    user = User(
        id=user_id,
        email=email,
        first_name=first_name,
        last_name=last_name,
        phone=phone if phone else None,
        user_type=user_type,
        is_verified=False,
        created_at=datetime.now()
    )

    users_db[user_id] = {"user": user, "password": hashed_password}

    # Create session
    session_id = secrets.token_urlsafe(32)
    sessions[session_id] = user_id

    response = RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    response.set_cookie(key="session_id", value=session_id, httponly=True, max_age=60*60*24*7)
    return response

@app.get("/logout")
async def logout(request: Request):
    session_id = request.cookies.get("session_id")
    if session_id and session_id in sessions:
        del sessions[session_id]

    response = RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    response.delete_cookie(key="session_id")
    return response

@app.get("/services", response_class=HTMLResponse)
async def services_page(request: Request, category: Optional[str] = None):
    current_user = get_current_user(request)
    filtered_categories = service_categories

    if category:
        filtered_categories = [cat for cat in service_categories if cat.name.lower() == category.lower()]

    return templates.TemplateResponse("services.html", {
        "request": request,
        "current_user": current_user,
        "categories": filtered_categories,
        "selected_category": category
    })

@app.get("/providers", response_class=HTMLResponse)
async def providers_page(request: Request, category: Optional[str] = None):
    current_user = get_current_user(request)
    providers = list(providers_db.values())

    if category:
        providers = [p for p in providers if category.lower() in p.specialty.lower()]

    # Add user info to providers
    providers_with_users = []
    for provider in providers:
        if provider.user_id in users_db:
            provider_dict = provider.dict()
            provider_dict["user"] = users_db[provider.user_id]["user"]
            providers_with_users.append(provider_dict)

    return templates.TemplateResponse("providers.html", {
        "request": request,
        "current_user": current_user,
        "providers": providers_with_users,
        "selected_category": category
    })

@app.get("/booking/{provider_id}", response_class=HTMLResponse)
async def booking_page(request: Request, provider_id: str):
    current_user = get_current_user(request)
    if not current_user:
        return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)

    if provider_id not in providers_db:
        raise HTTPException(status_code=404, detail="Provider not found")

    provider = providers_db[provider_id]
    provider_user = users_db[provider.user_id]["user"]

    return templates.TemplateResponse("booking.html", {
        "request": request,
        "current_user": current_user,
        "provider": provider,
        "provider_user": provider_user
    })

@app.post("/booking/{provider_id}")
async def create_booking(
    request: Request,
    provider_id: str,
    service_type: str = Form(...),
    description: str = Form(""),
    scheduled_date: str = Form(...),
    time_slot: str = Form(...),
    estimated_cost: float = Form(...)
):
    current_user = get_current_user(request)
    if not current_user:
        return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)

    if provider_id not in providers_db:
        raise HTTPException(status_code=404, detail="Provider not found")

    # parse scheduled datetime safely
    try:
        # Expect scheduled_date like "YYYY-MM-DD" and time_slot like "HH:MM" (24-hour)
        scheduled_dt = datetime.fromisoformat(f"{scheduled_date}T{time_slot}")
    except Exception:
        provider = providers_db.get(provider_id)
        provider_user = users_db[provider.user_id]["user"] if provider else None
        return templates.TemplateResponse("booking.html", {
            "request": request,
            "provider": provider,
            "provider_user": provider_user,
            "error": "Invalid date/time format. Use YYYY-MM-DD and HH:MM."
        }, status_code=400)

    booking_id = str(uuid.uuid4())
    booking = Booking(
        id=booking_id,
        customer_id=current_user.id,
        provider_id=provider_id,
        service_type=service_type,
        description=description,
        scheduled_date=scheduled_dt,
        time_slot=time_slot,
        estimated_cost=estimated_cost,
        created_at=datetime.now()
    )

    bookings_db[booking_id] = booking

    return RedirectResponse(url="/dashboard", status_code=status.HTTP_303_SEE_OTHER)

@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request):
    current_user = get_current_user(request)
    if not current_user:
        return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)

    # Get user's bookings
    user_bookings = []
    if current_user.user_type == "customer":
        user_bookings = [b for b in bookings_db.values() if b.customer_id == current_user.id]
    else:
        user_bookings = [b for b in bookings_db.values() if b.provider_id in [p.id for p in providers_db.values() if p.user_id == current_user.id]]

    # Add provider/customer info to bookings
    bookings_with_info = []
    for booking in user_bookings:
        booking_dict = booking.dict()
        if current_user.user_type == "customer":
            # Add provider info
            provider = providers_db.get(booking.provider_id)
            if provider:
                booking_dict["provider"] = provider
                booking_dict["provider_user"] = users_db[provider.user_id]["user"]
        else:
            # Add customer info
            booking_dict["customer"] = users_db[booking.customer_id]["user"]
        bookings_with_info.append(booking_dict)

    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "current_user": current_user,
        "bookings": bookings_with_info
    })

if __name__ == "__main__":
    # Replace "app" with "app:app" in uvicorn.run if running as a module
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)

