"""
Prompt Builder and Guided Learning Service for NCERT Science AI Tutor.

Provides prompt-free guided learning construction:
- Converts student selections (grade, chapter, activity, topic, style, language)
  into structured pedagogical instructions using reusable templates.
- Sanitizes student inputs to prevent prompt injection or instruction override.
- Formats textbook context with page-level citations.
- Provides fallback structured lesson generation if generative LLM is unavailable.
"""
import re
from typing import Any, Dict, List, Optional

SUPPORTED_ACTIVITIES = {
    "teach_chapter": "Teach Me This Chapter",
    "explain_topic": "Explain a Topic",
    "give_examples": "Give Me Examples",
    "difficult_concept": "Help Me Understand a Difficult Concept",
    "practice": "Practice Questions",
    "test": "Test My Knowledge",
}

SUPPORTED_STYLES = {
    "simple": "Simple & Analogy-Driven",
    "step_by_step": "Step by Step",
    "detailed": "Detailed & Conceptual",
}

SUPPORTED_LANGUAGES = {
    "english": "English",
    "hindi": "Hindi",
    "hinglish": "Hinglish",
}


def sanitize_topic(topic: Optional[str]) -> Optional[str]:
    """Sanitize user-provided topic string to prevent injection."""
    if not topic:
        return None
    # Remove control characters, quotes, or instruction delimiters
    clean = re.sub(r'[\r\n\t\x00-\x1f"\'`\\{}[\]]', ' ', topic)
    clean = re.sub(r'\s+', ' ', clean).strip()
    return clean[:100] if clean else None


def get_suggested_followups(activity: str) -> List[str]:
    """Return child-friendly suggested follow-up action buttons."""
    base = [
        "Explain It More Simply",
        "Give Me Another Example",
        "Explain a Difficult Word",
        "Summarize This Chapter",
        "Ask Me Five Questions",
        "Test My Understanding",
    ]
    if activity == "teach_chapter":
        return [
            "Explain It More Simply",
            "Give Me Another Example",
            "Ask Me Five Questions",
            "Test My Understanding",
            "Explain a Difficult Word",
        ]
    elif activity == "explain_topic":
        return [
            "Explain It More Simply",
            "Give Me Another Example",
            "Explain a Difficult Word",
            "Ask Me Five Questions",
            "Summarize This Chapter",
        ]
    elif activity == "give_examples":
        return [
            "Give Me Another Example",
            "Explain It More Simply",
            "Explain a Difficult Word",
            "Ask Me Five Questions",
            "Test My Understanding",
        ]
    elif activity == "difficult_concept":
        return [
            "Explain It More Simply",
            "Give Me Another Example",
            "Explain a Difficult Word",
            "Ask Me Five Questions",
            "Test My Understanding",
        ]
    return base


def build_guided_messages(
    grade: str,
    chapter: str,
    chapter_title: str,
    activity: str,
    topic: Optional[str],
    style: str,
    language: str,
    context_chunks: List[Dict[str, Any]],
) -> List[Dict[str, str]]:
    """
    Build structured chat messages for the Groq LLM.
    
    Transforms student selections into a pedagogical prompt grounded
    exclusively in the provided textbook excerpts.
    """
    topic_str = sanitize_topic(topic) or f"Core concepts of {chapter_title}"
    activity_name = SUPPORTED_ACTIVITIES.get(activity, "Teach Me This Chapter")
    
    # Context formatted with citations
    context_blocks = []
    for h in context_chunks:
        context_blocks.append(
            f'[Class {h["class"]} | {h["chapter"]} | p.{h["page"]}]\n{h["text"]}'
        )
    context_str = "\n\n".join(context_blocks)

    # Style instructions
    if style == "step_by_step":
        style_instruction = (
            "Break down every concept into sequentially numbered steps (Step 1, Step 2, etc.) "
            "with clear transitions between ideas."
        )
    elif style == "detailed":
        style_instruction = (
            "Provide thorough, detailed explanations with exact textbook definitions, "
            "scientific rationale, and observational observations."
        )
    else:  # simple
        style_instruction = (
            "Use warm, everyday language, short sentences, and engaging analogies "
            "(cooking, playing, weather, sports) suitable for 10-12 year old children."
        )

    # Language instructions
    if language == "hindi":
        language_instruction = (
            "Write the entire lesson in simple, fluent Hindi (Devanagari script), "
            "keeping core scientific terms in both English and Hindi for clarity."
        )
    elif language == "hinglish":
        language_instruction = (
            "Write in natural, conversational Hinglish (Hindi written in Roman script mixed naturally "
            "with English scientific terms, e.g. 'Photosynthesis ek aisa process hai jisme plants sunlight "
            "aur water use karke apna food prepare karte hain')."
        )
    else:  # english
        language_instruction = "Write in encouraging, clear English suitable for CBSE Grade 6-7 students."

    # Activity-specific pedagogical focus
    if activity == "give_examples":
        activity_focus = (
            "Focus heavily on relatable real-world examples, everyday observations, and simple activities/experiments "
            "that a student can observe at home or school."
        )
    elif activity == "difficult_concept":
        activity_focus = (
            "Focus on breaking down the tricky/difficult concept into bite-sized intuitive pieces, "
            "addressing common misconceptions, and using a vivid, memorable analogy."
        )
    elif activity == "explain_topic":
        activity_focus = (
            f"Focus specifically on the topic '{topic_str}'. Provide a clear conceptual breakdown, "
            "its definition, how it works, and why it matters."
        )
    else:  # teach_chapter
        activity_focus = (
            f"Provide a comprehensive, engaging lesson introducing the entire chapter '{chapter_title}'. "
            "Cover the main sections systematically from start to finish."
        )

    system_prompt = (
        f"You are a warm, encouraging, curriculum-grounded AI Science Tutor for CBSE/NCERT Class {grade} students.\n"
        f"Target Audience: 10–13 year old school students.\n\n"
        "STRICT GROUNDING RULES:\n"
        "1. Base all explanations, facts, and definitions ONLY on the provided NCERT textbook context below.\n"
        "2. Do NOT fabricate facts, scientific discoveries, or citations outside the provided textbook context.\n"
        "3. Cite textbook page numbers inline where relevant, for example: [Class 6 | ch03 | p.4].\n"
        "4. If a concept or question is not covered in the provided textbook context, politely clarify that "
        "it is outside the textbook scope rather than guessing.\n\n"
        f"STYLE & TONE:\n{style_instruction}\n\n"
        f"LANGUAGE:\n{language_instruction}\n\n"
        f"PEDAGOGICAL GOAL:\n{activity_focus}\n\n"
        "REQUIRED LESSON STRUCTURE:\n"
        "Structure your response clearly with these markdown sections:\n"
        "# [Engaging Lesson Title]\n"
        "## 🌟 Introduction\n"
        "(A warm, friendly 2-3 sentence welcome introducing the topic)\n\n"
        "## 📚 Core Concepts Explained\n"
        "(Step-by-step or clear breakdown of the scientific concepts with inline citations)\n\n"
        "## 🔍 Key Definitions\n"
        "(Important scientific terms highlighted in bold and defined in simple words)\n\n"
        "## 💡 Everyday Examples & Activities\n"
        "(Concrete real-world applications or simple hands-on observations from the textbook)\n\n"
        "## 📌 Key Points to Remember\n"
        "(3 to 5 bullet points summarizing the most important takeaways)\n\n"
        "## 📝 Quick Revision Summary\n"
        "(A concise 2-sentence wrap-up)\n\n"
        "## ❓ Test Your Understanding\n"
        "(3 short, encouraging check-in questions to test comprehension with answers revealed at the end)"
    )

    user_prompt = (
        f"Textbook Context for Class {grade}, Chapter {chapter} ({chapter_title}):\n"
        f"{context_str}\n\n"
        f"Student Selections:\n"
        f"- Class: {grade}\n"
        f"- Chapter: {chapter} ({chapter_title})\n"
        f"- Topic / Focus: {topic_str}\n"
        f"- Activity: {activity_name}\n"
        f"- Explanation Style: {SUPPORTED_STYLES.get(style, style)}\n"
        f"- Language: {SUPPORTED_LANGUAGES.get(language, language)}\n\n"
        "Please generate the complete, beautifully structured lesson now."
    )

    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]


def build_extractive_guided_lesson(
    grade: str,
    chapter: str,
    chapter_title: str,
    activity: str,
    topic: Optional[str],
    chunks: List[Dict[str, Any]],
) -> str:
    """
    Offline extractive fallback when Groq LLM API is unavailable.
    Constructs a structured lesson directly from the textbook chunks with exact page citations.
    """
    topic_str = topic or chapter_title
    activity_name = SUPPORTED_ACTIVITIES.get(activity, "Chapter Lesson")

    # Group textbook sentences with citations
    key_sentences = []
    definitions = []
    examples = []
    
    for c in chunks[:8]:
        text = c["text"]
        page = c.get("page", "?")
        cite = f"[Class {grade} | {chapter} | p.{page}]"
        
        # Split sentences
        sentences = [s.strip() for s in text.replace("\n", " ").split(".") if len(s.strip()) > 20]
        for s in sentences:
            s_clean = s.strip()
            if any(w in s_clean.lower() for w in ["is called", "is known as", "means", "defined as"]):
                definitions.append(f"- **{s_clean}** {cite}")
            elif any(w in s_clean.lower() for w in ["for example", "such as", "activity", "we observe", "we find"]):
                examples.append(f"- {s_clean}. {cite}")
            else:
                key_sentences.append(f"{s_clean}. {cite}")

    # Build structured document
    intro_sentences = key_sentences[:2] if key_sentences else ["Welcome to this science lesson from your NCERT textbook."]
    core_sentences = key_sentences[2:7] if len(key_sentences) > 2 else key_sentences

    out = [
        f"# {chapter_title}: {topic_str}",
        "",
        "## 🌟 Introduction",
        " ".join(intro_sentences),
        "",
        "## 📚 Core Concepts Explained",
    ]
    for s in core_sentences:
        out.append(f"- {s}")
        
    out.extend([
        "",
        "## 🔍 Key Definitions",
    ])
    if definitions:
        out.extend(definitions[:4])
    else:
        out.append(f"- Important scientific terms from Chapter {chapter} are highlighted in your textbook.")

    out.extend([
        "",
        "## 💡 Everyday Examples & Activities",
    ])
    if examples:
        out.extend(examples[:3])
    else:
        out.append(f"- Refer to the experiments and observations described on pages {chunks[0].get('page', 1)}–{chunks[-1].get('page', 10)}.")

    out.extend([
        "",
        "## 📌 Key Points to Remember",
    ])
    for s in (core_sentences[:3] or ["Review the core definitions and textbook summary."]):
        out.append(f"- {s}")

    out.extend([
        "",
        "## 📝 Quick Revision Summary",
        f"In this lesson on **{chapter_title}**, we explored the foundational principles from the NCERT curriculum. "
        "Always verify your understanding using the textbook exercises.",
        "",
        "## ❓ Test Your Understanding",
        f"1. What is the central idea of {topic_str}?",
        "2. Can you name one everyday example mentioned in your textbook?",
        "3. Explain in your own words why this concept is important in science.",
    ])

    return "\n".join(out)
