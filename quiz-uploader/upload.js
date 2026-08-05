// This script reads from questions.json and uploads to your Firestore database.

const admin = require('firebase-admin');

// IMPORTANT: Path to your service account key file
const serviceAccount = require('/Users/anujkandwal/Desktop/web/quiz-uploader/my-cat-quiz-app-6c2f7-firebase-adminsdk-fbsvc-dbc5f4ae20.json');

admin.initializeApp({
  credential: admin.credential.cert(serviceAccount)
});

const db = admin.firestore();
const questionsData = require('./questions.json');

const uploadVarc = async () => {
  if (!questionsData.varc || questionsData.varc.length === 0) return;
  console.log('Starting VARC upload...');
  for (const set of questionsData.varc) {
    const passageRef = await db.collection('passages').add(set.passage);
    console.log(`  > Created passage with ID: ${passageRef.id}`);
    for (const question of set.questions) {
      await db.collection('questions').add({
        ...question,
        passage_id: passageRef.id,
        type: 'VARC',
        has_appeared: false
      });
    }
    console.log(`  > Uploaded ${set.questions.length} questions for passage ${passageRef.id}`);
  }
  console.log('VARC upload complete!');
};

// --- UPLOAD QA ---
const uploadQa = async () => {
  if (!questionsData.qa || questionsData.qa.length === 0) return;
  console.log('Starting QA upload...');
  for (const question of questionsData.qa) {
    await db.collection('questions').add({
      ...question,
      type: 'QA',
      has_appeared: false,
      random: Math.random().toString()
    });
  }
  console.log(`QA upload complete! Uploaded ${questionsData.qa.length} questions.`);
};

// --- UPLOAD VA ---
const uploadVa = async () => {
  if (!questionsData.va || questionsData.va.length === 0) return;
  console.log('Starting VA upload...');
  for (const question of questionsData.va) {
    await db.collection('questions').add({
      ...question,
      type: 'VA',
      has_appeared: false,
      random: Math.random().toString()
    });
  }
  console.log(`VA upload complete! Uploaded ${questionsData.va.length} questions.`);
};




// --- MAIN FUNCTION ---
const runUploads = async () => {
  await uploadVarc();
  await uploadQa();
  await uploadVa();
};

runUploads().then(() => console.log('All uploads finished.'));