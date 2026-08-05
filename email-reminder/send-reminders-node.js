// send-reminders-node.js (Debug Version with Full Content)

const admin = require('firebase-admin');
const nodemailer = require('nodemailer');
const { google } = require('googleapis');

// --- CONFIGURATION ---
const SERVICE_ACCOUNT_KEY_FILE = '/Users/anujkandwal/Desktop/web/email-reminder/serviceAccountKey.json';
const QUIZ_URL = 'https://yknot.app';

const GMAIL_ADDRESS = process.env.GMAIL_ADDRESS;
const OAUTH_CLIENT_ID = process.env.OAUTH_CLIENT_ID;
const OAUTH_CLIENT_SECRET = process.env.OAUTH_CLIENT_SECRET;
const OAUTH_REFRESH_TOKEN = process.env.OAUTH_REFRESH_TOKEN;

async function getAllUsers(users = [], nextPageToken) {
    const userRecords = await admin.auth().listUsers(1000, nextPageToken);
    const allUsers = users.concat(userRecords.users);
    if (userRecords.pageToken) {
        return getAllUsers(allUsers, userRecords.pageToken);
    }
    return allUsers;
}

async function sendReminderEmails() {
    if (!GMAIL_ADDRESS || !OAUTH_CLIENT_ID || !OAUTH_CLIENT_SECRET || !OAUTH_REFRESH_TOKEN) {
        console.error('ERROR: Missing required environment variables. Halting.');
        return;
    }

    console.log('Initializing Firebase Admin SDK...');
    if (!admin.apps.length) {
        admin.initializeApp({
            credential: admin.credential.cert(SERVICE_ACCOUNT_KEY_FILE),
        });
    }

    try {
        const oAuth2Client = new google.auth.OAuth2(OAUTH_CLIENT_ID, OAUTH_CLIENT_SECRET, 'https://developers.google.com/oauthplayground');
        oAuth2Client.setCredentials({ refresh_token: OAUTH_REFRESH_TOKEN });
        console.log('Getting access token...');
        const accessToken = await oAuth2Client.getAccessToken();
        console.log('Access token retrieved successfully.');

        const transporter = nodemailer.createTransport({
            service: 'gmail',
            auth: {
                type: 'OAuth2',
                user: GMAIL_ADDRESS,
                clientId: OAUTH_CLIENT_ID,
                clientSecret: OAUTH_CLIENT_SECRET,
                refreshToken: OAUTH_REFRESH_TOKEN,
                accessToken: accessToken.token,
            },
        });

        console.log('Fetching list of ALL users from Firebase Auth...');
        const allUsers = await getAllUsers();
        console.log(`Found ${allUsers.length} total users. Starting email loop...`);
        let successfullySent = 0;
        let userCounter = 0;

        for (const user of allUsers) {
            userCounter++;
            console.log(`\n--- Processing user ${userCounter} of ${allUsers.length} (UID: ${user.uid}) ---`);
            
            if (user.email) {
                const mailOptions = {
                    from: `"Y-Knot Quiz" <${GMAIL_ADDRESS}>`,
                    to: user.email,
                    subject: 'Your Daily CAT Quiz is Ready! 🧠',
                    html: `
                        <body style="font-family: sans-serif; text-align: center; color: #333;">
                            <h2>Hi ${user.displayName || 'there'},</h2>
                            <p>Just a friendly reminder that your quizzes are ready to be attempted.</p>
                            <p>Stay sharp and keep practicing!</p>
                            <a href="${QUIZ_URL}" style="background-color: #6366F1; color: white; padding: 15px 25px; text-decoration: none; border-radius: 8px; display: inline-block; margin-top: 20px;">
                                Take Today's Quiz
                            </a>
                        </body>`,
                };

                try {
                    console.log(` > Attempting to send to: ${user.email}`);
                    await transporter.sendMail(mailOptions);
                    successfullySent++;
                    console.log(` > SUCCESS.`);
                } catch (error) {
                    console.error(`  > FAILED to send to ${user.email}.`);
                    console.error("  > Nodemailer Error:", error);
                }
            } else {
                console.log(` > User has no email. Skipping.`);
            }
        }
        
        console.log("\n--- The user loop has completed ---");
        console.log(`Script finished. Successfully sent emails to ${successfullySent} of ${allUsers.length} users.`);

    } catch (error) {
        console.error('A FATAL error occurred in the main process:', error);
    }
}

sendReminderEmails();