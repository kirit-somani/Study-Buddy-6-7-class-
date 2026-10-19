import { Chapter, GuidedLearnRequest, GuidedLearnResponse, PracticeResponse, StreamStatus, TestStartResponse, TestSubmitResponse } from './types';

export const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000';

// Anonymous session ID stored in sessionStorage only
export function getSessionId(): string {
  let sid = sessionStorage.getItem('ncert_tutor_session_id');
  if (!sid) {
    sid = typeof crypto !== 'undefined' && crypto.randomUUID ? crypto.randomUUID() : 'sess_' + Math.random().toString(36).substring(2, 12);
    sessionStorage.setItem('ncert_tutor_session_id', sid);
  }
  return sid;
}

export async function fetchHealth(): Promise<boolean> {
  try {
    const res = await fetch(`${API_BASE}/api/health`);
    return res.ok;
  } catch {
    return false;
  }
}

export async function fetchChapters(grade?: string): Promise<Chapter[]> {
  try {
    const url = grade ? `${API_BASE}/api/chapters?grade=${grade}` : `${API_BASE}/api/chapters`;
    const res = await fetch(url);
    if (!res.ok) throw new Error('Failed to fetch chapters');
    return await res.json();
  } catch (err) {
    console.error('Error fetching chapters:', err);
    return [];
  }
}

export function askQuestionStream({
  question,
  grade,
  chapter,
  onStatus,
  onToken,
  onDone,
  onError,
}: {
  question: string;
  grade?: string;
  chapter?: string;
  onStatus: (status: StreamStatus) => void;
  onToken: (token: string) => void;
  onDone: (data: any) => void;
  onError: (err: Error) => void;
}): () => void {
  const controller = new AbortController();
  const sessionId = getSessionId();

  (async () => {
    try {
      const response = await fetch(`${API_BASE}/api/ask/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          question,
          grade: grade || null,
          chapter: chapter || null,
          session_id: sessionId,
        }),
        signal: controller.signal,
      });

      if (!response.ok) {
        if (response.status === 429) {
          throw new Error('You are asking questions quite quickly! Please give me a few seconds to think.');
        }
        throw new Error(`Server returned status ${response.status}. Please check if the tutor service is running.`);
      }

      if (!response.body) {
        throw new Error('Streaming response body not supported by browser.');
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n\n');
        buffer = lines.pop() || '';

        for (const block of lines) {
          if (!block.trim()) continue;

          let eventType = '';
          let eventData = '';

          const blockLines = block.split('\n');
          for (const line of blockLines) {
            if (line.startsWith('event: ')) {
              eventType = line.slice(7).trim();
            } else if (line.startsWith('data: ')) {
              eventData = line.slice(6).trim();
            }
          }

          if (eventType === 'status') {
            try {
              const parsed = JSON.parse(eventData);
              onStatus(parsed.status as StreamStatus);
            } catch {
              // ignore json parse error on status
            }
          } else if (eventType === 'token') {
            try {
              const parsed = JSON.parse(eventData);
              onToken(parsed.token || '');
            } catch {
              onToken(eventData);
            }
          } else if (eventType === 'done') {
            try {
              const parsed = JSON.parse(eventData);
              onDone(parsed);
            } catch (e) {
              console.error('Failed to parse done event payload:', e);
            }
          }
        }
      }
    } catch (err: any) {
      if (err.name === 'AbortError') return;
      onError(err);
    }
  })();

  return () => controller.abort();
}

export async function explainSimpler(text?: string): Promise<{ answer: string; grounded: boolean }> {
  const sessionId = getSessionId();
  const res = await fetch(`${API_BASE}/api/explain-simpler`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      session_id: sessionId,
      text: text || null,
    }),
  });

  if (!res.ok) {
    throw new Error('Could not generate a simpler explanation.');
  }

  return await res.json();
}

export async function fetchPractice(params: {
  grade: string;
  chapter: string;
  question_type: string;
  n: number;
}): Promise<PracticeResponse> {
  const res = await fetch(`${API_BASE}/api/practice`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(params),
  });

  if (!res.ok) {
    throw new Error('Failed to generate practice questions for this chapter.');
  }

  return await res.json();
}

export async function startTest(params: {
  grade: string;
  chapter: string;
  n?: number;
}): Promise<TestStartResponse> {
  const res = await fetch(`${API_BASE}/api/test/start`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(params),
  });

  if (!res.ok) {
    throw new Error('Failed to generate chapter test quiz.');
  }

  return await res.json();
}

export async function submitTest(params: {
  test_id: string;
  answers: Record<string, string>;
}): Promise<TestSubmitResponse> {
  const res = await fetch(`${API_BASE}/api/test/submit`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(params),
  });

  if (!res.ok) {
    throw new Error('Failed to submit test.');
  }

  return await res.json();
}

export async function fetchGuidedLearn(params: GuidedLearnRequest): Promise<GuidedLearnResponse> {
  const sessionId = params.session_id || getSessionId();
  const res = await fetch(`${API_BASE}/api/guided-learn`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ...params, session_id: sessionId }),
  });

  if (!res.ok) {
    const errorBody = await res.json().catch(() => ({}));
    throw new Error(errorBody.detail || 'Failed to generate guided lesson.');
  }

  return await res.json();
}

export function guidedLearnStream({
  params,
  onStatus,
  onToken,
  onDone,
  onError,
}: {
  params: GuidedLearnRequest;
  onStatus: (status: StreamStatus) => void;
  onToken: (token: string) => void;
  onDone: (data: GuidedLearnResponse) => void;
  onError: (err: Error) => void;
}): () => void {
  const controller = new AbortController();
  const sessionId = params.session_id || getSessionId();

  (async () => {
    try {
      const response = await fetch(`${API_BASE}/api/guided-learn/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...params, session_id: sessionId }),
        signal: controller.signal,
      });

      if (!response.ok) {
        if (response.status === 429) {
          throw new Error('You are making requests quickly! Please give me a few seconds.');
        }
        throw new Error(`Server returned status ${response.status}. Please check if the backend is running.`);
      }

      if (!response.body) {
        throw new Error('Streaming response body not supported by browser.');
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n\n');
        buffer = lines.pop() || '';

        for (const block of lines) {
          if (!block.trim()) continue;

          let eventType = '';
          let eventData = '';

          const blockLines = block.split('\n');
          for (const line of blockLines) {
            if (line.startsWith('event: ')) {
              eventType = line.slice(7).trim();
            } else if (line.startsWith('data: ')) {
              eventData = line.slice(6).trim();
            }
          }

          if (eventType === 'status') {
            try {
              const parsed = JSON.parse(eventData);
              onStatus(parsed.status as StreamStatus);
            } catch {
              // ignore parse errors
            }
          } else if (eventType === 'token') {
            try {
              const parsed = JSON.parse(eventData);
              onToken(parsed.token || '');
            } catch {
              onToken(eventData);
            }
          } else if (eventType === 'done') {
            try {
              const parsed = JSON.parse(eventData);
              onDone(parsed as GuidedLearnResponse);
            } catch (e) {
              console.error('Failed to parse done event payload:', e);
            }
          }
        }
      }
    } catch (err: any) {
      if (err.name === 'AbortError') return;
      onError(err);
    }
  })();

  return () => controller.abort();
}

