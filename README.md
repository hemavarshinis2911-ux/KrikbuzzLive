# 🏏 Krikbuzz Live

**Your Live Cricket Match Centre**

Krikbuzz Live is a web-based cricket match centre that allows users to view match scores, recent deliveries, make over predictions, and track their points through a leaderboard.

## 🚀 Features

- User Registration and Login
- Live Cricket Match Dashboard
- Match Score and Over Display
- Recent Deliveries
- Over Prediction System
- Prediction Submission
- Leaderboard and Points Display
- REST API Integration
- WebSocket Support
- Admin-controlled Match Simulation

## 🛠️ Technologies Used

**Frontend**
- HTML
- CSS
- JavaScript

**Backend**
- Python
- FastAPI
- REST API
- WebSocket

**Database**
- SQLite

**Deployment**
- Render
- GitHub

## 🌐 Live Application

- Frontend: https://krikbuzzlive-frontend.onrender.com
- Backend API: https://krikbuzzlive-0ll1.onrender.com
- API Documentation: https://krikbuzzlive-0ll1.onrender.com/docs

## 📂 Project Structure

```text
KrikbuzzLive/
│
├── backend/
│   ├── main.py
│   └── requirements.txt
│
├── frontend/
│   ├── index.html
│   ├── dashboard.js
│   └── style.css
│
├── .gitignore
├── env.example
├── ARCHITECTURE.md
└── README.md
```

*Check the actual folder contents and adjust filenames if needed.*

## ⚙️ Local Setup

### 1. Clone Repository

```bash
git clone https://github.com/hemavarshinis2911-ux/KrikbuzzLive.git
cd KrikbuzzLive
```

### 2. Install Backend Dependencies

```bash
python -m venv venv
```

Activate the environment:

Windows:
```bash
venv\Scripts\activate
```

Install dependencies:

```bash
pip install -r backend/requirements.txt
```

### 3. Start Backend

```bash
uvicorn main:app --app-dir backend --reload --port 8001
```

### 4. Start Frontend

Open another terminal:

```bash
python -m http.server 5500 --directory frontend
```

Open:

http://127.0.0.1:5500

## 🔐 Environment Configuration

Refer to `env.example` for the environment variables required by the application.

Configure the required variables in your local environment or deployment platform.

The `ADMIN_EMAILS` variable identifies email addresses that receive the admin role during account registration.

Never commit passwords, authentication tokens, or production secrets.

## 🧪 Testing

| Test | Status |
|---|---|
| Backend health endpoint | Tested |
| User Signup | Tested |
| User Login | Tested |
| Dashboard loading | Tested |
| Prediction submission | Tested |
| Leaderboard display | Tested |
| Public website access | Tested |
| Admin match simulation | Pending final verification |
| WebSocket live updates | Pending final verification |

### Test Accounts

No shared test credentials are provided. Users can create their own accounts through the Signup page.

## 📊 Feature Status

- Frontend deployment: Available
- Backend deployment: Available
- Authentication: Tested
- Prediction system: Tested
- Leaderboard: Tested
- Admin simulation: Requires admin configuration and verification
- Live score updates: Requires final verification

## 🏗️ Architecture

Refer to [ARCHITECTURE.md](ARCHITECTURE.md) for the system architecture, database model, API flow, and design decisions.

## 🤖 AI Usage Log

ChatGPT was used as an assistance tool for understanding concepts, debugging errors, reviewing code, and improving project documentation.

All implementation and testing decisions were reviewed during development.

## 👩‍💻 Developer

**Hemavarshini**

GitHub: https://github.com/hemavarshinis2911-ux

---

**Krikbuzz Live – Your Live Cricket Match Centre.**
