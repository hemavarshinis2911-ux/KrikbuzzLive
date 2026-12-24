
const API = "http://127.0.0.1:8001";
const token = sessionStorage.getItem("access_token");

if (!token) {
    window.location.href = "index.html";
}

async function loadUser() {
    try {
        const response = await fetch(`${API}/api/auth/me`, {
            headers: { "Authorization": `Bearer ${token}` }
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
    runsElement.textContent = ball.runs;
    wicketsElement.textContent = ball.wickets;
    oversElement.textContent = `${ball.over}.${ball.ball}`;

    const delivery = document.createElement("span");
    delivery.textContent =
        ball.outcome === "W" ? "Wicket" :
        ball.outcome === "WD" ? "Wide" :
        `${ball.runs} runs`;

    delivery.style.display = "inline-block";
    delivery.style.margin = "5px";
    delivery.style.padding = "8px";
    delivery.style.background = "#1b4332";
    delivery.style.borderRadius = "6px";

    if (latestSeq === 0) recentBallsElement.textContent = "";

    recentBallsElement.prepend(delivery);

    while (recentBallsElement.children.length > 12) {
        recentBallsElement.lastElementChild.remove();
    }

    latestSeq = ball.seq;
}``

function connectLiveScore() {
    const ws = new WebSocket(
        `ws://127.0.0.1:8001/ws?matchId=demo&since=${latestSeq}`
    );

    ws.onmessage = (event) => {
        const ball = JSON.parse(event.data);
        if (ball.type === "ball") displayBall(ball);
    };

    ws.onclose = () => setTimeout(connectLiveScore, 3000);
    ws.onerror = () => ws.close();
}

// PREDICTION
let selectedTeam = "";

const indiaBtn = document.getElementById("indiaBtn");
const australiaBtn = document.getElementById("australiaBtn");
const submitBtn = document.getElementById("submitPrediction");
const predictionMessage = document.getElementById("predictionMessage");

indiaBtn.addEventListener("click", () => {
    selectedTeam = "India";
    predictionMessage.textContent = "India selected";
});

australiaBtn.addEventListener("click", () => {
    selectedTeam = "Australia";
    predictionMessage.textContent = "Australia selected";
});

submitBtn.addEventListener("click", async () => {
    if (!selectedTeam) {
        predictionMessage.textContent = "Please select a team.";
        return;
    }

    try {
        const response = await fetch(`${API}/api/predictions`, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "Authorization": `Bearer ${token}`
            },
            body: JSON.stringify({
                match_id: "demo",
                predicted_winner: selectedTeam
            })
        });

        const result = await response.json();

        predictionMessage.textContent = response.ok
            ? result.message
            : (result.detail || "Prediction failed");
if (response.ok) loadLeaderboard();
    } catch (error) {
        predictionMessage.textContent = "Server connection failed.";
    }
});

// LEADERBOARD
async function loadLeaderboard() {
    const leaderboard = document.getElementById("leaderboard");

    try {
        const response = await fetch(`${API}/api/leaderboard`);
        const data = await response.json();

        leaderboard.innerHTML = "";

        if (!data.leaderboard || data.leaderboard.length === 0) {
            leaderboard.textContent = "No predictions yet.";
            return;
        }

        data.leaderboard.forEach((user, index) => {
            const item = document.createElement("p");
            item.textContent =
                `${index + 1}. ${user.name} - ${user.predictions_count} predictions`;
            leaderboard.appendChild(item);
        });

    } catch (error) {
        leaderboard.textContent = "Unable to load leaderboard.";
    }
}

loadUser();
connectLiveScore();
loadLeaderboard();
