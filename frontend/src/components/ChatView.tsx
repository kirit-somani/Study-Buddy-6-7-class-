import React, { useState, useEffect, useRef } from 'react';
import {
  Send,
  Sparkles,
  ShieldCheck,
  AlertCircle,
  HelpCircle,
  RotateCcw,
  Lightbulb,
  Compass,
} from 'lucide-react';
import { Chapter, ChatMessage, StreamStatus } from '../types';
import { askQuestionStream, explainSimpler } from '../api';
import { CitationsAccordion } from './CitationsAccordion';
import { MarkdownRenderer } from './MarkdownRenderer';
import { saveHistoryItem } from '../utils/historyStorage';
import { STRINGS } from '../constants/strings';

interface ChatViewProps {
  chapters: Chapter[];
  onNavigateToPractice: (grade: string, chapter: string) => void;
  onNavigateToLearn?: (grade?: string, chapter?: string) => void;
}

export const ChatView: React.FC<ChatViewProps> = ({
  chapters,
  onNavigateToPractice,
  onNavigateToLearn,
}) => {
  const [messages, setMessages] = useState<ChatMessage[]>(() => {
    return [
      {
        id: 'welcome',
        role: 'assistant',
        content: STRINGS.chat.welcomeMessage,
        timestamp: Date.now(),
        grounded: true,
      },
    ];
  });

  const [input, setInput] = useState('');
  const [selectedGrade, setSelectedGrade] = useState<string>('');
  const [selectedChapter, setSelectedChapter] = useState<string>('');
  const [streamStatus, setStreamStatus] = useState<StreamStatus>('idle');
  const [isSimplifying, setIsSimplifying] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const abortCurrentStream = useRef<(() => void) | null>(null);

  const filteredChapters = selectedGrade
    ? chapters.filter((c) => c.class === selectedGrade)
    : chapters;

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, streamStatus]);

  const handleSend = (textToSend?: string) => {
    const q = (textToSend || input).trim();
    if (!q || streamStatus !== 'idle') return;

    setErrorMessage(null);
    setInput('');

    // Add user message
    const userMsg: ChatMessage = {
      id: `u_${Date.now()}`,
      role: 'user',
      content: q,
      timestamp: Date.now(),
    };

    // Placeholder bot message
    const botMsgId = `a_${Date.now()}`;
    const botPlaceholder: ChatMessage = {
      id: botMsgId,
      role: 'assistant',
      content: '',
      timestamp: Date.now(),
      isStreaming: true,
    };

    setMessages((prev) => [...prev, userMsg, botPlaceholder]);
    setStreamStatus('searching');

    let accumulatedTokens = '';

    const abortFn = askQuestionStream({
      question: q,
      grade: selectedGrade || undefined,
      chapter: selectedChapter || undefined,
      onStatus: (status) => {
        setStreamStatus(status);
      },
      onToken: (token) => {
        accumulatedTokens += token;
        setMessages((prev) =>
          prev.map((m) =>
            m.id === botMsgId ? { ...m, content: accumulatedTokens } : m
          )
        );
      },
      onDone: (data) => {
        const finalAnswer = data.answer || accumulatedTokens;
        setMessages((prev) =>
          prev.map((m) =>
            m.id === botMsgId
              ? {
                  ...m,
                  content: finalAnswer,
                  sources: data.sources || [],
                  grounded: data.grounded,
                  limitation_message: data.limitation_message,
                  isStreaming: false,
                }
              : m
          )
        );
        setStreamStatus('idle');

        // Automatically save Q&A to history
        if (finalAnswer && !data.limitation_message) {
          const matchedCh = chapters.find(
            (c) => c.class === selectedGrade && c.chapter === selectedChapter
          );
          saveHistoryItem({
            type: 'chat',
            grade: selectedGrade || '6',
            chapter: selectedChapter || undefined,
            chapterName: matchedCh?.name,
            title: q,
            summary: finalAnswer.slice(0, 160).replace(/[#*`]/g, '') + '...',
            content: `### ❓ Question\n${q}\n\n---\n\n### 💡 Answer\n${finalAnswer}`,
            details: {
              sourcesCount: data.sources?.length || 0,
              verified: data.grounded,
            },
          });
        }
      },
      onError: (err) => {
        setErrorMessage(err.message || STRINGS.chat.errors.general);
        setMessages((prev) =>
          prev.map((m) =>
            m.id === botMsgId
              ? {
                  ...m,
                  content: accumulatedTokens || STRINGS.chat.errors.connection,
                  isStreaming: false,
                }
              : m
          )
        );
        setStreamStatus('idle');
      },
    });

    abortCurrentStream.current = abortFn;
  };

  const handleExplainSimpler = async (msg: ChatMessage) => {
    if (isSimplifying) return;
    setIsSimplifying(msg.id);

    try {
      const result = await explainSimpler(msg.content);
      const simplerMsg: ChatMessage = {
        id: `simple_${Date.now()}`,
        role: 'assistant',
        content: `**Simpler explanation:**\n\n${result.answer}`,
        timestamp: Date.now(),
        grounded: result.grounded,
      };
      setMessages((prev) => [...prev, simplerMsg]);
    } catch {
      setErrorMessage(STRINGS.chat.errors.simplifyFail);
    } finally {
      setIsSimplifying(null);
    }
  };

  const handleGiveExample = (conceptMsg: ChatMessage) => {
    const match = conceptMsg.content.match(/\*\*([^*]+)\*\*/);
    const concept = match ? match[1] : conceptMsg.content.slice(0, 50).replace(/[^\w\s]/g, '').trim();
    handleSend(`Can you give an everyday real-world example of ${concept || 'this'}?`);
  };

  const handlePracticeTopic = (msg: ChatMessage) => {
    const chapter = msg.sources && msg.sources.length > 0 ? msg.sources[0].chapter : selectedChapter || 'ch01';
    const grade = msg.sources && msg.sources.length > 0 && msg.sources[0].cls ? msg.sources[0].cls : selectedGrade || '6';
    onNavigateToPractice(grade, chapter);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const placeholderText = selectedChapter
    ? STRINGS.chat.inputPlaceholderWithChapter.replace('{chapter}', selectedChapter)
    : STRINGS.chat.inputPlaceholderDefault;

  return (
    <div className="flex flex-col h-[calc(100vh-4.5rem)] max-w-5xl mx-auto px-3 sm:px-6">
      {/* Scope Controls Bar */}
      <div className="py-2.5 mb-2 border-b border-slate-200/80 flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex items-center gap-2">
          <span className="font-bold text-slate-500 uppercase tracking-wide text-[10px]">
            Grade:
          </span>
          <div className="flex items-center gap-1 bg-slate-100 p-0.5 rounded-xl border border-slate-200">
            <button
              onClick={() => { setSelectedGrade(''); setSelectedChapter(''); }}
              className={`px-2.5 py-1 rounded-lg font-semibold transition-all ${
                selectedGrade === '' ? 'bg-white text-brand-700 shadow-xs' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              All Grades
            </button>
            <button
              onClick={() => { setSelectedGrade('6'); setSelectedChapter(''); }}
              className={`px-2.5 py-1 rounded-lg font-semibold transition-all ${
                selectedGrade === '6' ? 'bg-white text-brand-700 shadow-xs' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              Class 6
            </button>
            <button
              onClick={() => { setSelectedGrade('7'); setSelectedChapter(''); }}
              className={`px-2.5 py-1 rounded-lg font-semibold transition-all ${
                selectedGrade === '7' ? 'bg-white text-brand-700 shadow-xs' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              Class 7
            </button>
          </div>
        </div>

        {/* Chapter dropdown */}
        <div className="flex items-center gap-2">
          <span className="font-bold text-slate-500 uppercase tracking-wide text-[10px]">
            Chapter:
          </span>
          <select
            value={selectedChapter}
            onChange={(e) => setSelectedChapter(e.target.value)}
            className="bg-white border border-slate-200 rounded-xl px-2.5 py-1 text-xs text-slate-700 focus:outline-none focus:ring-2 focus:ring-brand-500/20 max-w-[240px] truncate"
          >
            <option value="">All Textbook Chapters</option>
            {filteredChapters.map((ch) => (
              <option key={`${ch.class}_${ch.chapter}`} value={ch.chapter}>
                Class {ch.class}: {ch.name} ({ch.chapter})
              </option>
            ))}
          </select>
        </div>

        {/* Clear chat */}
        <button
          onClick={() => {
            setMessages([
              {
                id: 'welcome_reset',
                role: 'assistant',
                content: STRINGS.chat.clearedMessage,
                timestamp: Date.now(),
                grounded: true,
              },
            ]);
          }}
          className="text-slate-400 hover:text-slate-600 p-1.5 rounded-lg hover:bg-slate-100 transition-colors ml-auto flex items-center gap-1 text-[11px]"
          title="Reset conversation"
        >
          <RotateCcw className="w-3.5 h-3.5" />
          <span className="hidden sm:inline">{STRINGS.chat.actions.resetChat}</span>
        </button>
      </div>

      {/* Guided Learning Banner */}
      {onNavigateToLearn && (
        <div className="mb-2 p-3 rounded-2xl bg-gradient-to-r from-brand-50 to-indigo-50 border border-brand-200/80 flex items-center justify-between gap-3 text-xs shadow-2xs">
          <div className="flex items-center gap-2 text-brand-900 font-medium">
            <Sparkles className="w-4 h-4 text-amber-500 shrink-0" />
            <span>{STRINGS.learn.chatBanner.text}</span>
          </div>
          <button
            type="button"
            onClick={() => onNavigateToLearn(selectedGrade, selectedChapter)}
            className="px-3 py-1 rounded-xl bg-brand-600 hover:bg-brand-700 text-white font-bold shrink-0 transition-all shadow-2xs active:scale-95"
          >
            {STRINGS.learn.chatBanner.cta}
          </button>
        </div>
      )}


      {/* Error Notice */}
      {errorMessage && (
        <div className="mb-2 p-2.5 bg-rose-50 border border-rose-200 rounded-2xl flex items-center justify-between text-xs text-rose-800">
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 text-rose-500 shrink-0" />
            <span>{errorMessage}</span>
          </div>
          <button
            onClick={() => setErrorMessage(null)}
            className="text-rose-500 hover:text-rose-700 text-xs font-bold"
          >
            {STRINGS.chat.actions.dismiss}
          </button>
        </div>
      )}

      {/* Messages Scroll Area */}
      <div className="flex-1 overflow-y-auto pr-1 space-y-4 py-2">
        {messages.map((msg) => (
          <div
            key={msg.id}
            className={`flex flex-col ${
              msg.role === 'user' ? 'items-end' : 'items-start'
            }`}
          >
            {/* Bubble */}
            <div
              className={`max-w-[88%] sm:max-w-[80%] rounded-3xl p-4 sm:p-5 shadow-xs leading-relaxed text-[13.5px] sm:text-[14px] ${
                msg.role === 'user'
                  ? 'bg-gradient-to-r from-brand-600 to-indigo-600 text-white rounded-tr-xs shadow-brand-500/15'
                  : 'bg-white border border-slate-200/80 text-slate-800 rounded-tl-xs shadow-slate-200/40'
              }`}
            >
              {/* Grounding Badge */}
              {msg.role === 'assistant' && msg.grounded && (
                <div className="flex items-center gap-1.5 mb-2 text-emerald-700 bg-emerald-50 border border-emerald-200/70 w-fit px-2.5 py-0.5 rounded-full text-[11px] font-bold">
                  <ShieldCheck className="w-3.5 h-3.5 text-emerald-600" />
                  <span>{STRINGS.chat.verifiedBadge}</span>
                </div>
              )}

              {/* Limitation Message Warning */}
              {msg.role === 'assistant' && msg.limitation_message && (
                <div className="mb-3 p-3 bg-amber-50 border border-amber-200/80 rounded-2xl text-amber-900 text-xs flex items-start gap-2.5">
                  <AlertCircle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                  <div>
                    <span className="font-bold block mb-0.5">{STRINGS.chat.limitationTitle}</span>
                    <span>{msg.limitation_message}</span>
                  </div>
                </div>
              )}

              {/* Message text formatted with markdown rendering */}
              {(!msg.limitation_message || msg.content !== msg.limitation_message) && (
                <div>
                  {msg.role === 'user' ? (
                    <div className="whitespace-pre-wrap">{msg.content}</div>
                  ) : (
                    <div>
                      <MarkdownRenderer content={msg.content} />
                      {msg.isStreaming && (
                        <span className="inline-block w-1.5 h-4 ml-1 bg-brand-500 animate-pulse align-middle" />
                      )}
                    </div>
                  )}
                </div>
              )}

              {/* Citations Accordion */}
              {msg.sources && msg.sources.length > 0 && (
                <CitationsAccordion sources={msg.sources} />
              )}

              {/* Per-Answer Action Buttons */}
              {msg.role === 'assistant' && !msg.isStreaming && msg.content && !msg.limitation_message && (
                <div className="mt-3 pt-2.5 border-t border-slate-100 flex flex-wrap items-center gap-1.5 text-xs">
                  <button
                    onClick={() => handleExplainSimpler(msg)}
                    disabled={isSimplifying === msg.id}
                    className="flex items-center gap-1 px-2.5 py-1 rounded-xl bg-slate-100 hover:bg-slate-200/80 text-slate-700 font-medium transition-colors disabled:opacity-50"
                  >
                    <Lightbulb className="w-3 h-3 text-amber-500" />
                    <span>
                      {isSimplifying === msg.id
                        ? STRINGS.chat.actions.simplifying
                        : STRINGS.chat.actions.explainSimpler}
                    </span>
                  </button>

                  <button
                    onClick={() => handleGiveExample(msg)}
                    className="flex items-center gap-1 px-2.5 py-1 rounded-xl bg-slate-100 hover:bg-slate-200/80 text-slate-700 font-medium transition-colors"
                  >
                    <HelpCircle className="w-3 h-3 text-brand-500" />
                    <span>{STRINGS.chat.actions.giveExample}</span>
                  </button>

                  <button
                    onClick={() => handlePracticeTopic(msg)}
                    className="flex items-center gap-1 px-2.5 py-1 rounded-xl bg-brand-50 hover:bg-brand-100 text-brand-700 font-medium transition-colors"
                  >
                    <Compass className="w-3 h-3 text-brand-600" />
                    <span>{STRINGS.chat.actions.practiceTopic}</span>
                  </button>
                </div>
              )}
            </div>
          </div>
        ))}

        {/* Live Status Indicator Bubble */}
        {streamStatus !== 'idle' && (
          <div className="flex items-center gap-2 text-xs font-semibold text-slate-500 bg-white border border-slate-200/80 px-3.5 py-2 rounded-2xl w-fit shadow-xs animate-pulse">
            <Sparkles className="w-3.5 h-3.5 text-brand-600 animate-spin" />
            <span>
              {streamStatus === 'searching' && STRINGS.chat.statusIndicators.searching}
              {streamStatus === 'writing' && STRINGS.chat.statusIndicators.writing}
              {streamStatus === 'verifying' && STRINGS.chat.statusIndicators.verifying}
            </span>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* Suggested Quick Prompt Chips */}
      <div className="py-1.5 overflow-x-auto flex items-center gap-1.5 no-scrollbar">
        <span className="text-[11px] font-bold text-slate-400 uppercase shrink-0">
          {STRINGS.chat.actions.tryAsking}
        </span>
        {STRINGS.chat.quickPrompts.map((p, idx) => (
          <button
            key={idx}
            onClick={() => handleSend(p.query)}
            disabled={streamStatus !== 'idle'}
            className="shrink-0 text-xs px-2.5 py-1 rounded-full bg-slate-100 hover:bg-brand-50 hover:text-brand-700 border border-slate-200/80 text-slate-600 transition-all font-medium disabled:opacity-50"
          >
            {p.label}
          </button>
        ))}
      </div>

      {/* Input Bar */}
      <div className="py-2.5 pb-4">
        <div className="relative flex items-end bg-white border border-slate-200 focus-within:border-brand-500 focus-within:ring-3 focus-within:ring-brand-500/15 rounded-3xl p-1.5 shadow-sm transition-all">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={placeholderText}
            rows={1}
            disabled={streamStatus !== 'idle'}
            className="w-full resize-none bg-transparent px-3.5 py-2 text-sm text-slate-800 placeholder-slate-400 focus:outline-none max-h-32"
          />
          <button
            onClick={() => handleSend()}
            disabled={!input.trim() || streamStatus !== 'idle'}
            className="p-2.5 rounded-2xl bg-gradient-to-r from-brand-600 to-indigo-600 text-white font-semibold shadow-md shadow-brand-500/20 hover:from-brand-700 hover:to-indigo-700 disabled:opacity-40 disabled:cursor-not-allowed transition-all shrink-0"
          >
            <Send className="w-4 h-4" />
          </button>
        </div>
        <p className="text-[11px] text-slate-400 text-center mt-1.5">
          {STRINGS.app.curriculumNotice}
        </p>
      </div>
    </div>
  );
};
