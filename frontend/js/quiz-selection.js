// --- Initialize Services ---
const db = firebase.firestore();
const auth = firebase.auth();

// --- DOM Elements ---
const startVaBtn = document.getElementById('startVaBtn');
const startVarcBtn = document.getElementById('startVarcBtn');
const startQaBtn = document.getElementById('startQaBtn');
const startLrdiBtn = document.getElementById('startLrdiBtn');
const selectionContainer = document.querySelector('.selection-container');

let currentUserId = null;

console.log("Quiz Selection Page: Waiting for user authentication...");

// Listen for user auth state
auth.onAuthStateChanged(user => {
    if (user) {
        console.log("Quiz Selection Page: User is signed in.", user.uid);
        currentUserId = user.uid;
        selectionContainer.style.display = 'block'; // Show buttons only after user is confirmed
    } else {
        // If no user, redirect to login
        console.log("Quiz Selection Page: No user found, redirecting to login.");
        window.location.href = 'login.html';
    }
});

// --- Event Listeners ---
startVaBtn.addEventListener('click', () => {
    handleQuizStart('VA');
});

startVarcBtn.addEventListener('click', () => {
    handleQuizStart('VARC');
});

startQaBtn.addEventListener('click', () => {
    handleQuizStart('QA');
});

startLrdiBtn.addEventListener('click', () => {
    handleQuizStart('LRDI');
});

// --- Main Logic to Check for Attempts ---
async function handleQuizStart(quizType) {
    if (!currentUserId) {
        alert('Please wait, still verifying user...');
        return;
    }

    console.log(`Quiz Selection Page: Starting check for ${quizType} quiz.`);
    const today = new Date().toLocaleDateString("en-CA");
    const attemptRef = db.collection('users').doc(currentUserId).collection('attempts').doc(today);

    try {
        const attemptDoc = await attemptRef.get();
        const attemptData = attemptDoc.data();
        const fieldToCheck = quizType.toLowerCase() + '_completed';

        if (attemptDoc.exists && attemptData[fieldToCheck]) {
            alert("You have already attempted the " + quizType + " quiz for today. Please come back tomorrow!");
        } else {
            console.log(`Quiz Selection Page: No previous attempt found. Proceeding to ${quizType} quiz.`);
            localStorage.setItem('selectedQuiz', quizType);
            window.location.href = 'quiz.html';
        }
    } catch (error) {
        console.error("Error checking quiz attempts:", error);
        alert("Could not verify your quiz attempt status. Please try again.");
    }
}