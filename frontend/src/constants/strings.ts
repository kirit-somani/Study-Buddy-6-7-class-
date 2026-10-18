/**
 * Centralized User-Facing Text and Copy for the Curiosity Tutor Application.
 * No hardcoded UI strings in component templates.
 */

export const STRINGS = {
  app: {
    title: "Curiosity Tutor",
    gradeBadge: "CBSE Grade 6–7",
    subtitle: "NCERT Science · Verified from Textbooks · Powered by Groq",
    curriculumNotice: "Grounded exclusively on CBSE NCERT Grade 6–7 Science textbooks.",
  },

  header: {
    status: {
      checking: "Checking...",
      ready: "Textbook Index Ready",
      offline: "Backend Offline",
    },
    tabs: {
      chat: "Tutor Chat",
      practice: "Practice",
      test: "Chapter Quiz",
      teacher: "Teacher Studio",
    },
  },

  chat: {
    welcomeMessage:
      "Hello, young scientist! 🔬 I'm your NCERT Science Tutor for CBSE Grade 6 and 7. " +
      "Ask me any question from your science textbook (like heat, magnets, plants, or electricity), " +
      "and I'll explain it clearly with exact page citations!",
    clearedMessage: "Chat cleared! What science topic shall we explore next?",
    inputPlaceholderWithChapter: "Ask anything from chapter {chapter}...",
    inputPlaceholderDefault: "Ask any science question (e.g., Why does a metal spoon become hot in hot tea?)...",
    verifiedBadge: "Verified from NCERT Textbook",
    limitationTitle: "Curriculum Scope Notice",
    statusIndicators: {
      searching: "Searching NCERT textbook pages...",
      writing: "Writing tutor answer...",
      verifying: "Verifying facts against curriculum...",
    },
    actions: {
      explainSimpler: "Explain simpler",
      simplifying: "Simplifying...",
      giveExample: "Give an example",
      practiceTopic: "Practice this topic",
      resetChat: "Reset",
      dismiss: "Dismiss",
      tryAsking: "Try asking:",
    },
    quickPrompts: [
      { label: "Spoon in hot tea", query: "Why does a metal spoon become hot in hot tea?" },
      { label: "Photosynthesis", query: "What is photosynthesis and where does it take place?" },
      { label: "Magnets", query: "How does a compass use magnetism to show directions?" },
      { label: "States of water", query: "Why do water droplets form on the outside of a cold glass?" },
    ],
    citations: {
      singleSource: "Textbook Source Cited",
      multipleSources: "Textbook Sources Cited",
      view: "View",
      hide: "Hide",
    },
    errors: {
      general: "Something went wrong while connecting to the tutor.",
      connection: "I had trouble connecting to the textbook index. Please check your internet or retry.",
      simplifyFail: "Could not generate simpler explanation right now.",
    },
  },

  practice: {
    title: "Practice Mode",
    subtitle: "Solve textbook-aligned questions with instant feedback and step-by-step explanations.",
    gradeLabel: "Grade:",
    chapterLabel: "Chapter:",
    typeLabel: "Question Type:",
    countLabel: "Questions (1–20):",
    startBtn: "Start Practice",
    generatingBtn: "Generating...",
    emptyTitle: "Ready to test your knowledge?",
    emptySubtitle: "Select a textbook chapter, choose question count (1 to 20), and click 'Start Practice' above.",
    answeredProgress: "Answered: {answered} / {total}",
    scoreProgress: "Score: {score} / {answered}",
    questionTypes: {
      mcq: "Multiple Choice (MCQ)",
      shortAnswer: "Short Conceptual",
      caseBased: "Case-based Question",
    },
    answerHeader: "Answer & Explanation:",
    showAnswer: "Show Model Answer",
    hideAnswer: "Hide Answer",
  },

  test: {
    title: "Chapter Quiz",
    subtitle: "Take a customizable chapter assessment (1–20 questions) and receive a diagnostic score with teacher feedback.",
    gradeLabel: "Grade:",
    chapterLabel: "Chapter:",
    countLabel: "Questions (1–20):",
    startBtn: "Start Quiz",
    preparingBtn: "Preparing Quiz...",
    cancelBtn: "Cancel Quiz",
    submitBtn: "Submit Quiz",
    evaluatingBtn: "Evaluating...",
    retakeBtn: "Take Another Quiz",
    reviewTitle: "Detailed Review & Explanations:",
    yourAnswer: "Your Answer:",
    correctAnswer: "Correct Answer:",
    noAnswer: "(No answer)",
    explanationLabel: "Explanation:",
    quizProgress: "Class {grade} · Chapter {chapter} Quiz ({count} questions)",
    feedback: {
      high: "🌟 Fantastic job! You scored {score}/{total} ({percentage}%). You have mastered the core concepts of this chapter!",
      medium: "👍 Good effort! You scored {score}/{total} ({percentage}%). Review the questions you missed below to solidify your understanding.",
      low: "🌱 Keep going! You scored {score}/{total} ({percentage}%). Take a look at the explanations and feel free to ask me to explain any difficult topic!",
    },
  },

  teacher: {
    title: "Teacher Studio",
    subtitle: "Generate classroom worksheets, homework assignments, and question banks grounded in NCERT textbooks.",
    gradeLabel: "Grade:",
    chapterLabel: "Chapter:",
    formatLabel: "Format:",
    countLabel: "Questions (1–20):",
    createBtn: "Create Worksheet",
    draftingBtn: "Drafting...",
    copyBtn: "Copy Printable Text",
    copiedBtn: "Copied to Clipboard!",
    worksheetCount: "Generated Worksheet ({count} items)",
    emptyTitle: "Worksheet Generator Ready",
    emptySubtitle: "Choose a chapter, question format, and count (1 to 20) above to generate a printable worksheet with solutions.",
    types: {
      mcq: "Multiple Choice Questions (MCQ)",
      shortAnswer: "Short Answer Questions",
      caseBased: "Case-based Passage Questions",
    },
  },
};
