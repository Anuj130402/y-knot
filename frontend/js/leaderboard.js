// --- Initialize Services ---
const db = firebase.firestore();

// --- DOM Elements ---
const rankingsContainer = document.getElementById('rankings-container');
const overallBtn = document.getElementById('overallBtn');
const qaBtn = document.getElementById('qaBtn');
const varcBtn = document.getElementById('varcBtn');
const lrdiBtn = document.getElementById('lrdiBtn');
const tabButtons = [overallBtn, qaBtn, varcBtn, lrdiBtn];

// --- Tab Switching Logic ---
overallBtn.addEventListener('click', () => loadLeaderboard('overall_score', overallBtn));
qaBtn.addEventListener('click', () => loadLeaderboard('qa_score', qaBtn));
varcBtn.addEventListener('click', () => loadLeaderboard('varc_score', varcBtn));


// --- Main Leaderboard Loading Function ---
async function loadLeaderboard(scoreField, activeBtn) {
    // Set active tab style
    tabButtons.forEach(btn => btn.classList.remove('active'));
    activeBtn.classList.add('active');

    rankingsContainer.innerHTML = '<p>Loading rankings...</p>';

    try {
        const querySnapshot = await db.collection('users')
                                      .orderBy(scoreField, 'desc')
                                      .limit(20) // Get the top 20 users
                                      .get();

        if (querySnapshot.empty) {
            rankingsContainer.innerHTML = '<p>No scores recorded yet!</p>';
            return;
        }

        let users = [];
        querySnapshot.forEach(doc => {
            users.push(doc.data());
        });

        renderLeaderboard(users, scoreField);

    } catch (error) {
        console.error("ERROR FETCHING LEADERBOARD:", error);
        rankingsContainer.innerHTML = `<p style="color:red;">Error loading leaderboard. This is likely a missing Firestore Index. Please check the console.</p>`;
    }
}

// --- Renders the list of users ---
function renderLeaderboard(users, scoreField) {
    let rankListHtml = '<ol class="rank-list">';
    users.forEach((user, index) => {
        const score = user[scoreField] || 0; // Use the relevant score, default to 0
        rankListHtml += `
            <li class="rank-item">
                <span>${index + 1}. <span class="name">${user.name}</span></span>
                <span class="score">${score}</span>
            </li>
        `;
    });
    rankListHtml += '</ol>';
    
    rankingsContainer.innerHTML = rankListHtml;
}


// --- Initial Load ---
// Load the "Overall" leaderboard by default when the page opens
window.onload = () => {
    loadLeaderboard('overall_score', overallBtn);
};