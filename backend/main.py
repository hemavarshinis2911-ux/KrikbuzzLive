import os
import re
import json
import hmac
import hashlib
import secrets
import sqlite3
import asyncio
import random
import urllib.request
from datetime import datetime, timezone
from contextlib import asynccontextmanager

from fastapi import (
    FastAPI, HTTPException, Depends, WebSocket, WebSocketDisconnect
)
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr, Field


# ---------------- CONFIGURATION ----------------

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(BASE_DIR, "krikbuzz.db")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

balls = []
clients = set()
event_lock = asyncio.Lock()
security = HTTPBearer()


# ---------------- DATABASE ----------------

def db():
    conn = sqlite3.connect(DB, timeout=20)
    conn.row_factory = sqlite3.Row
    return conn


def initialize_database():
    with db() as conn:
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
                user_id INTEGER NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS balls (
                seq INTEGER PRIMARY KEY,
                runs INTEGER NOT NULL DEFAULT 0,
                wickets INTEGER NOT NULL DEFAULT 0,
                over_number INTEGER NOT NULL DEFAULT 0,
                ball_number INTEGER NOT NULL DEFAULT 0,
                created_at TEXT,
                innings INTEGER DEFAULT 1,
                over_index INTEGER DEFAULT 0,
                outcome TEXT,
                total_runs INTEGER DEFAULT 0,
                commentary TEXT
            )
        """)

        ball_columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(balls)")
        }
        additions = {
            "innings": "INTEGER DEFAULT 1",
            "over_index": "INTEGER DEFAULT 0",
            "outcome": "TEXT",
            "total_runs": "INTEGER DEFAULT 0",
            "commentary": "TEXT",
        }
        for column, definition in additions.items():
            if column not in ball_columns:
                conn.execute(f"ALTER TABLE balls ADD COLUMN {column} {definition}")

        prediction_columns = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(predictions)")
        } if conn.execute("""
            SELECT 1 FROM sqlite_master
            WHERE type='table' AND name='predictions'
        """).fetchone() else set()

        if "predicted_winner" in prediction_columns:
            conn.execute("ALTER TABLE predictions RENAME TO predictions_legacy")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS predictions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                match_id TEXT NOT NULL,
                innings INTEGER NOT NULL,
                over_number INTEGER NOT NULL,
                bucket TEXT NOT NULL,
                points INTEGER NOT NULL DEFAULT 0,
                scored INTEGER NOT NULL DEFAULT 0,
                UNIQUE(user_id, match_id, innings, over_number)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS chats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                match_id TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                text TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)

    load_balls()


def load_balls():
    """Load stored balls and rebuild cumulative scores from ball events."""
    balls.clear()
    totals = {}
    wickets_by_innings = {}
    legal_by_innings = {}

    with db() as conn:
        rows = conn.execute("SELECT * FROM balls ORDER BY seq").fetchall()

        for row in rows:
            innings = row["innings"] or 1
            outcome = row["outcome"] or str(row["runs"] or 0)
            runs = row["runs"] or 0

            totals[innings] = totals.get(innings, 0) + runs
            wickets_by_innings[innings] = wickets_by_innings.get(innings, 0)
            legal_by_innings[innings] = legal_by_innings.get(innings, 0)

            if outcome == "W":
                wickets_by_innings[innings] += 1
            if outcome != "WD":
                legal_by_innings[innings] += 1

            legal_count = legal_by_innings[innings]
            balls.append({
                "type": "ball",
                "seq": row["seq"],
                "innings": innings,
                "over": legal_count // 6,
                "ball": legal_count % 6,
                "over_index": max(0, (legal_count - 1) // 6),
                "runs": runs,
                "wickets": wickets_by_innings[innings],
                "total_runs": totals[innings],
                "outcome": outcome,
                "created_at": row["created_at"],
                "commentary": row["commentary"],
            })


# ---------------- AUTHENTICATION ----------------

class SignupRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


def hash_password(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000
    ).hex()


def create_token(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    with db() as conn:
        conn.execute(
            "INSERT INTO sessions(token, user_id) VALUES (?, ?)",
            (token, user_id),
        )
    return token


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    with db() as conn:
        user = conn.execute("""
            SELECT users.id, users.name, users.email, users.role
            FROM users
            JOIN sessions ON users.id = sessions.user_id
            WHERE sessions.token = ?
        """, (credentials.credentials,)).fetchone()

    if not user:
        raise HTTPException(status_code=401, detail="Invalid authentication token")
    return dict(user)


def require_admin(user=Depends(get_current_user)):
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return user


# ---------------- MATCH / BALL HELPERS ----------------

def get_legal_balls(innings=1):
    return sum(
        1 for ball in balls
        if ball["innings"] == innings and ball["outcome"] != "WD"
    )


def get_match_totals(innings=1):
    selected = [b for b in balls if b["innings"] == innings]
    if not selected:
        return 0, 0
    return selected[-1]["total_runs"], selected[-1]["wickets"]


def bucket_for_runs(runs):
    if runs <= 5:
        return "0-5"
    if runs <= 10:
        return "6-10"
    return "11+"


def score_completed_over(over_index, innings=1):
    with db() as conn:
        row = conn.execute("""
            SELECT COALESCE(SUM(runs), 0)
            FROM balls
            WHERE innings = ? AND over_index = ?
        """, (innings, over_index)).fetchone()
        actual_bucket = bucket_for_runs(row[0])
        bucket_order = ["0-5", "6-10", "11+"]

        predictions = conn.execute("""
            SELECT id, bucket FROM predictions
            WHERE match_id = 'demo'
              AND innings = ?
              AND over_number = ?
              AND scored = 0
        """, (innings, over_index)).fetchall()

        for prediction in predictions:
            if prediction["bucket"] == actual_bucket:
                points = 10
            elif abs(
                bucket_order.index(prediction["bucket"])
                - bucket_order.index(actual_bucket)
            ) == 1:
                points = 3
            else:
                points = 0

            conn.execute(
                "UPDATE predictions SET points = ?, scored = 1 WHERE id = ?",
                (points, prediction["id"]),
            )


def create_ball():
    previous = balls[-1] if balls else None
    seq = previous["seq"] + 1 if previous else 1
    wickets = previous["wickets"] if previous else 0
    total_runs = previous["total_runs"] if previous else 0

    legal_before = get_legal_balls(1)
    over_index = legal_before // 6

    outcome = random.choice([0, 1, 1, 2, 3, 4, 6, "W", "WD"])
    if outcome == "WD":
        runs = 1
        legal = False
    elif outcome == "W":
        runs = 0
        legal = True
        wickets += 1
    else:
        runs = outcome
        legal = True

    total_runs += runs
    legal_after = legal_before + (1 if legal else 0)

    message = {
        "type": "ball",
        "seq": seq,
        "innings": 1,
        "over": legal_after // 6,
        "ball": legal_after % 6,
        "over_index": over_index,
        "runs": runs,
        "wickets": wickets,
        "total_runs": total_runs,
        "outcome": str(outcome),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "commentary": None,
    }

    with db() as conn:
        conn.execute("""
            INSERT INTO balls (
                seq, runs, wickets, over_number, ball_number, created_at,
                innings, over_index, outcome, total_runs
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            seq, runs, wickets, message["over"], message["ball"],
            message["created_at"], 1, over_index, str(outcome), total_runs,
        ))

    balls.append(message)

    if legal_after > 0 and legal_after % 6 == 0:
        score_completed_over(over_index, 1)

    return message


# ---------------- REALTIME / WEBSOCKET ----------------

async def broadcast(message):
    disconnected = set()
    for client in list(clients):
        try:
            await client.send_json(message)
        except Exception:
            disconnected.add(client)
    clients.difference_update(disconnected)



async def ball_simulator():
    while True:
        await asyncio.sleep(3)

        async with event_lock:
            # Stop simulation after 50 legal overs
            if get_legal_balls(1) >= 300:
                print("50 overs completed. Simulation stopped.", flush=True)
                break

            message = create_ball()
            await broadcast(message)

        asyncio.create_task(generate_commentary(message))

# ---------------- AI HELPERS ----------------

def gemini_request(prompt):
    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is not configured")

    url = (
        "https://generativelanguage.googleapis.com/v1beta/"
        f"models/{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    )
    payload = {"contents": [{"parts": [{"text": prompt}]}]}
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with urllib.request.urlopen(request, timeout=15) as response:
        result = json.loads(response.read().decode("utf-8"))

    return result["candidates"][0]["content"]["parts"][0]["text"].strip()


async def generate_commentary(message):
    prompt = f"""
Generate exactly one short cricket commentary sentence.
Use only the supplied ball data. Do not invent player names or statistics.
Ball data: {json.dumps(message)}
"""
    try:
        commentary = await asyncio.to_thread(gemini_request, prompt)
    except Exception:
        commentary = (
            f"Ball update: {message['runs']} run(s), "
            f"{message['wickets']} wicket(s)."
        )

    with db() as conn:
        conn.execute(
            "UPDATE balls SET commentary = ? WHERE seq = ?",
            (commentary, message["seq"]),
        )

    async with event_lock:
        await broadcast({
            "type": "commentary",
            "seq": message["seq"],
            "commentary": commentary,
        })


def moderate_message(message_text):
    prompt = f"""
You are a chat safety moderator for a cricket fan community.
Block harassment, threats, hate speech, and abusive language.
Return only JSON: {{"allowed": true}} or {{"allowed": false}}.
Message: {message_text}
"""
    result = gemini_request(prompt)
    match = re.search(r"\{.*\}", result, re.DOTALL)
    if not match:
        raise RuntimeError("Invalid moderation response")
    return json.loads(match.group())["allowed"] is True


# ---------------- REQUEST MODELS ----------------

class PredictionRequest(BaseModel):
    innings: int = Field(ge=1)
    over: int = Field(ge=0)
    bucket: str


class ChatRequest(BaseModel):
    text: str = Field(min_length=1, max_length=500)


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)


# ---------------- APPLICATION LIFESPAN ----------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize_database()

    simulator_task = asyncio.create_task(ball_simulator())

    try:
        yield
    finally:
        simulator_task.cancel()
        try:
            await simulator_task
        except asyncio.CancelledError:
            pass


# IMPORTANT: Create the FastAPI app before declaring any @app routes.
app = FastAPI(
    title="Krikbuzz Live",
    version="2.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------- AUTH API ----------------

@app.post("/api/auth/signup")
def signup(data: SignupRequest):
    salt = secrets.token_hex(16)
    password_hash = hash_password(data.password, salt)

    admin_emails = {
        item.strip().lower()
        for item in os.getenv("ADMIN_EMAILS", "").split(",")
        if item.strip()
    }
    role = "admin" if data.email.lower() in admin_emails else "fan"

    try:
        with db() as conn:
            cursor = conn.execute("""
                INSERT INTO users (name, email, password_hash, salt, role)
                VALUES (?, ?, ?, ?, ?)
            """, (
                data.name.strip(), data.email.lower(),
                password_hash, salt, role,
            ))
            user_id = cursor.lastrowid
        token = create_token(user_id)
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Email already registered")

    return {
        "token": token,
        "user": {
            "id": user_id,
            "name": data.name.strip(),
            "email": data.email.lower(),
            "role": role,
        },
    }


@app.post("/api/auth/login")
def login(data: LoginRequest):
    with db() as conn:
        user = conn.execute(
            "SELECT * FROM users WHERE email = ?",
            (data.email.lower(),),
        ).fetchone()

    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    candidate_hash = hash_password(data.password, user["salt"])
    if not hmac.compare_digest(candidate_hash, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token = create_token(user["id"])
    return {
        "token": token,
        "user": {
            "id": user["id"],
            "name": user["name"],
            "email": user["email"],
            "role": user["role"],
        },
    }


@app.get("/api/auth/me")
def current_user(user=Depends(get_current_user)):
    return user


@app.post("/api/auth/logout")
def logout(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    user=Depends(get_current_user),
):
    with db() as conn:
        conn.execute(
            "DELETE FROM sessions WHERE token = ?",
            (credentials.credentials,),
        )
    return {"message": "Logged out"}


# ---------------- HEALTH / MATCH / BALL API ----------------

@app.get("/")
def home():
    return {"message": "Welcome to Krikbuzz Live"}


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/matches")
def get_matches():
    legal = get_legal_balls(1)
    total_runs, wickets = get_match_totals(1)
    overs = f"{legal // 6}.{legal % 6}"
    run_rate = round(total_runs / (legal / 6), 2) if legal else 0

    return {
        "matches": [{
            "id": "demo",
            "team1": "India",
            "team2": "Australia",
            "status": "Live simulation",
            "runs": total_runs,
            "wickets": wickets,
            "overs": overs,
            "run_rate": run_rate,
        }]
    }


@app.get("/api/matches/{match_id}/balls")
def get_balls(match_id: str, since: int = 0):
    if match_id != "demo":
        raise HTTPException(status_code=404, detail="Match not found")
    return {"balls": [ball for ball in balls if ball["seq"] > since]}


# ---------------- WEBSOCKET ROUTE ----------------

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    match_id = websocket.query_params.get("matchId", "demo")
    try:
        since = max(0, int(websocket.query_params.get("since", "0")))
    except ValueError:
        await websocket.close(code=1008)
        return

    if match_id != "demo":
        await websocket.close(code=1008)
        return

    await websocket.accept()
    async with event_lock:
        for ball in balls:
            if ball["seq"] > since:
                await websocket.send_json(ball)
        clients.add(websocket)

    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        clients.discard(websocket)
    except Exception:
        clients.discard(websocket)


# ---------------- PREDICTIONS / LEADERBOARD ----------------
@app.post("/api/matches/{match_id}/predictions")
def submit_prediction(
    match_id: str,
    data: PredictionRequest,
    user=Depends(get_current_user),
):
    if match_id != "demo":
        raise HTTPException(status_code=404, detail="Match not found")

    if data.innings != 1:
        raise HTTPException(status_code=400, detail="Demo match currently supports innings 1 only")

    if data.bucket not in {"0-5", "6-10", "11+"}:
        raise HTTPException(status_code=400, detail="Invalid bucket")

    legal = get_legal_balls(1)
    current_over = (legal + 5) // 6

    if data.over != current_over:
        raise HTTPException(
            status_code=400,
            detail=f"Prediction must be for upcoming over {current_over}"
        )

    with db() as conn:
        try:
            conn.execute("""
                INSERT INTO predictions (
                    user_id, match_id, innings, over_number, bucket
                ) VALUES (?, ?, ?, ?, ?)
            """, (user["id"], match_id, data.innings, data.over, data.bucket))
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=409, detail="You already predicted for this over")

    return {"message": "Prediction submitted successfully"}


@app.get("/api/matches/{match_id}/leaderboard")
def get_leaderboard(match_id: str):
    if match_id != "demo":
        raise HTTPException(status_code=404, detail="Match not found")

    with db() as conn:
        rows = conn.execute("""
            SELECT users.name,
                   COALESCE(SUM(predictions.points), 0) AS points,
                   COUNT(predictions.id) AS predictions
            FROM predictions
            JOIN users ON users.id = predictions.user_id
            WHERE predictions.match_id = ?
            GROUP BY users.id
            ORDER BY points DESC, predictions DESC
            LIMIT 20
        """, (match_id,)).fetchall()

    return {"leaderboard": [dict(row) for row in rows]}


# ---------------- FAN CHAT ----------------

@app.post("/api/matches/{match_id}/chat")
async def send_chat(
    match_id: str,
    data: ChatRequest,
    user=Depends(get_current_user),
):
    if match_id != "demo":
        raise HTTPException(status_code=404, detail="Match not found")

    now = datetime.now(timezone.utc).isoformat()
    with db() as conn:
        recent = conn.execute("""
            SELECT COUNT(*) FROM chats
            WHERE user_id = ?
              AND julianday(created_at) >= julianday('now', '-10 seconds')
        """, (user["id"],)).fetchone()[0]
    if recent >= 5:
        raise HTTPException(status_code=429, detail="Chat rate limit exceeded")

    try:
        allowed = await asyncio.to_thread(moderate_message, data.text)
    except Exception as exc:
        print(
            f"AI MODERATION ERROR: {type(exc).__name__}: {exc}",
            flush=True
        )
        raise HTTPException(
            status_code=503,
            detail="AI moderation unavailable; message was not sent",
        )

    if not allowed:
        raise HTTPException(status_code=422, detail="Message blocked by moderation")

    with db() as conn:
        cursor = conn.execute("""
            INSERT INTO chats (match_id, user_id, name, text, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, (match_id, user["id"], user["name"], data.text.strip(), now))
        chat_id = cursor.lastrowid

    message = {
        "type": "chat",
        "id": chat_id,
        "name": user["name"],
        "text": data.text.strip(),
        "created_at": now,
    }
    async with event_lock:
        await broadcast(message)
    return message


@app.get("/api/matches/{match_id}/chat")
def get_chat(match_id: str):
    if match_id != "demo":
        raise HTTPException(status_code=404, detail="Match not found")
    with db() as conn:
        rows = conn.execute("""
            SELECT id, name, text, created_at
            FROM chats
            WHERE match_id = ?
            ORDER BY id DESC LIMIT 50
        """, (match_id,)).fetchall()
    return {"messages": [dict(row) for row in reversed(rows)]}


# ---------------- ASK THE MATCH ----------------

@app.post("/api/matches/{match_id}/ask")
async def ask_match(
    match_id: str,
    data: AskRequest,
    user=Depends(get_current_user),
):
    if match_id != "demo":
        raise HTTPException(status_code=404, detail="Match not found")

    legal = get_legal_balls(1)
    total_runs, wickets = get_match_totals(1)
    stats = {
        "total_runs": total_runs,
        "wickets": wickets,
        "legal_balls": legal,
        "overs": f"{legal // 6}.{legal % 6}",
        "run_rate": round(total_runs / (legal / 6), 2) if legal else 0,
        "recent_balls": balls[-20:],
    }

    prompt = f"""
You are Krikbuzz Live Ask the Match assistant.
Answer only from the stored data below. Do not infer or invent player names,
teams, scores, or statistics. If the stored data cannot answer the question,
say that the information is not available. Be concise.
Stored match data: {json.dumps(stats)}
Question: {data.question}
"""
    try:
        answer = await asyncio.to_thread(gemini_request, prompt)
    except Exception:
        answer = "Ask the Match AI is unavailable. Please configure the Gemini API key."
    return {"answer": answer}


# ---------------- ADMIN SIMULATION ----------------

@app.post("/api/matches/{match_id}/simulate")
async def admin_simulate(
    match_id: str,
    user=Depends(require_admin),
):
    if match_id != "demo":
        raise HTTPException(status_code=404, detail="Match not found")
    async with event_lock:
        message = create_ball()
        await broadcast(message)
    asyncio.create_task(generate_commentary(message))
    return {"message": "Ball simulated", "ball": message}

