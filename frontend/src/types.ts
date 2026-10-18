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
