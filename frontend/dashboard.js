
const API = "https://krikbuzzlive-0ll1.onrender.com";
const token = sessionStorage.getItem("access_token");

if (!token) {
    window.location.href = "index.html";
}

// AUTHENTICATION
async function loadUser() {
    try {
        const response = await fetch(`${API}/api/auth/me`, {
            headers: {
                Authorization: `Bearer ${token}`
            }
        });

        if (!response.ok) {
            sessionStorage.removeItem("access_token");
            window.location.href = "index.html";
            return;
        }

        const user = await response.json();
        document.getElementById("userName").textContent =
            user.name || user.email || "Cricket Fan";

    } catch (error) {
        document.getElementById("userName").textContent =
            "Unable to load profile";
    }
}

document.getElementById("logoutBtn").addEventListener("click", () => {
    sessionStorage.removeItem("access_token");
    window.location.href = "index.html";
});

// LIVE SCORE
const runsElement = document.getElementById("runs");
const wicketsElement = document.getElementById("wickets");
const oversElement = document.getElementById("overs");
const recentBallsElement = document.getElementById("recentBalls");

let latestSeq = 0;

function displayBall(ball) {
    if (!ball || ball.seq <= latestSeq) return;

    latestSeq = ball.seq;

    runsElement.textContent =
        ball.total_runs ?? ball.runs ?? 0;

    wicketsElement.textContent = ball.wickets ?? 0;

    oversElement.textContent =
        `${ball.over ?? 0}.${ball.ball ?? 0}`;

    const delivery = document.createElement("span");

    delivery.textContent =
        ball.outcome === "W" ? "Wicket" :
        ball.outcome === "WD" ? "Wide" :
        `${ball.runs ?? 0} runs`;

    delivery.style.display = "inline-block";
    delivery.style.margin = "5px";
    delivery.style.padding = "8px";
    delivery.style.background = "#1b4332";
    delivery.style.borderRadius = "6px";

    if (recentBallsElement.textContent === "Waiting for deliveries...") {
        recentBallsElement.textContent = "";
    }

    recentBallsElement.prepend(delivery);

    while (recentBallsElement.children.length > 12) {
        recentBallsElement.lastElementChild.remove();
    }
}

async function loadInitialBalls() {
    try {
        const response = await fetch(
            `${API}/api/matches/demo/balls`,
            {
                headers: {
                    Authorization: `Bearer ${token}`
                }
            }
        );

        if (!response.ok) throw new Error("Ball feed failed");

        const data = await response.json();

        const balls = data.balls || [];

        balls.forEach(ball => {
            displayBall(ball);
        });

    } catch (error) {
        recentBallsElement.textContent =
            "Unable to load ball feed.";
    }
}

function connectLiveScore() {
    const ws = new WebSocket(
        wss://krikbuzzlive-0ll1.onrender.com/ws?matchId=demo&since=${latestSeq}`
    );

    ws.onmessage = (event) => {
        try {
            const data = JSON.parse(event.data);

            if (data.type === "ball") {
                displayBall(data);
            }
        } catch (error) {
            console.error("Invalid live update:", error);
        }
    };

    ws.onclose = () => {
        setTimeout(connectLiveScore, 3000);
    };

    ws.onerror = () => ws.close();
}


 // PREDICTION UI
const predictionCard = document.querySelector(".prediction-card");

predictionCard.innerHTML = `
    <h2>🏆 Over Prediction</h2>

    <label>Innings</label>
    <select id="inningsSelect">
        <option value="1">Innings 1</option>
    </select>

    <label>Over</label>
    <select id="overSelect">
        ${Array.from({ length: 50 }, (_, i) =>
            `<option value="${i}">Over ${i}</option>`
        ).join("")}
    </select>

    <label>Predict runs</label>
    <select id="bucketSelect">
        <option value="0-5">0–5 runs</option>
        <option value="6-10">6–10 runs</option>
        <option value="11+">11+ runs</option>
    </select>

    <button id="submitPrediction">Submit Prediction</button>
    <p id="predictionMessage"></p>
`;

document.getElementById("submitPrediction").addEventListener("click", async () => {
    const over = Number(document.getElementById("overSelect").value);
    const bucket = document.getElementById("bucketSelect").value;
    const message = document.getElementById("predictionMessage");

    try {
        const response = await fetch(
            `${API}/api/matches/demo/predictions`,
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "Authorization": `Bearer ${token}`
                },
                body: JSON.stringify({
                    innings: 1,
                    over: over,
                    bucket: bucket
                })
            }
        );

        const result = await response.json();

        message.textContent = response.ok
            ? (result.message || "Prediction submitted!")
            : (result.detail || "Prediction failed.");

        if (response.ok) {
            loadLeaderboard();
        }
    } catch (error) {
        message.textContent = "Server connection failed.";
    }
});

async function loadLeaderboard() {
    const leaderboard =
        document.getElementById("leaderboard");

    try {
        const response = await fetch(
            `${API}/api/matches/demo/leaderboard`,
            {
                headers: {
                    Authorization: `Bearer ${token}`
                }
            }
        );

        if (!response.ok) {
            throw new Error("Leaderboard loading failed");
        }

        const data = await response.json();

        leaderboard.innerHTML = "";

        if (!data.leaderboard || data.leaderboard.length === 0) {
            leaderboard.textContent = "No predictions yet.";
            return;
        }

        data.leaderboard.forEach((user, index) => {
            const item = document.createElement("p");

            item.textContent =
                `${index + 1}. ${user.name} - ` +
                `${user.points} points ` +
                `(${user.predictions} predictions)`;

            leaderboard.appendChild(item);
        });

    } catch (error) {
        leaderboard.textContent =
            "Unable to load leaderboard.";
    }
}

// START
async function startDashboard() {
    await loadUser();
    await loadInitialBalls();
    connectLiveScore();
    loadLeaderboard();
}

startDashboard();
