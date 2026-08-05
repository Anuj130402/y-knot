
const auth = firebase.auth();

// Get references to our form elements
const nameField = document.getElementById('name');
const emailField = document.getElementById('email');
const passwordField = document.getElementById('password');
const signupBtn = document.getElementById('signupBtn');
const loginBtn = document.getElementById('loginBtn');
const errorMessage = document.getElementById('error-message');

// --- Sign Up Functionality ---
signupBtn.addEventListener('click', () => {
    const name = nameField.value;
    const email = emailField.value;
    const password = passwordField.value;

    if (!name) {
        errorMessage.textContent = 'Please enter your name to sign up.';
        return;
    }

    auth.createUserWithEmailAndPassword(email, password)
        .then((userCredential) => {
            // Signed in 
            const user = userCredential.user;
            // Now, you can add the user's name to their profile
            return user.updateProfile({
                displayName: name
            }).then(() => {
                // For now, let's just log a success message
                // In the next step, we'll redirect them to the quiz page
                alert('Sign up successful! Welcome, ' + name);
                window.location.href = '/quiz-selection.html'; // Redirect on success
            });
        })
        .catch((error) => {
            errorMessage.textContent = error.message;
        });
});

// --- Log In Functionality ---
loginBtn.addEventListener('click', () => {
    const email = emailField.value;
    const password = passwordField.value;

    auth.signInWithEmailAndPassword(email, password)
        .then((userCredential) => {
            // Signed in
            const user = userCredential.user;
            alert('Welcome back, ' + user.displayName);
            window.location.href = '/quiz-selection.html'; // Redirect on success
        })
        .catch((error) => {
            errorMessage.textContent = error.message;
        });
});