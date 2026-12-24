
import hashlib
import secrets
import hmac

from pydantic import BaseModel, EmailStr
from fastapi import HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import asyncio
import sqlite3
import random
from datetime import datetime, timezone

DB = "krikbuzz.db"
clients = set()
balls = []

def setup_database():
    with sqlite3.connect(DB) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS balls (
                seq INTEGER PRIMARY KEY,
                runs INTEGER,
                wickets INTEGER,
                over_number INTEGER,
                ball_number INTEGER,
                created_at TEXT
            )
        """)
        rows = conn.execute(
            "SELECT seq, runs, wickets, over_number, ball_number "
            "FROM balls ORDER BY seq"
        ).fetchall()

        for row in rows:
            balls.append({
                "type": "ball",
                "seq": row[0],
                "runs": row[1],
                "wickets": row[2],
                "over": row[3],
                "ball": row[4]
            })

async def broadcast(message):
    disconnected = set()

    for client in clients:
        try:
            await client.send_json(message)
        except Exception:
            disconnected.add(client)

    clients.difference_update(disconnected)

async def ball_simulator():
    while True:
        await asyncio.sleep(3)

        seq = balls[-1]["seq"] + 1 if balls else 1
        previous_wickets = balls[-1]["wickets"] if balls else 0
        previous_legal = sum(
            1 for b in balls if b["ball"] > 0
        )

        outcome = random.choice([0, 1, 1, 2, 3, 4, 6, "W", "WD"])
        legal = outcome != "WD"

        runs = 1 if outcome == "WD" else (
            0 if outcome == "W" else outcome
        )
        wickets = previous_wickets + (1 if outcome == "W" else 0)

        legal_count = previous_legal + (1 if legal else 0)
        over_number = legal_count // 6
        ball_number = legal_count % 6

        message = {
            "type": "ball",
            "seq": seq,
            "runs": runs,
            "wickets": wickets,
            "over": over_number,
            "ball": ball_number,
            "outcome": outcome,
            "created_at": datetime.now(timezone.utc).isoformat()
        }

        balls.append(message)

        with sqlite3.connect(DB) as conn:
            conn.execute("""
                INSERT INTO balls
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                seq, runs, wickets, over_number,
                ball_number, message["created_at"]
            ))

        await broadcast(message)

@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_database()
    task = asyncio.create_task(ball_simulator())
    yield
    task.cancel()

app = FastAPI(title="Krikbuzz Live", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

security = HTTPBearer()

def create_auth_tables():
    with sqlite3.connect(DB) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'fan'
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id)
            )
        """)

create_auth_tables()

class SignupRequest(BaseModel):
    name: str
    email: EmailStr
    password: str

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

def hash_password(password, salt):
    return hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        salt.encode(),
        200000
    ).hex()

@app.post("/api/auth/signup")
def signup(data: SignupRequest):
    if len(data.password) < 8:
        raise HTTPException(
            status_code=400,
            detail="Password must contain at least 8 characters"
        )

    salt = secrets.token_hex(16)
    password_hash = hash_password(data.password, salt)

    try:
        with sqlite3.connect(DB) as conn:
            cursor = conn.execute("""
                INSERT INTO users(name, email, password_hash, salt, role)
                VALUES (?, ?, ?, ?, 'fan')
            """, (data.name, data.email.lower(), password_hash, salt))

            user_id = cursor.lastrowid

        return {
            "message": "Registration successful",
            "user_id": user_id
        }

    except sqlite3.IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="Email already registered"
        )

@app.post("/api/auth/login")
def login(data: LoginRequest):
    with sqlite3.connect(DB) as conn:
        conn.row_factory = sqlite3.Row

        user = conn.execute(
            "SELECT * FROM users WHERE email = ?",
            (data.email.lower(),)
        ).fetchone()

        if not user:
            raise HTTPException(
                status_code=401,
                detail="Invalid email or password"
            )

        password_hash = hash_password(
            data.password, user["salt"]
        )

        if not hmac.compare_digest(
            password_hash, user["password_hash"]
        ):
            raise HTTPException(
                status_code=401,
                detail="Invalid email or password"
            )

        token = secrets.token_urlsafe(32)

        conn.execute(
            "INSERT INTO sessions(token, user_id) VALUES (?, ?)",
            (token, user["id"])
        )

        return {
            "token": token,
            "user": {
                "id": user["id"],
                "name": user["name"],
                "email": user["email"],
                "role": user["role"]
            }
        }

def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    token = credentials.credentials

    with sqlite3.connect(DB) as conn:
        conn.row_factory = sqlite3.Row

        user = conn.execute("""
            SELECT users.id, users.name, users.email, users.role
            FROM users
            JOIN sessions ON users.id = sessions.user_id
            WHERE sessions.token = ?
        """, (token,)).fetchone()

    if not user:
        raise HTTPException(
            status_code=401,
            detail="Invalid authentication token"
        )

    return dict(user)

@app.get("/api/auth/me")
def current_user(user=Depends(get_current_user)):
    return user

@app.get("/")
def home():
    return {
        "message": "Welcome to Krikbuzz Live!",
        "status": "Backend is running"
    }

@app.get("/api/health")
def health():
    return {"status": "ok"}

@app.get("/matches")
def get_matches():
    return {
        "matches": [
            {
                "id": "demo",
                "team1": "India",
                "team2": "Australia",
                "status": "Live"
            }
        ]
    }

@app.get("/api/matches/{match_id}/balls")
def get_balls(match_id: str, since: int = 0):
    return {
        "balls": [
            b for b in balls if b["seq"] > since
        ]
    }

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    clients.add(websocket)

    try:
        match_id = websocket.query_params.get("matchId", "demo")
        since = int(websocket.query_params.get("since", "0"))

        if match_id != "demo":
            await websocket.close(code=1008)
            return

        for ball in balls:
            if ball["seq"] > since:
                await websocket.send_json(ball)

        while True:
            await websocket.receive_text()

    except WebSocketDisconnect:
        clients.discard(websocket)
    except Exception:
        clients.discard(websocket)

# ---------------- PREDICTIONS ----------------

class PredictionRequest(BaseModel):
    match_id: str
    predicted_winner: str


def setup_prediction_table():
    with sqlite3.connect(DB) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS predictions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                match_id TEXT NOT NULL,
                predicted_winner TEXT NOT NULL,
                UNIQUE(user_id, match_id)
            )
        """)


setup_prediction_table()


@app.post("/api/predictions")
def submit_prediction(
    data: PredictionRequest,
    user=Depends(get_current_user)
):
    if data.match_id != "demo":
        raise HTTPException(status_code=400, detail="Invalid match")

    if data.predicted_winner not in ["India", "Australia"]:
        raise HTTPException(
            status_code=400,
            detail="Choose India or Australia"
        )

    with sqlite3.connect(DB) as conn:
        conn.execute("""
            INSERT OR REPLACE INTO predictions
            (user_id, match_id, predicted_winner)
            VALUES (?, ?, ?)
        """, (
            user["id"],
            data.match_id,
            data.predicted_winner
        ))

    return {"message": "Prediction submitted successfully"}


@app.get("/api/predictions/me")
def my_prediction(user=Depends(get_current_user)):
    with sqlite3.connect(DB) as conn:
        conn.row_factory = sqlite3.Row

        result = conn.execute("""
            SELECT match_id, predicted_winner
            FROM predictions
            WHERE user_id = ?
        """, (user["id"],)).fetchall()

    return {"predictions": [dict(row) for row in result]}


@app.get("/api/leaderboard")
def leaderboard():
    with sqlite3.connect(DB) as conn:
        conn.row_factory = sqlite3.Row

        rows = conn.execute("""
            SELECT users.name,
                   COUNT(predictions.id) AS predictions_count
            FROM users
            LEFT JOIN predictions ON users.id = predictions.user_id
            GROUP BY users.id
            ORDER BY predictions_count DESC
            LIMIT 10
        """).fetchall()

    return {"leaderboard": [dict(row) for row in rows]}
