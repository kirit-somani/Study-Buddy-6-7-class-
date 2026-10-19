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

const STORAGE_KEY = 'curiosity_tutor_history_v1';
const MAX_HISTORY_ITEMS = 100;

export const getHistory = (): HistoryItem[] => {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (Array.isArray(parsed)) {
      return parsed.sort((a, b) => (b.timestamp || 0) - (a.timestamp || 0));
    }
    return [];
  } catch (e) {
    console.warn('Failed to load history from localStorage', e);
    return [];
  }
};

export const saveHistoryItem = (
  item: Omit<HistoryItem, 'id' | 'timestamp'> & { id?: string; timestamp?: number }
): HistoryItem => {
  try {
    const current = getHistory();
    const newItem: HistoryItem = {
      ...item,
      id: item.id || `hist_${Date.now()}_${Math.random().toString(36).substring(2, 7)}`,
      timestamp: item.timestamp || Date.now(),
    };

    // Filter out duplicate if id exists
    const filtered = current.filter((h) => h.id !== newItem.id);
    const updated = [newItem, ...filtered].slice(0, MAX_HISTORY_ITEMS);
    localStorage.setItem(STORAGE_KEY, JSON.stringify(updated));
    
    // Dispatch custom event for real-time reactivity across components
    if (typeof window !== 'undefined') {
      window.dispatchEvent(new Event('curiosity_history_updated'));
    }
    return newItem;
  } catch (e) {
    console.warn('Failed to save history item', e);
    return {
      ...item,
      id: item.id || `hist_${Date.now()}`,
      timestamp: item.timestamp || Date.now(),
    };
  }
};

export const deleteHistoryItem = (id: string): void => {
  try {
    const current = getHistory();
    const updated = current.filter((h) => h.id !== id);
    localStorage.setItem(STORAGE_KEY, JSON.stringify(updated));
    if (typeof window !== 'undefined') {
      window.dispatchEvent(new Event('curiosity_history_updated'));
    }
  } catch (e) {
    console.warn('Failed to delete history item', e);
  }
};

export const clearAllHistory = (): void => {
  try {
    localStorage.removeItem(STORAGE_KEY);
    if (typeof window !== 'undefined') {
      window.dispatchEvent(new Event('curiosity_history_updated'));
    }
  } catch (e) {
    console.warn('Failed to clear history', e);
  }
};

export const exportHistoryAsJson = (): void => {
  const items = getHistory();
  const dataStr = 'data:text/json;charset=utf-8,' + encodeURIComponent(JSON.stringify(items, null, 2));
  const downloadAnchor = document.createElement('a');
  downloadAnchor.setAttribute('href', dataStr);
  downloadAnchor.setAttribute('download', `curiosity_tutor_history_${new Date().toISOString().split('T')[0]}.json`);
  document.body.appendChild(downloadAnchor);
  downloadAnchor.click();
  downloadAnchor.remove();
};

export const exportHistoryAsMarkdown = (): void => {
  const items = getHistory();
  let md = `# Curiosity Tutor - Student Study History & Notes\n`;
  md += `Exported on: ${new Date().toLocaleString()}\n\n---\n\n`;

  if (items.length === 0) {
    md += `No history entries saved yet.\n`;
  } else {
    items.forEach((item, idx) => {
      const date = new Date(item.timestamp).toLocaleString();
      md += `## ${idx + 1}. [${item.type.toUpperCase()}] ${item.title}\n`;
      md += `* **Date**: ${date}\n`;
      md += `* **Class**: Grade ${item.grade}${item.chapterName ? ` - ${item.chapterName}` : ''}\n`;
      if (item.details?.score !== undefined && item.details?.total !== undefined) {
        md += `* **Score**: ${item.details.score} / ${item.details.total} (${item.details.percentage}%)\n`;
      }
      md += `\n### Content\n\n${item.content}\n\n---\n\n`;
    });
  }

  const blob = new Blob([md], { type: 'text/markdown;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const downloadAnchor = document.createElement('a');
  downloadAnchor.setAttribute('href', url);
  downloadAnchor.setAttribute('download', `curiosity_tutor_notes_${new Date().toISOString().split('T')[0]}.md`);
  document.body.appendChild(downloadAnchor);
  downloadAnchor.click();
  downloadAnchor.remove();
  URL.revokeObjectURL(url);
};
