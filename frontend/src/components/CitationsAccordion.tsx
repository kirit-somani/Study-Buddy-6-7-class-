import React, { useState } from 'react';
import { BookOpen, ChevronDown, ChevronUp, FileText } from 'lucide-react';
import { SourceItem } from '../types';
import { STRINGS } from '../constants/strings';

interface CitationsAccordionProps {
  sources: SourceItem[];
}

export const CitationsAccordion: React.FC<CitationsAccordionProps> = ({ sources }) => {
  const [isOpen, setIsOpen] = useState(false);

  if (!sources || sources.length === 0) return null;

  const countLabel =
    sources.length > 1
      ? `${sources.length} ${STRINGS.chat.citations.multipleSources}`
      : `1 ${STRINGS.chat.citations.singleSource}`;

  return (
    <div className="mt-3 border border-slate-200 rounded-2xl overflow-hidden bg-slate-50/70 text-xs">
      <button
        onClick={() => setIsOpen(!isOpen)}
        className="w-full px-3.5 py-2.5 flex items-center justify-between font-semibold text-slate-700 hover:bg-slate-100/80 transition-colors"
      >
        <div className="flex items-center gap-2">
          <BookOpen className="w-3.5 h-3.5 text-brand-600" />
          <span>{countLabel}</span>
        </div>
        <div className="flex items-center gap-1 text-slate-400">
          <span>{isOpen ? STRINGS.chat.citations.hide : STRINGS.chat.citations.view}</span>
          {isOpen ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
        </div>
      </button>

      {isOpen && (
        <div className="p-3 pt-1 divide-y divide-slate-200/60 bg-white">
          {sources.map((src, i) => (
            <div key={i} className="py-2.5 first:pt-1.5 last:pb-1">
              <div className="flex items-center justify-between mb-1">
                <span className="font-bold text-brand-700 bg-brand-50 px-2 py-0.5 rounded-md border border-brand-200/60">
                  Class {src.cls || '6/7'} · Chapter {src.chapter} · Page {src.page}
                </span>
                {src.section && (
                  <span className="text-[11px] text-slate-500 italic truncate max-w-[200px]">
                    {src.section}
                  </span>
                )}
              </div>
              <div className="flex items-start gap-2 mt-1.5 text-slate-600 pl-1">
                <FileText className="w-3 h-3 text-slate-400 shrink-0 mt-0.5" />
                <p className="leading-relaxed line-clamp-3 text-[11px] italic">
                  "{src.snippet}"
                </p>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
