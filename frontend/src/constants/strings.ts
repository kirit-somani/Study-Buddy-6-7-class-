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
      learn: "Help Me Learn",
      chat: "Tutor Chat",
      practice: "Practice",
      test: "Chapter Quiz",
      teacher: "Teacher Studio",
      history: "History",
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
    class6Btn: "Class 6",
    class7Btn: "Class 7",
  },

  test: {
    title: "Chapter Quiz",
    subtitle: "Take a customizable chapter assessment (1–20 questions) and receive a diagnostic score with teacher feedback.",
    gradeLabel: "Grade:",
    chapterLabel: "Chapter:",
    countLabel: "Questions (1–20):",
    class6Btn: "Class 6",
    class7Btn: "Class 7",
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
    scoreFormat: "Score: {score} out of {total}",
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
    class6Btn: "Class 6",
    class7Btn: "Class 7",
    createBtn: "Create Worksheet",
    draftingBtn: "Drafting...",
    copyBtn: "Copy Printable Text",
    copiedBtn: "Copied to Clipboard!",
    worksheetCount: "Generated Worksheet ({count} items)",
    emptyTitle: "Worksheet Generator Ready",
    emptySubtitle: "Choose a chapter, question format, and count (1 to 20) above to generate a printable worksheet with solutions.",
    answerLabel: "Answer:",
    types: {
      mcq: "Multiple Choice Questions (MCQ)",
      shortAnswer: "Short Answer Questions",
      caseBased: "Case-based Passage Questions",
    },
  },

  learn: {
    title: "Help Me Learn",
    tagline: "Prompt-Free AI Learning Assistant",
    subtitle: "No prompt writing needed! Just pick what you want to learn, and your AI Tutor will prepare a complete textbook lesson.",
    chatBanner: {
      text: "Not sure how to ask your question?",
      cta: "Try 'Help Me Learn' for one-click guided lessons!",
    },
    step1: {
      title: "1. Choose Your Class",
      class6Title: "Class 6",
      class6Sub: "Curiosity Science (12 Chapters)",
      class7Title: "Class 7",
      class7Sub: "Curiosity Science (12 Chapters)",
    },
    step2: {
      title: "2. Choose Your Chapter",
      selectPlaceholder: "Select textbook chapter...",
    },
    step3: {
      title: "3. What would you like to do?",
      activities: {
        teach_chapter: {
          title: "Teach Me This Chapter",
          desc: "Complete structured lesson covering all major concepts, definitions, and facts.",
          badge: "Full Lesson",
        },
        explain_topic: {
          title: "Explain a Topic",
          desc: "Focused breakdown of a specific concept with clear explanations.",
          badge: "Concept Focus",
        },
        give_examples: {
          title: "Give Me Examples",
          desc: "Relatable real-world illustrations, activities, and everyday observations.",
          badge: "Real Life",
        },
        difficult_concept: {
          title: "Understand a Difficult Concept",
          desc: "Tackle tricky ideas with simple analogies and easy step-by-step logic.",
          badge: "Deep Dive",
        },
        practice: {
          title: "Practice Questions",
          desc: "Test what you know with instant feedback and textbook explanations.",
          badge: "Interactive",
        },
        test: {
          title: "Test My Knowledge",
          desc: "Take a timed chapter quiz and get a diagnostic report with score.",
          badge: "Assessment",
        },
      },
    },
    step4: {
      title: "4. Optional Preferences",
      topicLabel: "Specific Topic or Question (Optional):",
      topicPlaceholder: "e.g., Types of magnets, Water cycle, Conduction...",
      styleLabel: "Explanation Style:",
      styles: {
        simple: "Simple & Friendly 🎈",
        step_by_step: "Step by Step 🪜",
        detailed: "Detailed & In-Depth 🔬",
      },
      languageLabel: "Language:",
      languages: {
        english: "English 🇬🇧",
        hindi: "Hindi 🇮🇳",
        hinglish: "Hinglish 🗣️",
      },
    },
    actions: {
      start: "Start Learning 🚀",
      loading: "Preparing Your Lesson...",
      changeSelection: "Choose Another Chapter / Topic",
      followupTitle: "What would you like to do next?",
    },
    status: {
      searching: "Searching NCERT textbook pages...",
      writing: "Writing your personalized lesson...",
      verifying: "Verifying facts against curriculum...",
    },
    verifiedBadge: "Verified from NCERT Textbook",
    classChapterBadge: "Class {grade} · {chapter}",
    scienceClassBadge: "Class {grade} Science",
  },

  history: {
    title: "Learning History & Study Notes",
    pageHeading: "Your Science Learning Log",
    subtitle: "Review your past lessons, tutor questions, and chapter quiz results anytime.",
    searchPlaceholder: "Search topics, questions, or chapter names...",
    filters: {
      all: "All Activity",
      lessons: "Lessons",
      chat: "Tutor Q&A",
      quizzes: "Quizzes",
      practice: "Practice",
    },
    badges: {
      lesson: "Lesson",
      chat: "Tutor Q&A",
      quiz: "Chapter Quiz",
      practice: "Practice",
      classPrefix: "Class {grade}",
    },
    stats: {
      total: "Total Activities",
      lessons: "Lessons Completed",
      questions: "Questions Asked",
      quizzes: "Quizzes Taken",
      avgScore: "Average Score",
    },
    empty: {
      title: "No History Yet",
      description: "Start exploring chapters in Help Me Learn, ask a science question in Tutor Chat, or take a chapter quiz!",
      startLearning: "Start Learning",
      askQuestion: "Ask a Question",
    },
    search: {
      noMatchTitle: "No matching history found",
      noMatchDesc: 'No history items matched "{query}". Try a different keyword.',
    },
    meta: {
      citationsCount: "{count} textbook citations",
      languagePrefix: "Language: {lang}",
      verifiedNCERT: "Verified against NCERT",
    },
    actions: {
      exportNotes: "Export Notes (MD)",
      exportNotesTooltip: "Download your notes as Markdown",
      exportJson: "JSON",
      exportJsonTooltip: "Download backup JSON",
      clearAll: "Clear History",
      clearAllTooltip: "Clear all saved history",
      clearConfirm: "Are you sure you want to delete all saved learning history? This cannot be undone.",
      viewFull: "View Full Content",
      reopen: "Resume in Tab",
      delete: "Delete",
      closeModal: "Close",
      copyText: "Copy Text",
      copied: "Copied!",
    },
  },
};

