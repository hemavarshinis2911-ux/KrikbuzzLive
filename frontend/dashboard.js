
const API = "https://krikbuzzlive-0ll1.onrender.com";
const WS_URL = "wss://krikbuzzlive-0ll1.onrender.com";
const token = sessionStorage.getItem("access_token");

if (!token) {
    window.location.href = "index.html";
}

// ---------------- AUTHENTICATION ----------------

async function loadUser() {
    try {
        const response = await fetch(`${API}/api/auth/me`, {
            headers: { Authorization: `Bearer ${token}` }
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

// ---------------- LIVE SCOREBOARD ----------------

const runsElement = document.getElementById("runs");
const wicketsElement = document.getElementById("wickets");
const oversElement = document.getElementById("overs");
const recentBallsElement = document.getElementById("recentBalls");

// Optional: add an element with id="runRate" in index.html
const runRateElement = document.getElementById("runRate");

let latestSeq = 0;
let socket = null;
let reconnectTimer = null;
let reconnectDelay = 2000;
let dashboardStarted = false;

function updateScoreboard(data) {
    if (runsElement) {
        runsElement.textContent = data.runs ?? data.total_runs ?? 0;
    }

    if (wicketsElement) {
        wicketsElement.textContent = data.wickets ?? 0;
    }

    if (oversElement) {
        oversElement.textContent = data.overs ??
            `${data.over ?? 0}.${data.ball ?? 0}`;
    }

    if (runRateElement && data.run_rate !== undefined) {
        runRateElement.textContent = data.run_rate;
    }
}

function displayBall(ball) {
    if (!ball || !Number.isInteger(ball.seq) || ball.seq <= latestSeq) {
        return;
    }

    latestSeq = ball.seq;

    updateScoreboard(ball);

    if (!recentBallsElement) return;

    const delivery = document.createElement("span");

    delivery.textContent =
        ball.outcome === "W" ? "Wicket" :
        ball.outcome === "WD" ? "Wide" :
        `${ball.runs ?? 0} run(s)`;

    delivery.style.display = "inline-block";
    delivery.style.margin = "5px";
    delivery.style.padding = "8px";
    delivery.style.background = "#1b4332";
    delivery.style.color = "white";
    delivery.style.borderRadius = "6px";

    if (recentBallsElement.textContent.includes("Waiting for deliveries")) {
        recentBallsElement.textContent = "";
    }

    recentBallsElement.prepend(delivery);

    while (recentBallsElement.children.length > 12) {
        recentBallsElement.lastElementChild.remove();
    }
}

// Load current match summary, including run rate.
async function loadMatchScore() {
    try {
        const response = await fetch(`${API}/api/matches`);

        if (!response.ok) {
            throw new Error("Match score loading failed");
        }

        const data = await response.json();
        const match = data.matches?.find(item => item.id === "demo");

        if (match) {
            updateScoreboard(match);
        }

    } catch (error) {
        console.error("Scoreboard error:", error);
    }
}

// Load previous deliveries before connecting WebSocket.
async function loadInitialBalls() {
    try {
        const response = await fetch(
            `${API}/api/matches/demo/balls?since=0`
        );

        if (!response.ok) {
            throw new Error("Ball feed failed");
        }

        const data = await response.json();

        (data.balls || []).forEach(ball => {
            displayBall(ball);
        });

    } catch (error) {
        if (recentBallsElement) {
            recentBallsElement.textContent =
                "Unable to load ball feed.";
        }
        console.error(error);
    }
}

// ---------------- WEBSOCKET ----------------

function connectLiveScore() {
    if (socket &&
        (socket.readyState === WebSocket.OPEN ||
         socket.readyState === WebSocket.CONNECTING)) {
        return;
    }

    clearTimeout(reconnectTimer);

    socket = new WebSocket(
        `${WS_URL}/ws?matchId=demo&since=${latestSeq}`
    );

    socket.onopen = () => {
        console.log("WebSocket connected");
        reconnectDelay = 2000;
    };

    socket.onmessage = (event) => {
        try {
            const data = JSON.parse(event.data);

            if (data.type === "ball") {
                displayBall(data);
            }

            if (data.type === "commentary") {
                console.log("AI Commentary:", data.commentary);
            }

            if (data.type === "chat") {
                console.log("New chat message:", data);
            }

        } catch (error) {
            console.error("Invalid WebSocket message:", error);
        }
    };

    socket.onclose = () => {
        console.log("WebSocket disconnected. Reconnecting...");

        reconnectTimer = setTimeout(() => {
            connectLiveScore();
        }, reconnectDelay);

        reconnectDelay = Math.min(reconnectDelay * 2, 15000);
    };

    socket.onerror = () => {
        if (socket) socket.close();
    };
}

// ---------------- PREDICTION UI ----------------

const predictionCard = document.querySelector(".prediction-card");

if (predictionCard) {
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

    document.getElementById("submitPrediction")
        .addEventListener("click", async () => {

            const over = Number(
                document.getElementById("overSelect").value
            );

            const bucket =
                document.getElementById("bucketSelect").value;

            const message =
                document.getElementById("predictionMessage");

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
                            over,
                            bucket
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
}

// ---------------- LEADERBOARD ----------------

async function loadLeaderboard() {
    const leaderboard = document.getElementById("leaderboard");

    if (!leaderboard) return;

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
        leaderboard.textContent = "Unable to load leaderboard.";
    }
}

// ---------------- START DASHBOARD ----------------

async function startDashboard() {
    if (dashboardStarted) return;
    dashboardStarted = true;

    await loadUser();
    await loadInitialBalls();
    await loadMatchScore();

    connectLiveScore();
    loadLeaderboard();

    // Refresh match summary and run rate periodically.
    setInterval(loadMatchScore, 10000);

    // Refresh leaderboard periodically.
    setInterval(loadLeaderboard, 15000);
}

startDashboard();
