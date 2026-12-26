# 🏏 Krikbuzz Live – System Architecture

## 1. Project Overview

Krikbuzz Live is a web-based cricket match centre designed to provide users with match information, recent ball updates, over predictions, and leaderboard functionality.

The application follows a frontend-backend architecture with a REST API, WebSocket communication, and SQLite database.

## 2. System Architecture

```mermaid
flowchart TD
    A[User / Browser] --> B[Frontend - HTML, CSS, JavaScript]
    B --> C[FastAPI Backend]
    C --> D[Authentication]
    C --> E[Match and Ball APIs]
    C --> F[Prediction APIs]
    C --> G[Leaderboard APIs]
    C --> H[WebSocket]
    D --> I[(SQLite Database)]
    E --> I
    F --> I
    G --> I
    H --> C
```

## 3. Technology Stack

| Component | Technology |
|---|---|
| Frontend | HTML, CSS, JavaScript |
| Backend | Python, FastAPI |
| Database | SQLite |
| API Communication | REST API |
| Live Communication | WebSocket |
| Deployment | Render |
| Version Control | GitHub |

## 4. Frontend Architecture

The frontend provides the user interface for interacting with the application.

Main responsibilities:

- User registration and login.
- Displaying cricket match information.
- Showing recent deliveries.
- Selecting innings and overs.
- Submitting over predictions.
- Displaying leaderboard information.

The frontend communicates with the backend through API requests and WebSocket connections.

## 5. Backend Architecture

The backend is developed using Python FastAPI.

Main responsibilities:

- User authentication and session management.
- Processing match-related requests.
- Managing ball information.
- Validating prediction submissions.
- Generating leaderboard information.
- Handling WebSocket connections.
- Restricting match simulation to admin users.

## 6. Database Design

The application uses SQLite for persistent data storage.

### Users

Stores registered user information.

Observed fields:

- id
- name
- email
- password_hash
- salt
- role

### Sessions

Used for associating authenticated sessions with users.

### Balls

Stores match delivery information, including:

- Sequence number
- Innings
- Over
- Ball number
- Runs
- Wickets
- Total runs
- Outcome
- Creation timestamp

### Predictions

Supports storing and retrieving user over predictions.

### Leaderboard

Displays user prediction points and prediction counts.

*Note: Verify the exact table names and columns against the database initialization code before treating this as the complete physical database schema.*

## 7. Authentication and Security

- User authentication is handled by the backend.
- Passwords are stored using password hashing and salt.
- Authenticated requests use bearer tokens.
- Admin-only operations use role-based access control.
- Admin email configuration uses the ADMIN_EMAILS environment variable.
- Sensitive configuration values are kept outside the source code.

## 8. API Communication

The application uses REST API endpoints for:

- Health checks.
- User signup and login.
- User authentication.
- Match information.
- Ball information.
- Prediction submission.
- Leaderboard information.
- Admin match simulation.

WebSocket communication is used for live update functionality.

Refer to the deployed API documentation for the available endpoints:

https://krikbuzzlive-0ll1.onrender.com/docs

## 9. Deployment Architecture

The application is deployed using Render.

- Frontend: Render Static Site.
- Backend: Render Web Service.
- Database: SQLite.
- Source Code: GitHub.

Frontend and backend communicate through the deployed API endpoints.

## 10. Design Decisions and Trade-offs

### FastAPI

Chosen for building lightweight Python APIs and supporting asynchronous communication.

### SQLite

Chosen for simple database integration and persistent local storage.

### REST API

Used for structured communication between frontend and backend.

### WebSocket

Used to support real-time communication.

### Role-Based Access

Separates regular user functionality from administrator-only match simulation.

## 11. Current Implementation Status

| Feature | Status |
|---|---|
| Frontend deployment | Available |
| Backend deployment | Available |
| User authentication | Tested |
| Match dashboard | Tested |
| Prediction submission | Tested |
| Leaderboard | Tested |
| Admin simulation | Pending verification |
| Live score updates | Pending verification |

## 12. Future Improvements

- Integration with reliable live cricket data sources.
- Improved real-time score synchronization.
- Enhanced prediction analytics.
- Additional match statistics.
- Improved database scalability.

---

**Project:** Krikbuzz Live

**Developer:** Hemavarshini
