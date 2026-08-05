// add-lrdi-score-field.js
const admin = require('firebase-admin');
const serviceAccount = require('./serviceAccountKey.json');

admin.initializeApp({
  credential: admin.credential.cert(serviceAccount)
});

const db = admin.firestore();

async function getAllAuthUsers(users = [], nextPageToken) {
    const userRecords = await admin.auth().listUsers(1000, nextPageToken);
    const allUsers = users.concat(userRecords.users);
    if (userRecords.pageToken) {
        return getAllAuthUsers(allUsers, userRecords.pageToken);
    }
    return allUsers;
}

async function addLrdiScoreField() {
    console.log("Fetching all users from Firebase Authentication...");
    const allUsers = await getAllAuthUsers();
    console.log(`Found ${allUsers.length} total users to update.`);

    const batch = db.batch();
    let updatedCount = 0;

    allUsers.forEach(user => {
        const userRef = db.collection('users').doc(user.uid);
        batch.set(userRef, { lrdi_score: 0 }, { merge: true });
        updatedCount++;
    });

    await batch.commit();
    console.log(`Finished. Updated ${updatedCount} user documents with 'lrdi_score: 0'.`);
}

addLrdiScoreField().catch(console.error);