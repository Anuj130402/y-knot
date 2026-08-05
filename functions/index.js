const {onSchedule} = require("firebase-functions/v2/scheduler");
const admin = require("firebase-admin");
const logger = require("firebase-functions/logger");

admin.initializeApp();
const db = admin.firestore();

exports.dailyQuizGenerator = onSchedule({
  schedule: "every day 0:01",
  timeZone: "Asia/Kolkata",
}, async (event) => {
  logger.info("Running Daily Quiz Generator...");

  try {
    // --- Select VARC ---
    const passageSnapshot = await db.collection("passages")
        .where("has_appeared", "==", false)
        .limit(1)
        .get();
    if (passageSnapshot.empty) {
      logger.warn("No unused passages found.");
      return null;
    }
    const passageDoc = passageSnapshot.docs[0];
    const passageId = passageDoc.id;
    const questionsSnapshot = await db.collection("questions")
        .where("passage_id", "==", passageId)
        .get();
    const varcQuestionIds = questionsSnapshot.docs.map((doc) => doc.id);

    // --- Select QA ---
    const qaSnapshot = await db.collection("questions")
        .where("type", "==", "QA")
        .where("has_appeared", "==", false)
        .get();
    if (qaSnapshot.docs.length < 5) {
      logger.warn("Not enough unused QA questions.");
      return null;
    }
    const shuffledQa = qaSnapshot.docs.sort(() => 0.5 - Math.random());
    const selectedQaDocs = shuffledQa.slice(0, 5);
    const qaQuestionIds = selectedQaDocs.map((doc) => doc.id);

    // --- Select VA ---
    const vaSnapshot = await db.collection("questions")
        .where("type", "==", "VA")
        .where("has_appeared", "==", false)
        .get();
    if (vaSnapshot.docs.length < 5) {
      logger.warn("Not enough unused VA questions.");
      return null;
    }
    const shuffledVa = vaSnapshot.docs.sort(() => 0.5 - Math.random());
    const selectedVaDocs = shuffledVa.slice(0, 5);
    const vaQuestionIds = selectedVaDocs.map((doc) => doc.id);

    // --- Store the selected quiz for the day ---
    const today = new Date().toLocaleDateString("en-CA", {
      timeZone: "Asia/Kolkata",
    });
    await db.collection("dailyQuizzes").doc(today).set({
      passageId: passageId,
      varcQuestionIds: varcQuestionIds,
      qaQuestionIds: qaQuestionIds,
      vaQuestionIds: vaQuestionIds,
      createdAt: admin.firestore.FieldValue.serverTimestamp(),
    });
    logger.info(`Successfully created daily quiz for ${today}`);

    // --- Mark the used items as 'appeared' ---
    const batch = db.batch();
    batch.update(db.collection("passages").doc(passageId), {
      has_appeared: true,
    });

    const allQuestionIds = [
      ...varcQuestionIds,
      ...qaQuestionIds,
      ...vaQuestionIds,
    ];

    allQuestionIds.forEach((id) => {
      batch.update(db.collection("questions").doc(id), {
        has_appeared: true,
      });
    });
    await batch.commit();
    logger.info("Successfully marked all items as appeared.");
  } catch (error) {
    logger.error("Error generating daily quiz:", error);
  }
  return null;
});
