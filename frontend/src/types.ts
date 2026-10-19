export interface Chapter {
  class: string;
  chapter: string;
  name: string;
  display: string;
}

export interface SourceItem {
  chapter: string;
  page: number;
  cls?: string;
  section?: string;
  snippet: string;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  sources?: SourceItem[];
  grounded?: boolean;
  limitation_message?: string | null;
  timestamp: number;
  isStreaming?: boolean;
}

export type StreamStatus = 'idle' | 'searching' | 'writing' | 'verifying';

export interface PracticeItem {
  id: number;
  question_type: string;
  question: string;
  options?: string[];
  answer: string;
  explanation: string;
}

export interface PracticeResponse {
  grade: string;
  chapter: string;
  question_type: string;
  count: number;
  questions: PracticeItem[];
}

export interface TestQuestion {
  id: number;
  question_type: string;
  question: string;
  options?: string[];
}

export interface TestStartResponse {
  test_id: string;
  grade: string;
  chapter: string;
  count: number;
  questions: TestQuestion[];
}

export interface TestQuestionResult {
  question_id: number;
  question: string;
  your_answer: string;
  correct_answer: string;
  is_correct: boolean;
  explanation: string;
}

export interface TestSubmitResponse {
  test_id: string;
  score: number;
  total: number;
  percentage: number;
  feedback: string;
  results: TestQuestionResult[];
}

export type GuidedLearnActivity =
  | 'teach_chapter'
  | 'explain_topic'
  | 'give_examples'
  | 'difficult_concept'
  | 'practice'
  | 'test';

export type GuidedLearnStyle = 'simple' | 'step_by_step' | 'detailed';

export type GuidedLearnLanguage = 'english' | 'hindi' | 'hinglish';

export interface GuidedLearnRequest {
  grade: string;
  chapter: string;
  activity: GuidedLearnActivity;
  topic?: string;
  style?: GuidedLearnStyle;
  language?: GuidedLearnLanguage;
  session_id?: string;
}

export interface GuidedLearnResponse {
  grade: string;
  chapter: string;
  chapter_name: string;
  activity: string;
  topic?: string | null;
  style: string;
  language: string;
  title: string;
  content: string;
  sources: SourceItem[];
  grounded: boolean;
  suggested_followups: string[];
  session_id: string;
}

export type HistoryType = 'lesson' | 'chat' | 'quiz' | 'practice';

export interface HistoryItem {
  id: string;
  type: HistoryType;
  timestamp: number;
  grade: string;
  chapter?: string;
  chapterName?: string;
  title: string;
  summary?: string;
  content: string;
  details?: {
    activityType?: string;
    style?: string;
    language?: string;
    score?: number;
    total?: number;
    percentage?: number;
    sourcesCount?: number;
    verified?: boolean;
  };
}


