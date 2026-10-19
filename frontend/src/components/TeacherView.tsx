import React, { useState } from 'react';
import { School, Copy, Check, Sparkles, FileText, Loader2 } from 'lucide-react';
import { Chapter, PracticeItem } from '../types';
import { fetchPractice } from '../api';
import { STRINGS } from '../constants/strings';

interface TeacherViewProps {
  chapters: Chapter[];
}

export const TeacherView: React.FC<TeacherViewProps> = ({ chapters }) => {
  const [grade, setGrade] = useState<string>('6');
  const [chapter, setChapter] = useState<string>(
    chapters.find((c) => c.class === '6')?.chapter || 'ch01'
  );
  const [questionType, setQuestionType] = useState<string>('mcq');
  const [numQuestions, setNumQuestions] = useState<number>(5);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [worksheetItems, setWorksheetItems] = useState<PracticeItem[]>([]);
  const [copied, setCopied] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const filteredChapters = chapters.filter((c) => c.class === grade);

  const handleGenerateWorksheet = async () => {
    setIsLoading(true);
    setError(null);
    try {
      const res = await fetchPractice({
        grade,
        chapter,
        question_type: questionType,
        n: Math.max(1, Math.min(20, numQuestions)),
      });
      setWorksheetItems(res.questions);
    } catch (err: any) {
      setError(err.message || 'Failed to generate worksheet.');
    } finally {
      setIsLoading(false);
    }
  };

  const handleCopy = () => {
    if (worksheetItems.length === 0) return;

    const chapterObj = chapters.find((c) => c.class === grade && c.chapter === chapter);
    const chapterName = chapterObj ? chapterObj.name : chapter;

    let text = `NCERT SCIENCE CLASS ${grade} - WORKSHEET\n`;
    text += `Chapter: ${chapterName} (${chapter})\n`;
    text += `Question Type: ${questionType.toUpperCase()}\n`;
    text += `--------------------------------------------------\n\n`;

    text += `QUESTIONS:\n\n`;
    worksheetItems.forEach((q, idx) => {
      text += `Q${idx + 1}. ${q.question}\n`;
      if (q.options && q.options.length > 0) {
        q.options.forEach((opt) => {
          text += `   [ ] ${opt}\n`;
        });
      }
      text += `\n`;
    });

    text += `\n--------------------------------------------------\n`;
    text += `TEACHER ANSWER KEY & EXPLANATIONS:\n\n`;
    worksheetItems.forEach((q, idx) => {
      text += `Q${idx + 1} Answer: ${q.answer}\n`;
      text += `   Explanation: ${q.explanation}\n\n`;
    });

    navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2500);
  };

  return (
    <div className="max-w-4xl mx-auto px-4 py-6">
      {/* Header */}
      <div className="bg-gradient-to-r from-blue-500/10 via-brand-500/10 to-indigo-500/10 border border-blue-200/60 rounded-3xl p-6 mb-6">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-10 h-10 rounded-2xl bg-blue-600 text-white flex items-center justify-center shadow-md shadow-blue-500/20">
            <School className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-xl font-bold text-slate-800">{STRINGS.teacher.title}</h2>
            <p className="text-xs text-slate-500">{STRINGS.teacher.subtitle}</p>
          </div>
        </div>

        {/* Controls */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 mt-4 pt-4 border-t border-blue-200/40 text-xs">
          <div>
            <label className="block text-[11px] font-bold text-slate-500 uppercase mb-1">
              {STRINGS.teacher.gradeLabel}
            </label>
            <div className="flex gap-1 bg-white/80 p-1 rounded-xl border border-slate-200">
              <button
                onClick={() => {
                  setGrade('6');
                  const first = chapters.find((c) => c.class === '6')?.chapter || 'ch01';
                  setChapter(first);
                }}
                className={`flex-1 py-1 rounded-lg font-bold transition-all ${
                  grade === '6' ? 'bg-blue-600 text-white shadow-xs' : 'text-slate-600'
                }`}
              >
                {STRINGS.teacher.class6Btn}
              </button>
              <button
                onClick={() => {
                  setGrade('7');
                  const first = chapters.find((c) => c.class === '7')?.chapter || 'ch01';
                  setChapter(first);
                }}
                className={`flex-1 py-1 rounded-lg font-bold transition-all ${
                  grade === '7' ? 'bg-blue-600 text-white shadow-xs' : 'text-slate-600'
                }`}
              >
                {STRINGS.teacher.class7Btn}
              </button>
            </div>
          </div>

          <div>
            <label className="block text-[11px] font-bold text-slate-500 uppercase mb-1">
              {STRINGS.teacher.chapterLabel}
            </label>
            <select
              value={chapter}
              onChange={(e) => setChapter(e.target.value)}
              className="w-full bg-white border border-slate-200 rounded-xl px-2.5 py-1.5 text-xs text-slate-700 truncate focus:outline-none focus:ring-2 focus:ring-blue-500/20"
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
              {STRINGS.teacher.formatLabel}
            </label>
            <select
              value={questionType}
              onChange={(e) => setQuestionType(e.target.value)}
              className="w-full bg-white border border-slate-200 rounded-xl px-2.5 py-1.5 text-xs text-slate-700 focus:outline-none focus:ring-2 focus:ring-blue-500/20"
            >
              <option value="mcq">{STRINGS.teacher.types.mcq}</option>
              <option value="short_answer">{STRINGS.teacher.types.shortAnswer}</option>
              <option value="case_based">{STRINGS.teacher.types.caseBased}</option>
            </select>
          </div>

          <div>
            <label className="block text-[11px] font-bold text-slate-500 uppercase mb-1">
              {STRINGS.teacher.countLabel}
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
              className="w-full bg-white border border-slate-200 rounded-xl px-2.5 py-1.5 text-xs text-slate-700 font-bold focus:outline-none focus:ring-2 focus:ring-blue-500/20"
            />
          </div>

          <div className="flex items-end">
            <button
              onClick={handleGenerateWorksheet}
              disabled={isLoading || !chapter}
              className="w-full py-2 px-4 rounded-xl bg-gradient-to-r from-blue-600 to-indigo-600 text-white font-bold shadow-md shadow-blue-500/20 hover:from-blue-700 hover:to-indigo-700 transition-all flex items-center justify-center gap-1.5 disabled:opacity-50"
            >
              {isLoading ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>{STRINGS.teacher.draftingBtn}</span>
                </>
              ) : (
                <>
                  <Sparkles className="w-4 h-4" />
                  <span>{STRINGS.teacher.createBtn}</span>
                </>
              )}
            </button>
          </div>
        </div>
      </div>

      {/* Error alert */}
      {error && (
        <div className="p-4 mb-6 bg-rose-50 border border-rose-200 rounded-2xl text-rose-800 text-xs">
          {error}
        </div>
      )}

      {/* Generated Worksheet View */}
      {worksheetItems.length > 0 && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-800 flex items-center gap-2">
              <FileText className="w-4 h-4 text-blue-600" />
              <span>
                {STRINGS.teacher.worksheetCount.replace('{count}', String(worksheetItems.length))}
              </span>
            </h3>
            <button
              onClick={handleCopy}
              className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-white border border-slate-200 hover:border-blue-400 text-slate-700 font-semibold text-xs shadow-xs transition-all hover:bg-blue-50/50"
            >
              {copied ? (
                <>
                  <Check className="w-4 h-4 text-emerald-600" />
                  <span className="text-emerald-700 font-bold">{STRINGS.teacher.copiedBtn}</span>
                </>
              ) : (
                <>
                  <Copy className="w-4 h-4 text-slate-500" />
                  <span>{STRINGS.teacher.copyBtn}</span>
                </>
              )}
            </button>
          </div>

          <div className="bg-white border border-slate-200/80 rounded-3xl p-6 shadow-sm divide-y divide-slate-100">
            {worksheetItems.map((item, idx) => (
              <div key={item.id} className="py-4 first:pt-0 last:pb-0 text-xs">
                <div className="flex items-start gap-2 mb-2">
                  <span className="font-bold text-slate-900">Q{idx + 1}.</span>
                  <p className="font-medium text-slate-800 text-sm leading-snug">{item.question}</p>
                </div>

                {item.options && item.options.length > 0 && (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 my-2 ml-5">
                    {item.options.map((opt, optIdx) => (
                      <div
                        key={optIdx}
                        className="p-2 bg-slate-50 rounded-xl border border-slate-200/60 text-slate-600"
                      >
                        {opt}
                      </div>
                    ))}
                  </div>
                )}

                <div className="mt-2.5 ml-5 p-2.5 bg-blue-50/60 rounded-xl border border-blue-100 text-[11px]">
                  <span className="font-bold text-blue-900">{STRINGS.teacher.answerLabel} </span>
                  <span className="text-blue-800">{item.answer}</span>
                  <p className="text-slate-500 mt-0.5 italic">{item.explanation}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Empty State */}
      {!isLoading && worksheetItems.length === 0 && !error && (
        <div className="text-center py-12 bg-white border border-slate-200/80 rounded-3xl p-8">
          <School className="w-10 h-10 text-slate-300 mx-auto mb-3" />
          <h3 className="text-sm font-bold text-slate-700">{STRINGS.teacher.emptyTitle}</h3>
          <p className="text-xs text-slate-400 mt-1 max-w-sm mx-auto">
            {STRINGS.teacher.emptySubtitle}
          </p>
        </div>
      )}
    </div>
  );
};
