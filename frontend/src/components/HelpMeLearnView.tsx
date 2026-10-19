import React, { useState } from 'react';
import {
  Sparkles,
  BookOpen,
  Lightbulb,
  CheckCircle2,
  GraduationCap,
  ArrowRight,
  RotateCcw,
  ShieldCheck,
  Layers,
  Globe,
  Sliders,
  Loader2,
  Puzzle,
} from 'lucide-react';
import {
  Chapter,
  GuidedLearnActivity,
  GuidedLearnLanguage,
  GuidedLearnResponse,
  GuidedLearnStyle,
  StreamStatus,
} from '../types';
import { guidedLearnStream, explainSimpler } from '../api';
import { CitationsAccordion } from './CitationsAccordion';
import { MarkdownRenderer } from './MarkdownRenderer';
import { saveHistoryItem } from '../utils/historyStorage';
import { STRINGS } from '../constants/strings';

interface HelpMeLearnViewProps {
  chapters: Chapter[];
  onNavigateToPractice: (grade: string, chapter: string) => void;
  onNavigateToTest: (grade: string, chapter: string) => void;
  initialGrade?: string;
  initialChapter?: string;
}

export const HelpMeLearnView: React.FC<HelpMeLearnViewProps> = ({
  chapters,
  onNavigateToPractice,
  onNavigateToTest,
  initialGrade = '6',
  initialChapter,
}) => {
  // Wizard state
  const [grade, setGrade] = useState<string>(initialGrade);
  const [chapter, setChapter] = useState<string>(
    initialChapter || chapters.find((c) => c.class === initialGrade)?.chapter || 'ch01'
  );
  const [activity, setActivity] = useState<GuidedLearnActivity>('teach_chapter');
  const [style, setStyle] = useState<GuidedLearnStyle>('simple');
  const [language, setLanguage] = useState<GuidedLearnLanguage>('english');
  const [topic, setTopic] = useState<string>('');

  // Generation state
  const [streamStatus, setStreamStatus] = useState<StreamStatus>('idle');
  const [streamedContent, setStreamedContent] = useState<string>('');
  const [lessonResult, setLessonResult] = useState<GuidedLearnResponse | null>(null);
  const [isSimplifying, setIsSimplifying] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  // Sync chapter when grade changes
  const filteredChapters = chapters.filter((c) => c.class === grade);

  const handleSelectGrade = (newGrade: string) => {
    setGrade(newGrade);
    const validChs = chapters.filter((c) => c.class === newGrade);
    if (validChs.length > 0 && !validChs.some((c) => c.chapter === chapter)) {
      setChapter(validChs[0].chapter);
    }
  };

  const selectedChapterObj = chapters.find(
    (c) => c.class === grade && c.chapter === chapter
  );

  const handleStartLearning = () => {
    // If student selected Practice or Test activity directly:
    if (activity === 'practice') {
      onNavigateToPractice(grade, chapter);
      return;
    }
    if (activity === 'test') {
      onNavigateToTest(grade, chapter);
      return;
    }

    setError(null);
    setStreamedContent('');
    setLessonResult(null);
    setStreamStatus('searching');

    const handleLessonComplete = (data: GuidedLearnResponse) => {
      setLessonResult(data);
      setStreamedContent(data.content);
      setStreamStatus('idle');
      saveHistoryItem({
        type: 'lesson',
        grade: data.grade,
        chapter: data.chapter,
        chapterName: data.chapter_name,
        title: data.title || `${data.chapter_name} (${data.activity})`,
        summary: data.topic ? `Topic: ${data.topic}` : `Activity: ${data.activity}`,
        content: data.content,
        details: {
          activityType: data.activity,
          style: data.style,
          language: data.language,
          sourcesCount: data.sources?.length || 0,
          verified: data.grounded,
        },
      });
    };

    guidedLearnStream({
      params: {
        grade,
        chapter,
        activity,
        topic: topic.trim() || undefined,
        style,
        language,
        session_id: lessonResult?.session_id,
      },
      onStatus: (status) => setStreamStatus(status),
      onToken: (tok) => setStreamedContent((prev) => prev + tok),
      onDone: (data) => {
        handleLessonComplete(data);
      },
      onError: (err) => {
        setError(err.message || 'Failed to generate lesson.');
        setStreamStatus('idle');
      },
    });
  };

  const handleFollowup = async (actionText: string) => {
    if (actionText === 'Ask Me Five Questions') {
      onNavigateToPractice(grade, chapter);
      return;
    }
    if (actionText === 'Test My Understanding') {
      onNavigateToTest(grade, chapter);
      return;
    }
    if (actionText === 'Explain It More Simply') {
      setIsSimplifying(true);
      try {
        const res = await explainSimpler(lessonResult?.content);
        if (lessonResult) {
          setLessonResult({
            ...lessonResult,
            content: `${lessonResult.content}\n\n---\n\n### 🎈 Simpler Explanation\n${res.answer}`,
          });
        }
      } catch (err: any) {
        setError(err.message || 'Could not simplify.');
      } finally {
        setIsSimplifying(false);
      }
      return;
    }
    if (actionText === 'Give Me Another Example') {
      setActivity('give_examples');
      setStreamedContent('');
      setLessonResult(null);
      setStreamStatus('searching');
      guidedLearnStream({
        params: {
          grade,
          chapter,
          activity: 'give_examples',
          topic: topic.trim() || undefined,
          style,
          language,
          session_id: lessonResult?.session_id,
        },
        onStatus: (status) => setStreamStatus(status),
        onToken: (tok) => setStreamedContent((prev) => prev + tok),
        onDone: (data) => {
          setLessonResult(data);
          setStreamedContent(data.content);
          setStreamStatus('idle');
        },
        onError: (err) => {
          setError(err.message || 'Failed to generate examples.');
          setStreamStatus('idle');
        },
      });
      return;
    }
    if (actionText === 'Explain a Difficult Word') {
      setActivity('difficult_concept');
      setStreamedContent('');
      setLessonResult(null);
      setStreamStatus('searching');
      guidedLearnStream({
        params: {
          grade,
          chapter,
          activity: 'difficult_concept',
          topic: topic.trim() || undefined,
          style,
          language,
          session_id: lessonResult?.session_id,
        },
        onStatus: (status) => setStreamStatus(status),
        onToken: (tok) => setStreamedContent((prev) => prev + tok),
        onDone: (data) => {
          setLessonResult(data);
          setStreamedContent(data.content);
          setStreamStatus('idle');
        },
        onError: (err) => {
          setError(err.message || 'Failed to explain concept.');
          setStreamStatus('idle');
        },
      });
      return;
    }
    if (actionText === 'Summarize This Chapter') {
      setActivity('teach_chapter');
      setStyle('simple');
      setStreamedContent('');
      setLessonResult(null);
      setStreamStatus('searching');
      guidedLearnStream({
        params: {
          grade,
          chapter,
          activity: 'teach_chapter',
          topic: undefined,
          style: 'simple',
          language,
          session_id: lessonResult?.session_id,
        },
        onStatus: (status) => setStreamStatus(status),
        onToken: (tok) => setStreamedContent((prev) => prev + tok),
        onDone: (data) => {
          setLessonResult(data);
          setStreamedContent(data.content);
          setStreamStatus('idle');
        },
        onError: (err) => {
          setError(err.message || 'Failed to summarize chapter.');
          setStreamStatus('idle');
        },
      });
    }
  };

  const handleResetSelections = () => {
    setLessonResult(null);
    setStreamedContent('');
    setError(null);
  };

  const activitiesList: {
    key: GuidedLearnActivity;
    title: string;
    desc: string;
    badge: string;
    icon: React.ReactNode;
  }[] = [
    {
      key: 'teach_chapter',
      title: STRINGS.learn.step3.activities.teach_chapter.title,
      desc: STRINGS.learn.step3.activities.teach_chapter.desc,
      badge: STRINGS.learn.step3.activities.teach_chapter.badge,
      icon: <BookOpen className="w-5 h-5 text-brand-600" />,
    },
    {
      key: 'explain_topic',
      title: STRINGS.learn.step3.activities.explain_topic.title,
      desc: STRINGS.learn.step3.activities.explain_topic.desc,
      badge: STRINGS.learn.step3.activities.explain_topic.badge,
      icon: <Lightbulb className="w-5 h-5 text-amber-600" />,
    },
    {
      key: 'give_examples',
      title: STRINGS.learn.step3.activities.give_examples.title,
      desc: STRINGS.learn.step3.activities.give_examples.desc,
      badge: STRINGS.learn.step3.activities.give_examples.badge,
      icon: <Layers className="w-5 h-5 text-emerald-600" />,
    },
    {
      key: 'difficult_concept',
      title: STRINGS.learn.step3.activities.difficult_concept.title,
      desc: STRINGS.learn.step3.activities.difficult_concept.desc,
      badge: STRINGS.learn.step3.activities.difficult_concept.badge,
      icon: <Puzzle className="w-5 h-5 text-purple-600" />,
    },
    {
      key: 'practice',
      title: STRINGS.learn.step3.activities.practice.title,
      desc: STRINGS.learn.step3.activities.practice.desc,
      badge: STRINGS.learn.step3.activities.practice.badge,
      icon: <CheckCircle2 className="w-5 h-5 text-teal-600" />,
    },
    {
      key: 'test',
      title: STRINGS.learn.step3.activities.test.title,
      desc: STRINGS.learn.step3.activities.test.desc,
      badge: STRINGS.learn.step3.activities.test.badge,
      icon: <GraduationCap className="w-5 h-5 text-indigo-600" />,
    },
  ];

  return (
    <div className="max-w-5xl mx-auto px-4 py-8">
      {/* Header Banner */}
      <div className="text-center mb-8">
        <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-brand-50 border border-brand-200 text-brand-700 text-xs font-semibold mb-3">
          <Sparkles className="w-3.5 h-3.5 text-brand-600" />
          <span>{STRINGS.learn.tagline}</span>
        </div>
        <h1 className="text-3xl sm:text-4xl font-extrabold text-slate-900 tracking-tight mb-2">
          {STRINGS.learn.title}
        </h1>
        <p className="text-sm sm:text-base text-slate-600 max-w-2xl mx-auto">
          {STRINGS.learn.subtitle}
        </p>
      </div>

      {/* Error alert */}
      {error && (
        <div className="mb-6 p-4 rounded-2xl bg-rose-50 border border-rose-200 text-rose-800 text-sm flex items-start justify-between">
          <span>{error}</span>
          <button
            onClick={() => setError(null)}
            className="text-xs font-semibold underline ml-4 hover:text-rose-900"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Main Container */}
      {!lessonResult && streamStatus === 'idle' ? (
        <div className="space-y-8 bg-white p-6 sm:p-8 rounded-3xl border border-slate-200/80 shadow-sm">
          {/* Step 1: Class Selection */}
          <div>
            <h2 className="text-sm font-bold text-slate-900 uppercase tracking-wider mb-3 flex items-center gap-2">
              <span className="w-6 h-6 rounded-full bg-brand-100 text-brand-700 flex items-center justify-center text-xs">
                1
              </span>
              {STRINGS.learn.step1.title}
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <button
                type="button"
                onClick={() => handleSelectGrade('6')}
                className={`p-4 rounded-2xl border text-left transition-all ${
                  grade === '6'
                    ? 'border-brand-500 bg-brand-50/70 shadow-sm ring-2 ring-brand-500/20'
                    : 'border-slate-200 hover:border-slate-300 hover:bg-slate-50'
                }`}
              >
                <div className="flex items-center justify-between mb-1">
                  <span className="font-bold text-slate-900">
                    {STRINGS.learn.step1.class6Title}
                  </span>
                  <span className="text-[11px] font-semibold bg-brand-100 text-brand-700 px-2 py-0.5 rounded-full">
                    NCERT
                  </span>
                </div>
                <p className="text-xs text-slate-500">
                  {STRINGS.learn.step1.class6Sub}
                </p>
              </button>

              <button
                type="button"
                onClick={() => handleSelectGrade('7')}
                className={`p-4 rounded-2xl border text-left transition-all ${
                  grade === '7'
                    ? 'border-brand-500 bg-brand-50/70 shadow-sm ring-2 ring-brand-500/20'
                    : 'border-slate-200 hover:border-slate-300 hover:bg-slate-50'
                }`}
              >
                <div className="flex items-center justify-between mb-1">
                  <span className="font-bold text-slate-900">
                    {STRINGS.learn.step1.class7Title}
                  </span>
                  <span className="text-[11px] font-semibold bg-brand-100 text-brand-700 px-2 py-0.5 rounded-full">
                    NCERT
                  </span>
                </div>
                <p className="text-xs text-slate-500">
                  {STRINGS.learn.step1.class7Sub}
                </p>
              </button>
            </div>
          </div>

          {/* Step 2: Chapter Selection */}
          <div>
            <h2 className="text-sm font-bold text-slate-900 uppercase tracking-wider mb-3 flex items-center gap-2">
              <span className="w-6 h-6 rounded-full bg-brand-100 text-brand-700 flex items-center justify-center text-xs">
                2
              </span>
              {STRINGS.learn.step2.title}
            </h2>
            <select
              value={chapter}
              onChange={(e) => setChapter(e.target.value)}
              className="w-full bg-slate-50 border border-slate-200 rounded-2xl p-3.5 text-sm text-slate-800 font-medium focus:ring-2 focus:ring-brand-500 focus:outline-none transition-all"
            >
              {filteredChapters.map((ch) => (
                <option key={ch.chapter} value={ch.chapter}>
                  {ch.display}
                </option>
              ))}
            </select>
          </div>

          {/* Step 3: Activity Cards */}
          <div>
            <h2 className="text-sm font-bold text-slate-900 uppercase tracking-wider mb-3 flex items-center gap-2">
              <span className="w-6 h-6 rounded-full bg-brand-100 text-brand-700 flex items-center justify-center text-xs">
                3
              </span>
              {STRINGS.learn.step3.title}
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3.5">
              {activitiesList.map((item) => {
                const isSelected = activity === item.key;
                return (
                  <button
                    key={item.key}
                    type="button"
                    onClick={() => setActivity(item.key)}
                    className={`p-4 rounded-2xl border text-left transition-all flex flex-col justify-between ${
                      isSelected
                        ? 'border-brand-500 bg-gradient-to-b from-brand-50/80 to-indigo-50/40 shadow-sm ring-2 ring-brand-500/20'
                        : 'border-slate-200 bg-white hover:border-slate-300 hover:bg-slate-50/80'
                    }`}
                  >
                    <div>
                      <div className="flex items-center justify-between mb-2">
                        <div className="p-2 rounded-xl bg-slate-100">
                          {item.icon}
                        </div>
                        <span
                          className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                            isSelected
                              ? 'bg-brand-600 text-white'
                              : 'bg-slate-100 text-slate-600'
                          }`}
                        >
                          {item.badge}
                        </span>
                      </div>
                      <h3 className="font-bold text-sm text-slate-900 mb-1">
                        {item.title}
                      </h3>
                      <p className="text-xs text-slate-500 leading-relaxed">
                        {item.desc}
                      </p>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Step 4: Optional Preferences */}
          <div className="p-5 rounded-2xl bg-slate-50/70 border border-slate-200/80 space-y-4">
            <h2 className="text-xs font-bold text-slate-700 uppercase tracking-wider flex items-center gap-1.5">
              <Sliders className="w-4 h-4 text-slate-500" />
              <span>{STRINGS.learn.step4.title}</span>
            </h2>

            {/* Optional Topic text input */}
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                {STRINGS.learn.step4.topicLabel}
              </label>
              <input
                type="text"
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
                placeholder={STRINGS.learn.step4.topicPlaceholder}
                className="w-full bg-white border border-slate-200 rounded-xl px-3.5 py-2 text-sm text-slate-800 placeholder:text-slate-400 focus:ring-2 focus:ring-brand-500 focus:outline-none"
              />
            </div>

            {/* Style and Language in grid */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                  {STRINGS.learn.step4.styleLabel}
                </label>
                <div className="flex items-center gap-1.5">
                  {(['simple', 'step_by_step', 'detailed'] as GuidedLearnStyle[]).map((s) => (
                    <button
                      key={s}
                      type="button"
                      onClick={() => setStyle(s)}
                      className={`flex-1 py-1.5 px-2 rounded-xl text-xs font-semibold border transition-all ${
                        style === s
                          ? 'border-brand-500 bg-white text-brand-700 shadow-sm font-bold'
                          : 'border-slate-200 bg-white/60 text-slate-600 hover:bg-white'
                      }`}
                    >
                      {STRINGS.learn.step4.styles[s]}
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                  <span className="flex items-center gap-1">
                    <Globe className="w-3.5 h-3.5 text-slate-500" />
                    {STRINGS.learn.step4.languageLabel}
                  </span>
                </label>
                <div className="flex items-center gap-1.5">
                  {(['english', 'hindi', 'hinglish'] as GuidedLearnLanguage[]).map((l) => (
                    <button
                      key={l}
                      type="button"
                      onClick={() => setLanguage(l)}
                      className={`flex-1 py-1.5 px-2 rounded-xl text-xs font-semibold border transition-all ${
                        language === l
                          ? 'border-brand-500 bg-white text-brand-700 shadow-sm font-bold'
                          : 'border-slate-200 bg-white/60 text-slate-600 hover:bg-white'
                      }`}
                    >
                      {STRINGS.learn.step4.languages[l]}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </div>

          {/* Action Button */}
          <div className="pt-2 flex flex-col sm:flex-row items-center justify-between gap-3">
            <div className="text-xs text-slate-500">
              Selected:{' '}
              <span className="font-semibold text-slate-700">
                Class {grade} · {selectedChapterObj?.name}
              </span>
            </div>

            <button
              type="button"
              onClick={handleStartLearning}
              className="w-full sm:w-auto px-8 py-3.5 rounded-2xl bg-gradient-to-r from-brand-600 to-indigo-600 hover:from-brand-700 hover:to-indigo-700 text-white font-bold text-sm shadow-md shadow-brand-500/25 flex items-center justify-center gap-2 transition-all transform active:scale-95"
            >
              <span>{STRINGS.learn.actions.start}</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      ) : (
        /* Lesson View or Streaming State */
        <div className="space-y-6">
          {/* Progress state indicator */}
          {streamStatus !== 'idle' && (
            <div className="p-4 rounded-2xl bg-indigo-50 border border-indigo-200 text-indigo-900 text-xs font-medium flex items-center justify-between animate-pulse">
              <div className="flex items-center gap-2">
                <Loader2 className="w-4 h-4 animate-spin text-indigo-600" />
                <span>
                  {streamStatus === 'searching' && STRINGS.learn.status.searching}
                  {streamStatus === 'writing' && STRINGS.learn.status.writing}
                  {streamStatus === 'verifying' && STRINGS.learn.status.verifying}
                </span>
              </div>
              <span className="text-[11px] bg-indigo-100 text-indigo-700 px-2 py-0.5 rounded-full font-semibold">
                {STRINGS.learn.classChapterBadge.replace('{grade}', grade).replace('{chapter}', chapter)}
              </span>
            </div>
          )}

          {/* The Structured Lesson Card */}
          <div className="bg-white rounded-3xl border border-slate-200/90 shadow-sm overflow-hidden">
            {/* Lesson Card Header */}
            <div className="p-6 sm:p-8 bg-gradient-to-r from-slate-50 via-brand-50/30 to-indigo-50/20 border-b border-slate-200 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div>
                <div className="flex items-center gap-2 mb-2">
                  <span className="text-xs font-bold bg-brand-100 text-brand-700 px-2.5 py-0.5 rounded-full">
                    {STRINGS.learn.scienceClassBadge.replace('{grade}', grade)}
                  </span>
                  <span className="text-xs font-bold bg-slate-100 text-slate-700 px-2.5 py-0.5 rounded-full">
                    {selectedChapterObj?.name || chapter}
                  </span>
                  {(lessonResult?.grounded ?? true) && (
                    <span className="text-xs font-bold bg-emerald-100 text-emerald-800 px-2.5 py-0.5 rounded-full flex items-center gap-1">
                      <ShieldCheck className="w-3.5 h-3.5" />
                      {STRINGS.learn.verifiedBadge}
                    </span>
                  )}
                </div>
                <h2 className="text-xl sm:text-2xl font-extrabold text-slate-900">
                  {lessonResult?.title || (topic ? `${selectedChapterObj?.name}: ${topic}` : selectedChapterObj?.name)}
                </h2>
              </div>

              <button
                type="button"
                onClick={handleResetSelections}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 text-xs font-semibold transition-all self-start sm:self-center"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                <span>{STRINGS.learn.actions.changeSelection}</span>
              </button>
            </div>

            {/* Lesson Body */}
            <div className="p-6 sm:p-8 text-slate-800 leading-relaxed text-sm sm:text-base">
              {streamedContent ? (
                <div>
                  <MarkdownRenderer content={streamedContent} />
                  {streamStatus === 'writing' && (
                    <span className="inline-block w-2 h-4 ml-1 bg-brand-500 animate-pulse align-middle rounded-xs" />
                  )}
                </div>
              ) : (
                <div className="py-12 text-center text-slate-400">
                  <Loader2 className="w-6 h-6 animate-spin mx-auto mb-2 text-brand-600" />
                  <p className="text-xs">{STRINGS.learn.actions.loading}</p>
                </div>
              )}
            </div>

            {/* Citations Accordion */}
            {lessonResult && lessonResult.sources && lessonResult.sources.length > 0 && (
              <div className="px-6 sm:px-8 pb-6 border-t border-slate-100 pt-4">
                <CitationsAccordion sources={lessonResult.sources} />
              </div>
            )}
          </div>

          {/* Follow-up Suggested Actions Bar */}
          {lessonResult && (
            <div className="p-6 rounded-3xl bg-white border border-slate-200/90 shadow-sm space-y-3">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-600 flex items-center gap-1.5">
                <Sparkles className="w-3.5 h-3.5 text-brand-600" />
                <span>{STRINGS.learn.actions.followupTitle}</span>
              </h3>

              <div className="flex flex-wrap gap-2">
                {lessonResult.suggested_followups.map((actText, idx) => (
                  <button
                    key={idx}
                    type="button"
                    disabled={isSimplifying || streamStatus !== 'idle'}
                    onClick={() => handleFollowup(actText)}
                    className="px-3.5 py-2 rounded-xl bg-slate-50 border border-slate-200 hover:border-brand-400 hover:bg-brand-50/70 text-slate-800 hover:text-brand-800 text-xs font-bold transition-all flex items-center gap-1.5 shadow-2xs active:scale-95 disabled:opacity-50"
                  >
                    {actText === 'Explain It More Simply' && <span>🎈</span>}
                    {actText === 'Give Me Another Example' && <span>🍎</span>}
                    {actText === 'Explain a Difficult Word' && <span>🧩</span>}
                    {actText === 'Summarize This Chapter' && <span>📝</span>}
                    {actText === 'Ask Me Five Questions' && <span>✏️</span>}
                    {actText === 'Test My Understanding' && <span>🏆</span>}
                    <span>{actText}</span>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
