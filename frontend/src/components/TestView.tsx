import React, { useState } from 'react';
import confetti from 'canvas-confetti';
import { Award, CheckCircle2, XCircle, RotateCcw, ArrowRight, Play, Loader2 } from 'lucide-react';
import { Chapter, TestQuestion, TestSubmitResponse } from '../types';
import { startTest, submitTest } from '../api';
import { saveHistoryItem } from '../utils/historyStorage';
import { STRINGS } from '../constants/strings';

interface TestViewProps {
  chapters: Chapter[];
  initialGrade?: string;
  initialChapter?: string;
}

export const TestView: React.FC<TestViewProps> = ({
  chapters,
  initialGrade = '6',
  initialChapter,
}) => {
  const [grade, setGrade] = useState<string>(initialGrade);
  const [chapter, setChapter] = useState<string>(
    initialChapter || (chapters.find((c) => c.class === initialGrade)?.chapter || 'ch01')
  );
  const [numQuestions, setNumQuestions] = useState<number>(5);

  const [testId, setTestId] = useState<string | null>(null);
  const [questions, setQuestions] = useState<TestQuestion[]>([]);
  const [userAnswers, setUserAnswers] = useState<Record<string, string>>({});
  const [isStarting, setIsStarting] = useState<boolean>(false);
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [result, setResult] = useState<TestSubmitResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const filteredChapters = chapters.filter((c) => c.class === grade);

  const handleStartTest = async () => {
    setIsStarting(true);
    setError(null);
    setResult(null);
    setUserAnswers({});

    try {
      const res = await startTest({ grade, chapter, n: Math.max(1, Math.min(20, numQuestions)) });
      setTestId(res.test_id);
      setQuestions(res.questions);
    } catch (err: any) {
      setError(err.message || 'Failed to start quiz.');
    } finally {
      setIsStarting(false);
    }
  };

  const handleSelectAnswer = (qid: number, answerText: string) => {
    setUserAnswers((prev) => ({ ...prev, [String(qid)]: answerText }));
  };

  const handleSubmit = async () => {
    if (!testId) return;
    setIsSubmitting(true);
    setError(null);

    try {
      const res = await submitTest({ test_id: testId, answers: userAnswers });
      setResult(res);

      // Save quiz result to student history
      const chObj = chapters.find((c) => c.class === grade && c.chapter === chapter);
      saveHistoryItem({
        type: 'quiz',
        grade: grade,
        chapter: chapter,
        chapterName: chObj?.name,
        title: `Chapter Quiz: ${chObj?.name || `Chapter ${chapter}`}`,
        summary: `Score: ${res.score}/${res.total} (${res.percentage}%). ${res.feedback}`,
        content: `## 🏆 Chapter Quiz Results: ${chObj?.name || chapter}\n\n* **Score**: ${res.score} / ${res.total} (${res.percentage}%)\n* **Feedback**: ${res.feedback}\n\n### Review:\n\n${res.results
          .map(
            (r, i) =>
              `**Q${i + 1}: ${r.question}**\n* Your Answer: ${r.your_answer || '(unanswered)'} ${
                r.is_correct ? '✅' : '❌'
              }\n* Correct Answer: ${r.correct_answer}\n* Explanation: ${r.explanation}`
          )
          .join('\n\n')}`,
        details: {
          score: res.score,
          total: res.total,
          percentage: res.percentage,
        },
      });

      if (res.percentage >= 60) {
        confetti({
          particleCount: 80,
          spread: 70,
          origin: { y: 0.6 },
        });
      }
    } catch (err: any) {
      setError(err.message || 'Failed to submit test.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleReset = () => {
    setTestId(null);
    setQuestions([]);
    setUserAnswers({});
    setResult(null);
  };

  return (
    <div className="max-w-4xl mx-auto px-4 py-6">
      {/* Quiz Config Header (visible when not in an active test) */}
      {!testId && (
        <div className="bg-gradient-to-r from-purple-500/10 via-brand-500/10 to-indigo-500/10 border border-purple-200/60 rounded-3xl p-6 mb-6">
          <div className="flex items-center gap-3 mb-2">
            <div className="w-10 h-10 rounded-2xl bg-purple-600 text-white flex items-center justify-center shadow-md shadow-purple-500/20">
              <Award className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-xl font-bold text-slate-800">{STRINGS.test.title}</h2>
              <p className="text-xs text-slate-500">{STRINGS.test.subtitle}</p>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 mt-4 pt-4 border-t border-purple-200/40 text-xs">
            <div>
              <label className="block text-[11px] font-bold text-slate-500 uppercase mb-1">
                {STRINGS.test.gradeLabel}
              </label>
              <div className="flex gap-1 bg-white/80 p-1 rounded-xl border border-slate-200">
                <button
                  onClick={() => {
                    setGrade('6');
                    const first = chapters.find((c) => c.class === '6')?.chapter || 'ch01';
                    setChapter(first);
                  }}
                  className={`flex-1 py-1 rounded-lg font-bold transition-all ${
                    grade === '6' ? 'bg-purple-600 text-white shadow-xs' : 'text-slate-600'
                  }`}
                >
                  {STRINGS.test.class6Btn}
                </button>
                <button
                  onClick={() => {
                    setGrade('7');
                    const first = chapters.find((c) => c.class === '7')?.chapter || 'ch01';
                    setChapter(first);
                  }}
                  className={`flex-1 py-1 rounded-lg font-bold transition-all ${
                    grade === '7' ? 'bg-purple-600 text-white shadow-xs' : 'text-slate-600'
                  }`}
                >
                  {STRINGS.test.class7Btn}
                </button>
              </div>
            </div>

            <div>
              <label className="block text-[11px] font-bold text-slate-500 uppercase mb-1">
                {STRINGS.test.chapterLabel}
              </label>
              <select
                value={chapter}
                onChange={(e) => setChapter(e.target.value)}
                className="w-full bg-white border border-slate-200 rounded-xl px-2.5 py-1.5 text-xs text-slate-700 truncate focus:outline-none focus:ring-2 focus:ring-purple-500/20"
              >
                {filteredChapters.map((ch) => (
                  <option key={`${ch.class}_${ch.chapter}`} value={ch.chapter}>
                    {ch.name} ({ch.chapter})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-[11px] font-bold text-slate-500 uppercase mb-1">
                {STRINGS.test.countLabel}
              </label>
              <input
                type="number"
                min={1}
                max={20}
                value={numQuestions}
                onChange={(e) => {
                  const val = parseInt(e.target.value, 10);
                  if (!isNaN(val)) {
                    setNumQuestions(Math.max(1, Math.min(20, val)));
                  } else if (e.target.value === '') {
                    setNumQuestions(1);
                  }
                }}
                className="w-full bg-white border border-slate-200 rounded-xl px-2.5 py-1.5 text-xs text-slate-700 font-bold focus:outline-none focus:ring-2 focus:ring-purple-500/20"
              />
            </div>

            <div className="flex items-end">
              <button
                onClick={handleStartTest}
                disabled={isStarting || !chapter}
                className="w-full py-2 px-4 rounded-xl bg-gradient-to-r from-purple-600 to-indigo-600 text-white font-bold shadow-md shadow-purple-500/20 hover:from-purple-700 hover:to-indigo-700 transition-all flex items-center justify-center gap-1.5 disabled:opacity-50"
              >
                {isStarting ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    <span>{STRINGS.test.preparingBtn}</span>
                  </>
                ) : (
                  <>
                    <Play className="w-4 h-4 fill-white" />
                    <span>{STRINGS.test.startBtn}</span>
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Error alert */}
      {error && (
        <div className="p-4 mb-6 bg-rose-50 border border-rose-200 rounded-2xl text-rose-800 text-xs">
          {error}
        </div>
      )}

      {/* Active Quiz Form */}
      {testId && !result && (
        <div className="space-y-6">
          <div className="bg-white border border-slate-200/80 p-4 rounded-2xl flex items-center justify-between text-xs font-semibold">
            <span className="text-slate-600">
              {STRINGS.test.quizProgress
                .replace('{grade}', grade)
                .replace('{chapter}', chapter)
                .replace('{count}', String(questions.length))}
            </span>
            <span className="text-purple-700 font-bold bg-purple-50 border border-purple-200 px-2.5 py-0.5 rounded-full">
              Answered: {Object.keys(userAnswers).length} / {questions.length}
            </span>
          </div>

          {questions.map((q, idx) => (
            <div
              key={q.id}
              className="bg-white border border-slate-200/80 rounded-3xl p-5 sm:p-6 shadow-xs"
            >
              <div className="flex items-start gap-3">
                <span className="w-7 h-7 rounded-xl bg-purple-50 text-purple-700 font-bold text-xs flex items-center justify-center shrink-0">
                  {idx + 1}
                </span>
                <div className="flex-1">
                  <h3 className="text-sm sm:text-base font-semibold text-slate-800 mb-3">
                    {q.question}
                  </h3>

                  {q.options && q.options.length > 0 ? (
                    <div className="space-y-2">
                      {q.options.map((opt, optIdx) => {
                        const isSelected = userAnswers[String(q.id)] === opt;
                        return (
                          <button
                            key={optIdx}
                            onClick={() => handleSelectAnswer(q.id, opt)}
                            className={`w-full text-left p-3 rounded-2xl border text-xs sm:text-sm transition-all flex items-center justify-between ${
                              isSelected
                                ? 'bg-purple-50 border-purple-500 text-purple-900 font-bold shadow-xs'
                                : 'bg-slate-50 border-slate-200 text-slate-700 hover:bg-slate-100'
                            }`}
                          >
                            <span>{opt}</span>
                            {isSelected && (
                              <CheckCircle2 className="w-4 h-4 text-purple-600 shrink-0" />
                            )}
                          </button>
                        );
                      })}
                    </div>
                  ) : (
                    <textarea
                      rows={2}
                      value={userAnswers[String(q.id)] || ''}
                      onChange={(e) => handleSelectAnswer(q.id, e.target.value)}
                      placeholder="Write your brief answer in 1–2 sentences..."
                      className="w-full text-xs p-3 rounded-2xl border border-slate-200 bg-slate-50 focus:bg-white focus:outline-none focus:ring-2 focus:ring-purple-500/20"
                    />
                  )}
                </div>
              </div>
            </div>
          ))}

          {/* Submit Quiz Button */}
          <div className="pt-2 flex items-center justify-between">
            <button
              onClick={handleReset}
              className="text-xs text-slate-500 hover:text-slate-800 font-medium px-4 py-2"
            >
              {STRINGS.test.cancelBtn}
            </button>
            <button
              onClick={handleSubmit}
              disabled={isSubmitting || Object.keys(userAnswers).length === 0}
              className="py-2.5 px-6 rounded-2xl bg-gradient-to-r from-purple-600 to-indigo-600 text-white font-bold shadow-md shadow-purple-500/25 hover:from-purple-700 hover:to-indigo-700 transition-all flex items-center gap-2 disabled:opacity-50"
            >
              {isSubmitting ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>{STRINGS.test.evaluatingBtn}</span>
                </>
              ) : (
                <>
                  <span>{STRINGS.test.submitBtn}</span>
                  <ArrowRight className="w-4 h-4" />
                </>
              )}
            </button>
          </div>
        </div>
      )}

      {/* Quiz Results Screen */}
      {result && (
        <div className="space-y-6">
          {/* Score Card */}
          <div className="bg-white border border-slate-200/80 rounded-3xl p-6 sm:p-8 text-center shadow-sm">
            <div className="inline-flex items-center justify-center w-16 h-16 rounded-full bg-purple-50 border border-purple-200 mb-4">
              <span className="text-2xl font-black text-purple-700">{result.percentage}%</span>
            </div>
            <h3 className="text-xl font-bold text-slate-800 mb-1">
              {STRINGS.test.scoreFormat
                .replace('{score}', String(result.score))
                .replace('{total}', String(result.total))}
            </h3>
            <p className="text-xs text-slate-600 max-w-md mx-auto leading-relaxed mt-2 bg-slate-50 p-3 rounded-2xl border border-slate-100">
              {result.feedback}
            </p>

            <button
              onClick={handleReset}
              className="mt-5 inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-purple-600 text-white text-xs font-bold hover:bg-purple-700 shadow-sm transition-all"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>{STRINGS.test.retakeBtn}</span>
            </button>
          </div>

          {/* Question Breakdown */}
          <h4 className="text-xs font-bold text-slate-500 uppercase tracking-wide">
            {STRINGS.test.reviewTitle}
          </h4>

          {result.results.map((res, i) => (
            <div
              key={i}
              className={`bg-white border rounded-3xl p-5 shadow-xs transition-all ${
                res.is_correct ? 'border-emerald-200' : 'border-rose-200'
              }`}
            >
              <div className="flex items-start gap-3">
                <span
                  className={`w-7 h-7 rounded-xl font-bold text-xs flex items-center justify-center shrink-0 ${
                    res.is_correct
                      ? 'bg-emerald-100 text-emerald-800'
                      : 'bg-rose-100 text-rose-800'
                  }`}
                >
                  {res.is_correct ? <CheckCircle2 className="w-4 h-4" /> : <XCircle className="w-4 h-4" />}
                </span>
                <div className="flex-1 text-xs">
                  <h5 className="font-semibold text-slate-800 text-sm mb-2">{res.question}</h5>
                  <div className="space-y-1 mb-2">
                    <p className="text-slate-600">
                      <span className="font-semibold">{STRINGS.test.yourAnswer}</span>{' '}
                      <span className={res.is_correct ? 'text-emerald-700 font-bold' : 'text-rose-700'}>
                        {res.your_answer || STRINGS.test.noAnswer}
                      </span>
                    </p>
                    {!res.is_correct && (
                      <p className="text-slate-700">
                        <span className="font-semibold">{STRINGS.test.correctAnswer}</span>{' '}
                        <span className="text-emerald-700 font-bold">{res.correct_answer}</span>
                      </p>
                    )}
                  </div>
                  {res.explanation && (
                    <div className="bg-slate-50 p-2.5 rounded-xl border border-slate-100 text-[11px] text-slate-500 leading-relaxed italic">
                      <span className="font-bold not-italic text-slate-600">
                        {STRINGS.test.explanationLabel}{' '}
                      </span>
                      {res.explanation}
                    </div>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
