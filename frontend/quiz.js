try {
    const db = firebase.firestore();
    const auth = firebase.auth();
    let currentUser = null, timerInterval = null, quizQuestions = [], currentQuestionIndex = 0, userAnswers = [], currentPassage = null, quizStartTime = null, initialDuration = 0;
    const quizTitle = document.getElementById('quiz-title');
    const timerDisplay = document.getElementById('timer');
    const qaContainer = document.getElementById('qa-container');
    const varcContainer = document.getElementById('varc-container');

    auth.onAuthStateChanged(user => {
        if (user) {
            currentUser = user;
            const selectedQuiz = localStorage.getItem('selectedQuiz');
            if (selectedQuiz) { loadQuiz(selectedQuiz); }
            else { window.location.href = 'quiz-selection.html'; }
        } else {
            alert('You must be logged in to take the quiz.');
            window.location.href = 'login.html';
        }
    });

    const getTodayIST = () => new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });

    // Protect KaTeX LaTeX blocks from being mangled by marked.parse() (e.g., underscores turning into <em>)
    function renderMarkdownWithMath(rawText) {
        const text = String(rawText || "");
        if (typeof marked === "undefined" || !marked.parse) {
            return text;
        }
        const mathBlocks = [];
        const protectedText = text.replace(
            /(\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\)|\$(?!\s)(?:\\.|[^$\\])+\$)/g,
            (match) => {
                const token = `KATEXPLACEHOLDER${mathBlocks.length}END`;
                mathBlocks.push(match);
                return token;
            }
        );
        let html = marked.parse(protectedText);
        mathBlocks.forEach((math, idx) => {
            html = html.replace(`KATEXPLACEHOLDER${idx}END`, () => math);
        });
        return html;
    }

    async function loadQuiz(quizType) {
        quizTitle.textContent = `Daily ${quizType} Quiz`;
        quizQuestions = [], currentQuestionIndex = 0, userAnswers = [], currentPassage = null;
        quizStartTime = Date.now();
        const today = getTodayIST();
        const dailyQuizRef = db.collection("dailyQuizzes").doc(today);
        document.getElementById('calculator-toggle-btn').style.display = 'none';
        document.getElementById('theme-toggle-container').style.display = 'none';
        try {
            const dailyQuizDoc = await dailyQuizRef.get();
            if (!dailyQuizDoc.exists) {
                const container = document.getElementById(`${quizType.toLowerCase()}-container`) || qaContainer;
                container.innerHTML = '<h2>Sorry!</h2><p>Today\'s quiz is not available yet. Please check back later.</p>';
                container.style.display = 'block';
                return;
            }
            const dailyQuizData = dailyQuizDoc.data();
            let questionIdsToFetch = [];
            if (quizType === 'QA' || quizType === 'VA') {
                qaContainer.style.display = 'block';
                varcContainer.style.display = 'none';
                if (quizType === 'QA') {
                    initialDuration = 12;
                    document.getElementById('calculator-toggle-btn').style.display = 'block';
                }
                if (quizType === 'VA') initialDuration = 8;
                startTimer(initialDuration);
                questionIdsToFetch = dailyQuizData[`${quizType.toLowerCase()}QuestionIds`];
            } else if (quizType === 'VARC') {
                qaContainer.style.display = 'none';
                varcContainer.style.display = 'flex';
                initialDuration = 10;
                startTimer(initialDuration);
                document.getElementById('theme-toggle-container').style.display = 'inline-block';
                questionIdsToFetch = dailyQuizData.varcQuestionIds;
                const passageDoc = await db.collection('passages').doc(dailyQuizData.passageId).get();
                currentPassage = passageDoc.data();
            }
            const questionPromises = questionIdsToFetch.map(id => db.collection('questions').doc(id).get());
            const questionDocs = await Promise.all(questionPromises);
            questionDocs.forEach(doc => {
                quizQuestions.push({ id: doc.id, ...doc.data() });
            });
            if (quizQuestions.some(q => !q.question_text)) {
                 throw new Error("One or more question documents could not be found.");
            }
            userAnswers = new Array(quizQuestions.length).fill(null);
            renderCurrentQuestion();
        } catch (error) {
            console.error(`ERROR FETCHING ${quizType} QUIZ:`, error);
            const container = document.getElementById(`${quizType.toLowerCase()}-container`) || qaContainer;
            container.style.display = 'block';
            container.innerHTML = `<h2>Error</h2><p>Could not load the daily quiz. Please try again later.</p>`;
        }
    }
    
    function renderCurrentQuestion() {
        const quizType = localStorage.getItem('selectedQuiz');
        const question = quizQuestions[currentQuestionIndex];
        const inputName = `${quizType.toLowerCase()}-question`;
        let answerHtml = '';
        if (question.question_format === 'tita') {
            const savedAnswer = userAnswers[currentQuestionIndex] || '';
            answerHtml = `<div class="tita-container"><input type="text" id="tita-input" class="tita-input-field" placeholder="Type your answer here" value="${savedAnswer}"></div>`;
        } else {
            let optionsHtml = '';
            (question.options || []).forEach((option, index) => {
                const isChecked = userAnswers[currentQuestionIndex] === option ? 'checked' : '';
                optionsHtml += `<div class="option"><input type="radio" name="${inputName}" id="option-${index}" value="${option}" ${isChecked}><label for="option-${index}">${option}</label></div>`;
            });
            answerHtml = `<div class="options-container">${optionsHtml}</div>`;
        }
        let questionNavHtml = '';
        quizQuestions.forEach((q, index) => {
            const isActive = index === currentQuestionIndex ? 'active' : '';
            const isAnswered = userAnswers[index] !== null && userAnswers[index] !== '' ? 'answered' : '';
            questionNavHtml += `<button class="q-nav-btn ${isActive} ${isAnswered}" data-index="${index}">${index + 1}</button>`;
        });
        const actionButtonsHtml = `<div class="navigation-buttons"><button id="clearBtn">Clear Answer</button><button id="submitBtn">Submit Quiz</button></div>`;
        const containerHtml = `<div class="question-palette">${questionNavHtml}</div><div class="question"><h3>Question ${currentQuestionIndex + 1}/${quizQuestions.length}</h3><div class="question-text">${renderMarkdownWithMath(question.question_text)}</div>${answerHtml}</div>${actionButtonsHtml}`;
        if (quizType === 'VARC') {
            const passageSection = `<div id="passage-section">${currentPassage.passage_text}</div>`;
            const questionSection = `<div id="question-section">${containerHtml}</div>`;
            varcContainer.innerHTML = passageSection + questionSection;
        } else {
             qaContainer.innerHTML = containerHtml;
        }
        document.getElementById('submitBtn').addEventListener('click', submitQuiz);
        document.getElementById('clearBtn').addEventListener('click', clearAnswer);
        document.querySelectorAll('.q-nav-btn').forEach(btn => {
            btn.addEventListener('click', (event) => {
                const index = parseInt(event.target.dataset.index);
                jumpToQuestion(index);
            });
        });
        if (window.renderMathInElement) { renderMathInElement(document.body, { delimiters: [ {left: '$$', right: '$$', display: true}, {left: '$', right: '$', display: false}, {left: '\\(', right: '\\)', display: false}, {left: '\\[', right: '\\]', display: true} ] }); }
    }

    function saveCurrentAnswer() {
        const question = quizQuestions[currentQuestionIndex];
        if (!question) return;

        if (question.question_format === 'tita') {
            const inputElement = document.getElementById('tita-input');
            if (inputElement) {
                userAnswers[currentQuestionIndex] = inputElement.value.trim();
            }
        } else {
            const quizType = localStorage.getItem('selectedQuiz');
            const inputName = `${quizType.toLowerCase()}-question`;
            const selectedOption = document.querySelector(`input[name="${inputName}"]:checked`);
            userAnswers[currentQuestionIndex] = selectedOption ? selectedOption.value : null;
        }
    }

    function clearAnswer() {
        userAnswers[currentQuestionIndex] = null;
        renderCurrentQuestion();
    }

    function jumpToQuestion(index) {
        saveCurrentAnswer();
        currentQuestionIndex = index;
        renderCurrentQuestion();
    }

    async function submitQuiz() {
        saveCurrentAnswer();
        clearInterval(timerInterval);
        const timeTakenInSeconds = Math.round((Date.now() - quizStartTime) / 1000);
        const quizType = localStorage.getItem('selectedQuiz');
        const scoreField = `${quizType.toLowerCase()}_score`;

        if (userAnswers.includes(null) && !confirm('You have unanswered questions. Are you sure you want to submit?')) {
            startTimer(initialDuration);
            return;
        }
        
        let totalScore = 0;
        quizQuestions.forEach((question, index) => {
            const userAnswer = userAnswers[index];
            // Case-insensitive and trim spaces for TITA answers
            const correctAnswer = question.answer;
            let isCorrect = false;
            if (userAnswer) {
                isCorrect = userAnswer.trim().toLowerCase() === correctAnswer.trim().toLowerCase();
            }

            if (isCorrect) {
                totalScore += 3;
            } else if (userAnswer !== null && userAnswer !== '') {
                totalScore -= 1;
            }
        });
        
        const container = (quizType === 'VARC' || quizType === 'LRDI') ? varcContainer : qaContainer;
        if (quizType === 'VARC') {
    container.classList.add('results-view', 'content-container');
}
        container.innerHTML = `<h2>Calculating Results...</h2>`;
        const userRef = db.collection('users').doc(currentUser.uid);
        const today = getTodayIST();
        const attemptRef = db.collection('users').doc(currentUser.uid).collection('attempts').doc(today);
        const completionField = `${quizType.toLowerCase()}_completed`;
        const submissionRef = db.collection('dailySubmissions').doc();

        try {
            const batch = db.batch();
            batch.set(userRef, { name: currentUser.displayName, [scoreField]: firebase.firestore.FieldValue.increment(totalScore), overall_score: firebase.firestore.FieldValue.increment(totalScore) }, { merge: true });
            batch.set(attemptRef, { [completionField]: true }, { merge: true });
            batch.set(submissionRef, { quizDate: today, quizType: quizType, userId: currentUser.uid, userScore: totalScore, timeTaken: timeTakenInSeconds });
            await batch.commit();
            showResults(totalScore);
        } catch (error) {
            console.error("Error submitting quiz and analytics: ", error);
            container.innerHTML = `<h2>Error</h2><p>There was a problem saving your results.</p>`;
        }
    }

    // Replace the entire showResults function in quiz.js

async function showResults(currentUserScore, currentUserTime) {
    const quizType = localStorage.getItem('selectedQuiz');
    const today = getTodayIST();
    try {
        const submissionsSnapshot = await db.collection('dailySubmissions').where('quizDate', '==', today).where('quizType', '==', quizType).orderBy('userScore', 'desc').get();
        const submissions = [];
        submissionsSnapshot.forEach(doc => submissions.push(doc.data()));
        const totalTakers = submissions.length;
        let totalScoreSum = 0, totalTimeSum = 0;
        submissions.forEach(sub => {
            totalScoreSum += sub.userScore || 0;
            totalTimeSum += sub.timeTaken || 0;
        });
        const userRankIndex = submissions.findIndex(sub => sub.userId === currentUser.uid);
        const userRank = userRankIndex !== -1 ? userRankIndex + 1 : "N/A";
        const averageScore = totalTakers > 0 ? (totalScoreSum / totalTakers).toFixed(2) : 0;
        const averageTime = totalTakers > 0 ? Math.round(totalTimeSum / totalTakers) : 0;
        const formatTime = (seconds) => `${Math.floor(seconds / 60)}m ${seconds % 60}s`;

        let analyticsHtml = `<div class="results-summary"><h2>Quiz Complete!</h2><p>Your Score: <strong>${currentUserScore}</strong></p><div style="display: flex; justify-content: space-around; text-align: center; margin-top: 1rem; background-color: #111827; padding: 1rem; border-radius: 0.5rem;"><div><p style="font-size: 0.9rem; color: #9CA3AF;">Your Rank</p><p style="font-size: 1.2rem; font-weight: 700;">${userRank} / ${totalTakers}</p></div><div><p style="font-size: 0.9rem; color: #9CA3AF;">Average Score</p><p style="font-size: 1.2rem; font-weight: 700;">${averageScore}</p></div><div><p style="font-size: 0.9rem; color: #9CA3AF;">Average Time</p><p style="font-size: 1.2rem; font-weight: 700;">${formatTime(averageTime)}</p></div></div></div>`;
        
        let otherQuizzesHtml = '<div class="other-quizzes"><h3>Try Another Quiz:</h3>';
        const allQuizzes = ['QA', 'VARC', 'VA'];
        allQuizzes.forEach(type => {
            if (type !== quizType) {
                otherQuizzesHtml += `<button class="other-quiz-btn" data-type="${type}">${type} Quiz</button>`;
            }
        });
        otherQuizzesHtml += '</div>';

        let solutionsHtml = '';
        quizQuestions.forEach((question, index) => {
            const userAnswer = userAnswers[index];
            const isCorrect = userAnswer && (userAnswer.trim().toLowerCase() === question.answer.trim().toLowerCase());
            
            // THIS IS THE NEW LOGIC TO DISPLAY OPTIONS
            let optionsDisplayHtml = '';
            if (question.question_format !== 'tita' && question.options) {
                optionsDisplayHtml += '<ul class="options-review">';
                question.options.forEach(option => {
                    let className = '';
                    if (option === question.answer) {
                        className = 'correct'; // Style for the correct answer
                    } else if (option === userAnswer) {
                        className = 'incorrect'; // Style for the user's wrong answer
                    }
                    optionsDisplayHtml += `<li class="${className}">${option}</li>`;
                });
                optionsDisplayHtml += '</ul>';
            }

            solutionsHtml += `<div class="result-item" style="border-left: 5px solid ${isCorrect ? '#10B981' : '#F87171'};"><p><strong>Question ${index + 1}:</strong></p><div class="question-text-result">${renderMarkdownWithMath(question.question_text)}</div>${optionsDisplayHtml}<p><strong>Your answer:</strong> ${userAnswer || 'Not Answered'}</p><p><strong>Correct answer:</strong> ${question.answer}</p><div class="mt-2"><em><strong>Solution:</strong> ${renderMarkdownWithMath(question.solution)}</em></div></div>`;
        });
        
        const container = (quizType === 'VARC' || quizType === 'LRDI') ? varcContainer : qaContainer;
        if (quizType === 'VARC') {
    container.classList.add('results-view');
}
        container.innerHTML = analyticsHtml + otherQuizzesHtml + solutionsHtml;

        document.querySelectorAll('.other-quiz-btn').forEach(btn => {
            btn.addEventListener('click', (event) => {
                startNewQuiz(event.target.dataset.type);
            });
        });
        if (window.renderMathInElement) {
    renderMathInElement(document.body, {
        delimiters: [
            {left: '$$', right: '$$', display: true},
            {left: '$', right: '$', display: false},
            {left: '\\(', right: '\\)', display: false},
            {left: '\\[', right: '\\]', display: true}
        ]
    });
}
    } catch (error) {
        console.error("Error fetching analytics:", error);
    }
}
    async function startNewQuiz(quizType) {
        const today = getTodayIST();
        const attemptRef = db.collection('users').doc(currentUser.uid).collection('attempts').doc(today);
        try {
            const attemptDoc = await attemptRef.get();
            const attemptData = attemptDoc.data();
            const fieldToCheck = `${quizType.toLowerCase()}_completed`;
            if (attemptDoc.exists && attemptData[fieldToCheck]) {
                alert(`You have already attempted the ${quizType} quiz for today.`);
            } else {
                localStorage.setItem('selectedQuiz', quizType);
                window.location.reload(); 
            }
        } catch (error) {
            console.error("Error checking quiz attempts:", error);
            alert("Could not verify your quiz attempt status. Please try again.");
        }
    }

    function startTimer(durationInMinutes) {
        if (timerInterval) clearInterval(timerInterval);
        let timer = durationInMinutes * 60;
        timerInterval = setInterval(() => {
            if (!timerDisplay) return;
            let minutes = parseInt(timer / 60, 10);
            let seconds = parseInt(timer % 60, 10);
            minutes = minutes < 10 ? "0" + minutes : minutes;
            seconds = seconds < 10 ? "0" + seconds : seconds;
            timerDisplay.textContent = minutes + ":" + seconds;
            if (--timer < 0) {
                clearInterval(timerInterval);
                alert("Time's up! Your quiz will be submitted automatically.");
                submitQuiz();
            }
        }, 1000);
    }

} catch (error) {
    console.error('---------- FATAL SCRIPT ERROR ----------', error);
    alert('A fatal error occurred. Check the console for details.');
}
// Replace the entire Calculator and Theme Toggle sections at the end of quiz.js with this

document.addEventListener('DOMContentLoaded', () => {
    // --- CALCULATOR LOGIC ---
    const calculator = document.getElementById('calculator-container');
    const calcDisplay = document.getElementById('calc-display');
    const calcKeys = document.querySelector('.calculator-keys');
    const toggleButton = document.getElementById('calculator-toggle-btn');
    const closeButton = document.querySelector('.calculator-header span');
    
    // Check if elements exist before adding listeners to prevent errors on other pages
    if (calculator && toggleButton && closeButton && calcKeys) {
        let memory = 0;

        toggleButton.addEventListener('click', () => {
            calculator.style.display = calculator.style.display === 'none' ? 'block' : 'none';
        });
        closeButton.addEventListener('click', () => {
            calculator.style.display = 'none';
        });

        calcKeys.addEventListener('click', e => {
            if (!e.target.matches('button')) return;
            const key = e.target;
            const action = key.textContent;

            if (!isNaN(action) || action === '.') {
                calcDisplay.value = (calcDisplay.value === '0' || calcDisplay.value === 'Error') ? action : calcDisplay.value + action;
            } else if (['+', '-', '*', '/'].includes(action)) {
                calcDisplay.value += ` ${action} `;
            } else if (action === '=') {
                try {
                    // A safer way to evaluate expressions
                    calcDisplay.value = new Function('return ' + calcDisplay.value.replace(/--/g, '+'))();
                } catch {
                    calcDisplay.value = 'Error';
                }
            } else if (action === 'MC') {
                memory = 0;
            } else if (action === 'AC') {
                calcDisplay.value = memory;
            } else if (action === 'xʸ') { // For x to the power of y
        calcDisplay.value += '**';
    } else if (action === '√') { // For square root
        try {
            calcDisplay.value = Math.sqrt(eval(calcDisplay.value));
        } catch {
            calcDisplay.value = 'Error';
        }
}
        });

        // Make the calculator draggable
        const header = document.getElementById('calculator-header');
        let isDragging = false;
        let offset = { x: 0, y: 0 };

        header.addEventListener('mousedown', e => {
            isDragging = true;
            offset = {
                x: calculator.offsetLeft - e.clientX,
                y: calculator.offsetTop - e.clientY,
            };
        });
        document.addEventListener('mouseup', () => isDragging = false);
        document.addEventListener('mousemove', e => {
            if (!isDragging) return;
            e.preventDefault(); // Prevent text selection while dragging
            calculator.style.left = `${e.clientX + offset.x}px`;
            calculator.style.top = `${e.clientY + offset.y}px`;
        });
    }


    // --- THEME TOGGLE LOGIC ---
    const themeToggle = document.getElementById('theme-toggle-checkbox');
    
    if (themeToggle) {
        const currentTheme = localStorage.getItem('theme');
        if (currentTheme) {
            document.body.classList.add(currentTheme);
            if (currentTheme === 'light-mode') {
                themeToggle.checked = true;
            }
        }

        themeToggle.addEventListener('change', function() {
            document.body.classList.toggle('light-mode');
            let theme = document.body.classList.contains('light-mode') ? 'light-mode' : 'dark-mode';
            localStorage.setItem('theme', theme);
        });
    }
});