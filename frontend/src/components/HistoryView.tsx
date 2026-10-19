import React, { useState, useEffect, useMemo } from 'react';
import {
  History,
  Sparkles,
  BookOpen,
  GraduationCap,
  CheckCircle,
  Search,
  Trash2,
  Download,
  ExternalLink,
  Calendar,
  X,
  FileText,
  Copy,
  Check,
  RotateCcw,
} from 'lucide-react';
import { HistoryItem, HistoryType, Chapter } from '../types';
import {
  getHistory,
  deleteHistoryItem,
  clearAllHistory,
  exportHistoryAsMarkdown,
  exportHistoryAsJson,
} from '../utils/historyStorage';
import { MarkdownRenderer } from './MarkdownRenderer';
import { STRINGS } from '../constants/strings';

interface HistoryViewProps {
  chapters: Chapter[];
  onNavigateToTab: (tab: 'learn' | 'chat' | 'practice' | 'test' | 'teacher', grade?: string, chapter?: string) => void;
}

export const HistoryView: React.FC<HistoryViewProps> = ({
  onNavigateToTab,
}) => {
  const [items, setItems] = useState<HistoryItem[]>(() => getHistory());
  const [selectedFilter, setSelectedFilter] = useState<'all' | HistoryType>('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [activeItem, setActiveItem] = useState<HistoryItem | null>(null);
  const [isCopied, setIsCopied] = useState(false);

  useEffect(() => {
    const handleUpdate = () => {
      setItems(getHistory());
    };
    window.addEventListener('curiosity_history_updated', handleUpdate);
    return () => window.removeEventListener('curiosity_history_updated', handleUpdate);
  }, []);

  // Filter and search
  const filteredItems = useMemo(() => {
    return items.filter((item) => {
      const matchesFilter = selectedFilter === 'all' || item.type === selectedFilter;
      if (!matchesFilter) return false;

      if (!searchQuery.trim()) return true;
      const q = searchQuery.toLowerCase();
      return (
        item.title.toLowerCase().includes(q) ||
        (item.chapterName && item.chapterName.toLowerCase().includes(q)) ||
        (item.summary && item.summary.toLowerCase().includes(q)) ||
        item.content.toLowerCase().includes(q)
      );
    });
  }, [items, selectedFilter, searchQuery]);

  // Statistics calculation
  const stats = useMemo(() => {
    const total = items.length;
    const lessons = items.filter((i) => i.type === 'lesson').length;
    const chats = items.filter((i) => i.type === 'chat').length;
    const quizzes = items.filter((i) => i.type === 'quiz');
    const quizCount = quizzes.length;
    const avgScore =
      quizCount > 0
        ? Math.round(
            quizzes.reduce((acc, q) => acc + (q.details?.percentage || 0), 0) / quizCount
          )
        : null;

    return { total, lessons, chats, quizCount, avgScore };
  }, [items]);

  const handleDelete = (e: React.MouseEvent, id: string) => {
    e.stopPropagation();
    deleteHistoryItem(id);
    if (activeItem?.id === id) {
      setActiveItem(null);
    }
  };

  const handleClearAll = () => {
    if (window.confirm(STRINGS.history.actions.clearConfirm)) {
      clearAllHistory();
      setActiveItem(null);
    }
  };

  const handleCopyContent = () => {
    if (!activeItem) return;
    navigator.clipboard.writeText(activeItem.content);
    setIsCopied(true);
    setTimeout(() => setIsCopied(false), 2000);
  };

  const handleResumeActivity = (item: HistoryItem) => {
    if (item.type === 'lesson') {
      onNavigateToTab('learn', item.grade, item.chapter);
    } else if (item.type === 'chat') {
      onNavigateToTab('chat', item.grade, item.chapter);
    } else if (item.type === 'quiz') {
      onNavigateToTab('test', item.grade, item.chapter);
    } else if (item.type === 'practice') {
      onNavigateToTab('practice', item.grade, item.chapter);
    }
  };

  const getTypeBadge = (type: HistoryType) => {
    switch (type) {
      case 'lesson':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold bg-indigo-50 text-indigo-700 border border-indigo-200/80">
            <Sparkles className="w-3 h-3 text-indigo-600" />
            <span>{STRINGS.history.badges.lesson}</span>
          </span>
        );
      case 'chat':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold bg-sky-50 text-sky-700 border border-sky-200/80">
            <BookOpen className="w-3 h-3 text-sky-600" />
            <span>{STRINGS.history.badges.chat}</span>
          </span>
        );
      case 'quiz':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold bg-purple-50 text-purple-700 border border-purple-200/80">
            <GraduationCap className="w-3 h-3 text-purple-600" />
            <span>{STRINGS.history.badges.quiz}</span>
          </span>
        );
      case 'practice':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold bg-emerald-50 text-emerald-700 border border-emerald-200/80">
            <CheckCircle className="w-3 h-3 text-emerald-600" />
            <span>{STRINGS.history.badges.practice}</span>
          </span>
        );
    }
  };

  const formatTimestamp = (ts: number) => {
    const d = new Date(ts);
    return `${d.toLocaleDateString([], { month: 'short', day: 'numeric' })} · ${d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`;
  };

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 py-6 sm:py-8 space-y-6">
      {/* Top Banner & Stats */}
      <div className="bg-gradient-to-r from-brand-700 via-indigo-700 to-purple-800 rounded-3xl p-6 sm:p-8 text-white shadow-lg shadow-brand-500/10">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-6">
          <div className="space-y-2">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white/10 backdrop-blur-md border border-white/20 text-xs font-semibold text-amber-200">
              <History className="w-3.5 h-3.5" />
              <span>{STRINGS.history.title}</span>
            </div>
            <h2 className="text-2xl sm:text-3xl font-extrabold tracking-tight">
              {STRINGS.history.pageHeading}
            </h2>
            <p className="text-white/80 text-xs sm:text-sm max-w-xl">
              {STRINGS.history.subtitle}
            </p>
          </div>

          {/* Quick Action Buttons */}
          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={exportHistoryAsMarkdown}
              disabled={items.length === 0}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white/10 hover:bg-white/20 border border-white/20 text-xs font-semibold text-white transition-all disabled:opacity-40"
              title={STRINGS.history.actions.exportNotesTooltip}
            >
              <Download className="w-3.5 h-3.5" />
              <span>{STRINGS.history.actions.exportNotes}</span>
            </button>
            <button
              onClick={exportHistoryAsJson}
              disabled={items.length === 0}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white/10 hover:bg-white/20 border border-white/20 text-xs font-semibold text-white transition-all disabled:opacity-40"
              title={STRINGS.history.actions.exportJsonTooltip}
            >
              <FileText className="w-3.5 h-3.5" />
              <span>{STRINGS.history.actions.exportJson}</span>
            </button>
            {items.length > 0 && (
              <button
                onClick={handleClearAll}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-rose-500/20 hover:bg-rose-500/30 border border-rose-300/30 text-xs font-semibold text-rose-100 transition-all"
                title={STRINGS.history.actions.clearAllTooltip}
              >
                <Trash2 className="w-3.5 h-3.5 text-rose-200" />
                <span>{STRINGS.history.actions.clearAll}</span>
              </button>
            )}
          </div>
        </div>

        {/* Stats Row */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-6 pt-6 border-t border-white/15">
          <div className="bg-white/10 backdrop-blur-sm rounded-2xl p-3 sm:p-4 border border-white/10">
            <div className="text-xs text-white/70">{STRINGS.history.stats.total}</div>
            <div className="text-2xl font-black mt-1">{stats.total}</div>
          </div>
          <div className="bg-white/10 backdrop-blur-sm rounded-2xl p-3 sm:p-4 border border-white/10">
            <div className="text-xs text-white/70">{STRINGS.history.stats.lessons}</div>
            <div className="text-2xl font-black mt-1 text-amber-300">{stats.lessons}</div>
          </div>
          <div className="bg-white/10 backdrop-blur-sm rounded-2xl p-3 sm:p-4 border border-white/10">
            <div className="text-xs text-white/70">{STRINGS.history.stats.questions}</div>
            <div className="text-2xl font-black mt-1 text-sky-300">{stats.chats}</div>
          </div>
          <div className="bg-white/10 backdrop-blur-sm rounded-2xl p-3 sm:p-4 border border-white/10">
            <div className="text-xs text-white/70">{STRINGS.history.stats.avgScore}</div>
            <div className="text-2xl font-black mt-1 text-emerald-300">
              {stats.avgScore !== null ? `${stats.avgScore}%` : '—'}
            </div>
          </div>
        </div>
      </div>

      {/* Filter and Search Bar */}
      <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3 bg-white p-3 rounded-2xl border border-slate-200 shadow-xs">
        {/* Filter Pills */}
        <div className="flex items-center gap-1 overflow-x-auto pb-1 sm:pb-0 scrollbar-none text-xs font-semibold">
          <button
            onClick={() => setSelectedFilter('all')}
            className={`px-3 py-1.5 rounded-xl transition-all ${
              selectedFilter === 'all'
                ? 'bg-slate-900 text-white font-bold shadow-xs'
                : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
            }`}
          >
            {STRINGS.history.filters.all} ({items.length})
          </button>
          <button
            onClick={() => setSelectedFilter('lesson')}
            className={`px-3 py-1.5 rounded-xl transition-all ${
              selectedFilter === 'lesson'
                ? 'bg-indigo-600 text-white font-bold shadow-xs'
                : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
            }`}
          >
            {STRINGS.history.filters.lessons} ({stats.lessons})
          </button>
          <button
            onClick={() => setSelectedFilter('chat')}
            className={`px-3 py-1.5 rounded-xl transition-all ${
              selectedFilter === 'chat'
                ? 'bg-sky-600 text-white font-bold shadow-xs'
                : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
            }`}
          >
            {STRINGS.history.filters.chat} ({stats.chats})
          </button>
          <button
            onClick={() => setSelectedFilter('quiz')}
            className={`px-3 py-1.5 rounded-xl transition-all ${
              selectedFilter === 'quiz'
                ? 'bg-purple-600 text-white font-bold shadow-xs'
                : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
            }`}
          >
            {STRINGS.history.filters.quizzes} ({stats.quizCount})
          </button>
        </div>

        {/* Search input */}
        <div className="relative min-w-[220px]">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder={STRINGS.history.searchPlaceholder}
            className="w-full pl-9 pr-8 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-xl focus:outline-hidden focus:ring-2 focus:ring-brand-500 focus:bg-white transition-all text-slate-800"
          />
          {searchQuery && (
            <button
              onClick={() => setSearchQuery('')}
              className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>

      {/* History Items List / Empty State */}
      {filteredItems.length === 0 ? (
        <div className="bg-white rounded-3xl border border-slate-200/80 p-12 text-center shadow-xs space-y-4">
          <div className="w-14 h-14 mx-auto rounded-2xl bg-indigo-50 border border-indigo-100 flex items-center justify-center text-indigo-600 shadow-xs">
            <History className="w-7 h-7" />
          </div>
          <div className="space-y-1">
            <h3 className="text-base font-bold text-slate-800">
              {searchQuery ? STRINGS.history.search.noMatchTitle : STRINGS.history.empty.title}
            </h3>
            <p className="text-xs text-slate-500 max-w-md mx-auto">
              {searchQuery
                ? STRINGS.history.search.noMatchDesc.replace('{query}', searchQuery)
                : STRINGS.history.empty.description}
            </p>
          </div>
          {!searchQuery && (
            <div className="flex items-center justify-center gap-3 pt-2">
              <button
                onClick={() => onNavigateToTab('learn')}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-brand-600 hover:bg-brand-700 text-white text-xs font-bold shadow-xs transition-all"
              >
                <Sparkles className="w-3.5 h-3.5" />
                <span>{STRINGS.history.empty.startLearning}</span>
              </button>
              <button
                onClick={() => onNavigateToTab('chat')}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs font-bold transition-all"
              >
                <BookOpen className="w-3.5 h-3.5" />
                <span>{STRINGS.history.empty.askQuestion}</span>
              </button>
            </div>
          )}
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {filteredItems.map((item) => (
            <div
              key={item.id}
              onClick={() => setActiveItem(item)}
              className="bg-white border border-slate-200/80 hover:border-brand-300 rounded-3xl p-5 shadow-xs hover:shadow-md transition-all cursor-pointer flex flex-col justify-between group space-y-3"
            >
              {/* Header row: Badge, Date, Delete button */}
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2 flex-wrap">
                  {getTypeBadge(item.type)}
                  <span className="text-[11px] font-semibold text-slate-500 bg-slate-100 px-2 py-0.5 rounded-full">
                    {STRINGS.history.badges.classPrefix.replace('{grade}', item.grade)}
                  </span>
                  {item.chapterName && (
                    <span className="text-[11px] font-medium text-slate-600 truncate max-w-[160px]">
                      {item.chapterName}
                    </span>
                  )}
                </div>

                <div className="flex items-center gap-1 shrink-0">
                  <span className="text-[11px] text-slate-400 flex items-center gap-1">
                    <Calendar className="w-3 h-3" />
                    {formatTimestamp(item.timestamp)}
                  </span>
                  <button
                    onClick={(e) => handleDelete(e, item.id)}
                    className="p-1 text-slate-300 hover:text-rose-500 rounded-lg hover:bg-rose-50 transition-colors ml-1"
                    title={STRINGS.history.actions.delete}
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>

              {/* Title and summary */}
              <div>
                <h4 className="text-sm font-bold text-slate-900 group-hover:text-brand-700 transition-colors line-clamp-2">
                  {item.title}
                </h4>
                {item.summary && (
                  <p className="text-xs text-slate-600 line-clamp-2 mt-1 leading-relaxed">
                    {item.summary}
                  </p>
                )}
              </div>

              {/* Score pill or meta footer */}
              <div className="pt-2 border-t border-slate-100 flex items-center justify-between text-xs">
                {item.type === 'quiz' && item.details?.score !== undefined ? (
                  <div className="flex items-center gap-2">
                    <span
                      className={`font-black px-2 py-0.5 rounded-full text-[11px] ${
                        (item.details.percentage || 0) >= 80
                          ? 'bg-emerald-100 text-emerald-800'
                          : (item.details.percentage || 0) >= 50
                          ? 'bg-amber-100 text-amber-800'
                          : 'bg-rose-100 text-rose-800'
                      }`}
                    >
                      {item.details.score} / {item.details.total} ({item.details.percentage}%)
                    </span>
                  </div>
                ) : (
                  <div className="text-[11px] text-slate-400">
                    {item.details?.sourcesCount
                      ? STRINGS.history.meta.citationsCount.replace('{count}', String(item.details.sourcesCount))
                      : item.details?.language
                      ? STRINGS.history.meta.languagePrefix.replace('{lang}', item.details.language)
                      : STRINGS.history.meta.verifiedNCERT}
                  </div>
                )}

                <span className="text-brand-600 font-bold flex items-center gap-1 group-hover:translate-x-0.5 transition-transform text-[11px]">
                  <span>{STRINGS.history.actions.viewFull}</span>
                  <ExternalLink className="w-3 h-3" />
                </span>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Detail Modal */}
      {activeItem && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-3 sm:p-6 animate-in fade-in duration-150">
          <div className="bg-white rounded-3xl max-w-3xl w-full max-h-[90vh] flex flex-col shadow-2xl border border-slate-200 overflow-hidden">
            {/* Modal Header */}
            <div className="p-4 sm:p-6 border-b border-slate-100 flex items-start justify-between gap-4 bg-slate-50/60">
              <div className="space-y-1">
                <div className="flex items-center gap-2 flex-wrap">
                  {getTypeBadge(activeItem.type)}
                  <span className="text-xs font-semibold text-slate-600 bg-slate-200/70 px-2 py-0.5 rounded-full">
                    {STRINGS.history.badges.classPrefix.replace('{grade}', activeItem.grade)}
                  </span>
                  {activeItem.chapterName && (
                    <span className="text-xs font-semibold text-slate-700">
                      {activeItem.chapterName}
                    </span>
                  )}
                  <span className="text-xs text-slate-400">
                    • {formatTimestamp(activeItem.timestamp)}
                  </span>
                </div>
                <h3 className="text-lg font-bold text-slate-900 mt-1">
                  {activeItem.title}
                </h3>
              </div>

              <button
                onClick={() => setActiveItem(null)}
                className="p-1.5 text-slate-400 hover:text-slate-700 rounded-xl hover:bg-slate-200/60 transition-colors"
                title={STRINGS.history.actions.closeModal}
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {/* Modal Scrollable Content rendered with MarkdownRenderer */}
            <div className="p-6 overflow-y-auto flex-1 text-sm text-slate-800 leading-relaxed">
              <MarkdownRenderer content={activeItem.content} />
            </div>

            {/* Modal Footer */}
            <div className="p-4 sm:p-5 border-t border-slate-100 bg-slate-50 flex items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <button
                  onClick={handleCopyContent}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-100 text-xs font-semibold text-slate-700 transition-all"
                >
                  {isCopied ? (
                    <>
                      <Check className="w-3.5 h-3.5 text-emerald-600" />
                      <span className="text-emerald-700">{STRINGS.history.actions.copied}</span>
                    </>
                  ) : (
                    <>
                      <Copy className="w-3.5 h-3.5" />
                      <span>{STRINGS.history.actions.copyText}</span>
                    </>
                  )}
                </button>
                <button
                  onClick={(e) => handleDelete(e, activeItem.id)}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl text-xs font-medium text-rose-600 hover:bg-rose-50 transition-colors"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  <span>{STRINGS.history.actions.delete}</span>
                </button>
              </div>

              <div className="flex items-center gap-2">
                <button
                  onClick={() => handleResumeActivity(activeItem)}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-gradient-to-r from-brand-600 to-indigo-600 hover:from-brand-700 hover:to-indigo-700 text-white text-xs font-bold shadow-xs transition-all"
                >
                  <RotateCcw className="w-3.5 h-3.5" />
                  <span>{STRINGS.history.actions.reopen}</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
