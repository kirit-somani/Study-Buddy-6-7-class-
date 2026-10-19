import React, { useState } from 'react';
import { CheckCircle2, XCircle, Sparkles, HelpCircle, BookOpen, RefreshCw } from 'lucide-react';
import { Chapter, PracticeItem } from '../types';
import { fetchPractice } from '../api';
import { STRINGS } from '../constants/strings';

interface PracticeViewProps {
  chapters: Chapter[];
  initialGrade?: string;
  initialChapter?: string;
}

export const PracticeView: React.FC<PracticeViewProps> = ({
  chapters,
  initialGrade = '6',
  initialChapter,
}) => {
  const [grade, setGrade] = useState<string>(initialGrade || '6');
  const [chapter, setChapter] = useState<string>(
    initialChapter || (chapters.find((c) => c.class === (initialGrade || '6'))?.chapter || 'ch01')
  );
  const [questionType, setQuestionType] = useState<string>('mcq');
  const [numQuestions, setNumQuestions] = useState<number>(5);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [questions, setQuestions] = useState<PracticeItem[]>([]);
  const [selectedAnswers, setSelectedAnswers] = useState<Record<number, string>>({});
  const [revealedExplanations, setRevealedExplanations] = useState<Record<number, boolean>>({});
  const [error, setError] = useState<string | null>(null);

  const filteredChapters = chapters.filter((c) => c.class === grade);

  const handleGenerate = async () => {
    if (!chapter) return;
    setIsLoading(true);
    setError(null);
    setSelectedAnswers({});
    setRevealedExplanations({});

    try {
      const res = await fetchPractice({
        grade,
        chapter,
        question_type: questionType,
        n: Math.max(1, Math.min(20, numQuestions)),
      });
      setQuestions(res.questions);
    } catch (err: any) {
      setError(err.message || 'Failed to generate practice questions.');
    } finally {
      setIsLoading(false);
    }
  };

  const handleSelectOption = (qid: number, opt: string) => {
    if (selectedAnswers[qid]) return;
    setSelectedAnswers((prev) => ({ ...prev, [qid]: opt }));
    setRevealedExplanations((prev) => ({ ...prev, [qid]: true }));
  };

  const toggleExplanation = (qid: number) => {
    setRevealedExplanations((prev) => ({ ...prev, [qid]: !prev[qid] }));
  };

  const answeredCount = Object.keys(selectedAnswers).length;
  const correctCount = questions.filter(
    (q) =>
      selectedAnswers[q.id] &&
      (selectedAnswers[q.id].toLowerCase() === q.answer.toLowerCase() ||
        q.answer.toLowerCase().includes(selectedAnswers[q.id].toLowerCase()))
  ).length;

  return (
    <div className="max-w-4xl mx-auto px-4 py-6">
      {/* Header */}
      <div className="mb-6 bg-gradient-to-r from-emerald-500/10 via-teal-500/10 to-brand-500/10 border border-emerald-200/60 rounded-3xl p-6">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-10 h-10 rounded-2xl bg-emerald-600 text-white flex items-center justify-center shadow-md shadow-emerald-500/20">
            <BookOpen className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-xl font-bold text-slate-800">{STRINGS.practice.title}</h2>
            <p className="text-xs text-slate-500">{STRINGS.practice.subtitle}</p>
          </div>
        </div>

        {/* Configuration Bar */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 mt-4 pt-4 border-t border-emerald-200/40 text-xs">
          <div>
            <label className="block text-[11px] font-bold text-slate-500 uppercase mb-1">
              {STRINGS.practice.gradeLabel}
            </label>
            <div className="flex gap-1 bg-white/80 p-1 rounded-xl border border-slate-200">
              <button
                onClick={() => {
                  setGrade('6');
                  const firstCh = chapters.find((c) => c.class === '6')?.chapter || 'ch01';
                  setChapter(firstCh);
                }}
                className={`flex-1 py-1 rounded-lg font-bold text-center transition-all ${
                  grade === '6' ? 'bg-emerald-600 text-white shadow-xs' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {STRINGS.practice.class6Btn}
              </button>
              <button
                onClick={() => {
                  setGrade('7');
                  const firstCh = chapters.find((c) => c.class === '7')?.chapter || 'ch01';
                  setChapter(firstCh);
                }}
                className={`flex-1 py-1 rounded-lg font-bold text-center transition-all ${
                  grade === '7' ? 'bg-emerald-600 text-white shadow-xs' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {STRINGS.practice.class7Btn}
              </button>
            </div>
          </div>

          <div>
            <label className="block text-[11px] font-bold text-slate-500 uppercase mb-1">
              {STRINGS.practice.chapterLabel}
            </label>
            <select
              value={chapter}
              onChange={(e) => setChapter(e.target.value)}
              className="w-full bg-white border border-slate-200 rounded-xl px-2.5 py-1.5 text-xs text-slate-700 focus:outline-none focus:ring-2 focus:ring-emerald-500/20 truncate"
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
              {STRINGS.practice.typeLabel}
            </label>
            <select
              value={questionType}
              onChange={(e) => setQuestionType(e.target.value)}
              className="w-full bg-white border border-slate-200 rounded-xl px-2.5 py-1.5 text-xs text-slate-700 focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
            >
              <option value="mcq">{STRINGS.practice.questionTypes.mcq}</option>
              <option value="short_answer">{STRINGS.practice.questionTypes.shortAnswer}</option>
              <option value="case_based">{STRINGS.practice.questionTypes.caseBased}</option>
            </select>
          </div>

          <div>
            <label className="block text-[11px] font-bold text-slate-500 uppercase mb-1">
              {STRINGS.practice.countLabel}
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
              className="w-full bg-white border border-slate-200 rounded-xl px-2.5 py-1.5 text-xs text-slate-700 font-bold focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
            />
          </div>

          <div className="flex items-end">
            <button
              onClick={handleGenerate}
              disabled={isLoading || !chapter}
              className="w-full py-2 px-4 rounded-xl bg-gradient-to-r from-emerald-600 to-teal-600 text-white font-bold shadow-md shadow-emerald-500/20 hover:from-emerald-700 hover:to-teal-700 transition-all flex items-center justify-center gap-1.5 disabled:opacity-50"
            >
              {isLoading ? (
                <>
                  <RefreshCw className="w-4 h-4 animate-spin" />
                  <span>{STRINGS.practice.generatingBtn}</span>
                </>
              ) : (
                <>
                  <Sparkles className="w-4 h-4" />
                  <span>{STRINGS.practice.startBtn}</span>
                </>
              )}
            </button>
          </div>
        </div>
      </div>

      {/* Error Message */}
      {error && (
        <div className="p-4 mb-6 bg-rose-50 border border-rose-200 rounded-2xl text-rose-800 text-xs">
          {error}
        </div>
      )}

      {/* Questions List */}
      {questions.length > 0 && (
        <div className="space-y-6">
          {/* Progress Header */}
          {questionType === 'mcq' && (
            <div className="flex items-center justify-between bg-white border border-slate-200/80 px-4 py-2.5 rounded-2xl text-xs font-semibold">
              <span className="text-slate-600">
                {STRINGS.practice.answeredProgress
                  .replace('{answered}', String(answeredCount))
                  .replace('{total}', String(questions.length))}
              </span>
              <span className="text-emerald-700 font-bold bg-emerald-50 border border-emerald-200 px-2.5 py-0.5 rounded-full">
                {STRINGS.practice.scoreProgress
                  .replace('{score}', String(correctCount))
                  .replace('{answered}', String(answeredCount || 0))}
              </span>
            </div>
          )}

          {questions.map((q, idx) => {
            const userChoice = selectedAnswers[q.id];
            const isAnswered = Boolean(userChoice);
            const isCorrect =
              isAnswered &&
              (userChoice?.toLowerCase() === q.answer.toLowerCase() ||
                q.answer.toLowerCase().includes(userChoice?.toLowerCase() || ''));

            return (
              <div
                key={q.id}
                className="bg-white border border-slate-200/80 rounded-3xl p-5 sm:p-6 shadow-xs hover:border-slate-300 transition-all"
              >
                <div className="flex items-start gap-3">
                  <span className="w-7 h-7 rounded-xl bg-slate-100 font-bold text-slate-700 text-xs flex items-center justify-center shrink-0 mt-0.5">
                    {idx + 1}
                  </span>
                  <div className="flex-1">
                    <h3 className="text-sm sm:text-base font-semibold text-slate-800 leading-snug mb-3">
                      {q.question}
                    </h3>

                    {/* MCQ Options */}
                    {q.options && q.options.length > 0 && (
                      <div className="space-y-2 mt-3">
                        {q.options.map((opt, optIdx) => {
                          const isSelected = userChoice === opt;
                          const isAnswerOption =
                            opt.toLowerCase() === q.answer.toLowerCase() ||
                            q.answer.toLowerCase().includes(opt.toLowerCase());

                          let btnStyle =
                            'bg-slate-50 border-slate-200 text-slate-700 hover:bg-slate-100';

                          if (isAnswered) {
                            if (isAnswerOption) {
                              btnStyle =
                                'bg-emerald-50 border-emerald-400 text-emerald-800 font-bold shadow-xs';
                            } else if (isSelected && !isCorrect) {
                              btnStyle =
                                'bg-rose-50 border-rose-300 text-rose-800 font-medium';
                            } else {
                              btnStyle = 'opacity-60 bg-slate-50 border-slate-200 text-slate-500';
                            }
                          }

                          return (
                            <button
                              key={optIdx}
                              onClick={() => handleSelectOption(q.id, opt)}
                              disabled={isAnswered}
                              className={`w-full text-left p-3 rounded-2xl border text-xs sm:text-sm transition-all flex items-center justify-between ${btnStyle}`}
                            >
                              <span>{opt}</span>
                              {isAnswered && isAnswerOption && (
                                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                              )}
                              {isAnswered && isSelected && !isCorrect && (
                                <XCircle className="w-4 h-4 text-rose-500 shrink-0" />
                              )}
                            </button>
                          );
                        })}
                      </div>
                    )}

                    {/* Non-MCQ: Show answer button */}
                    {(!q.options || q.options.length === 0) && (
                      <div className="mt-3">
                        <button
                          onClick={() => toggleExplanation(q.id)}
                          className="text-xs font-bold text-brand-600 hover:text-brand-800 flex items-center gap-1.5"
                        >
                          <HelpCircle className="w-3.5 h-3.5" />
                          <span>
                            {revealedExplanations[q.id]
                              ? STRINGS.practice.hideAnswer
                              : STRINGS.practice.showAnswer}
                          </span>
                        </button>
                      </div>
                    )}

                    {/* Explanation Box */}
                    {revealedExplanations[q.id] && (
                      <div className="mt-4 p-3.5 bg-brand-50/70 border border-brand-200/60 rounded-2xl text-xs space-y-1.5 animate-fadeIn">
                        <div className="flex items-center gap-1.5 font-bold text-brand-800">
                          <CheckCircle2 className="w-3.5 h-3.5 text-brand-600" />
                          <span>{STRINGS.practice.answerHeader}</span>
                        </div>
                        <p className="text-slate-700 leading-relaxed font-medium">
                          {q.answer}
                        </p>
                        <p className="text-slate-500 italic text-[11px] pt-1">
                          {q.explanation}
                        </p>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Empty State */}
      {!isLoading && questions.length === 0 && !error && (
        <div className="text-center py-12 bg-white border border-slate-200/80 rounded-3xl p-8">
          <BookOpen className="w-10 h-10 text-slate-300 mx-auto mb-3" />
          <h3 className="text-sm font-bold text-slate-700">{STRINGS.practice.emptyTitle}</h3>
          <p className="text-xs text-slate-400 mt-1 max-w-sm mx-auto">
            {STRINGS.practice.emptySubtitle}
          </p>
        </div>
      )}
    </div>
  );
};
