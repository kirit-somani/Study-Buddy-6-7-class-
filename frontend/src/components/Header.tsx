import { Sparkles, BookOpen, CheckCircle, GraduationCap, School, History } from 'lucide-react';
import { STRINGS } from '../constants/strings';

interface HeaderProps {
  activeTab: 'learn' | 'chat' | 'practice' | 'test' | 'teacher' | 'history';
  setActiveTab: (tab: 'learn' | 'chat' | 'practice' | 'test' | 'teacher' | 'history') => void;
  isBackendHealthy: boolean | null;
}

export const Header: React.FC<HeaderProps> = ({ activeTab, setActiveTab, isBackendHealthy }) => {
  return (
    <header className="bg-white/80 backdrop-blur-md sticky top-0 z-30 border-b border-slate-200 shadow-sm transition-all">
      <div className="max-w-6xl mx-auto px-4 sm:px-6 py-3.5 flex flex-col sm:flex-row items-center justify-between gap-3">
        {/* Logo and title */}
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-2xl bg-gradient-to-tr from-brand-600 to-indigo-500 text-white flex items-center justify-center shadow-md shadow-brand-500/25">
            <Sparkles className="w-5 h-5 animate-pulse" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-lg font-bold bg-gradient-to-r from-brand-700 via-indigo-700 to-purple-600 bg-clip-text text-transparent">
                {STRINGS.app.title}
              </h1>
              <span className="text-[11px] font-semibold bg-brand-100 text-brand-700 px-2 py-0.5 rounded-full border border-brand-200">
                {STRINGS.app.gradeBadge}
              </span>
            </div>
            <p className="text-xs text-slate-500 hidden sm:block">
              {STRINGS.app.subtitle}
            </p>
          </div>
        </div>

        {/* Navigation Tabs */}
        <nav className="flex items-center gap-1.5 bg-slate-100/90 p-1 rounded-2xl border border-slate-200 text-xs font-semibold">
          <button
            onClick={() => setActiveTab('learn')}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-xl transition-all ${
              activeTab === 'learn'
                ? 'bg-gradient-to-r from-brand-600 to-indigo-600 text-white shadow-sm font-bold'
                : 'text-slate-700 hover:text-slate-900 hover:bg-white/50'
            }`}
          >
            <Sparkles className={`w-3.5 h-3.5 ${activeTab === 'learn' ? 'text-amber-300' : 'text-amber-500'}`} />
            <span>{STRINGS.header.tabs.learn}</span>
          </button>

          <button
            onClick={() => setActiveTab('chat')}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-xl transition-all ${
              activeTab === 'chat'
                ? 'bg-white text-brand-700 shadow-sm font-bold'
                : 'text-slate-600 hover:text-slate-900 hover:bg-white/50'
            }`}
          >
            <BookOpen className="w-3.5 h-3.5" />
            <span>{STRINGS.header.tabs.chat}</span>
          </button>

          <button
            onClick={() => setActiveTab('practice')}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-xl transition-all ${
              activeTab === 'practice'
                ? 'bg-white text-brand-700 shadow-sm font-bold'
                : 'text-slate-600 hover:text-slate-900 hover:bg-white/50'
            }`}
          >
            <CheckCircle className="w-3.5 h-3.5" />
            <span>{STRINGS.header.tabs.practice}</span>
          </button>

          <button
            onClick={() => setActiveTab('test')}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-xl transition-all ${
              activeTab === 'test'
                ? 'bg-white text-brand-700 shadow-sm font-bold'
                : 'text-slate-600 hover:text-slate-900 hover:bg-white/50'
            }`}
          >
            <GraduationCap className="w-3.5 h-3.5" />
            <span>{STRINGS.header.tabs.test}</span>
          </button>

          <button
            onClick={() => setActiveTab('teacher')}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-xl transition-all ${
              activeTab === 'teacher'
                ? 'bg-white text-brand-700 shadow-sm font-bold'
                : 'text-slate-600 hover:text-slate-900 hover:bg-white/50'
            }`}
          >
            <School className="w-3.5 h-3.5" />
            <span>{STRINGS.header.tabs.teacher}</span>
          </button>

          <button
            onClick={() => setActiveTab('history')}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-xl transition-all ${
              activeTab === 'history'
                ? 'bg-white text-brand-700 shadow-sm font-bold'
                : 'text-slate-600 hover:text-slate-900 hover:bg-white/50'
            }`}
          >
            <History className="w-3.5 h-3.5" />
            <span>{STRINGS.header.tabs.history}</span>
          </button>
        </nav>

        {/* Backend health status indicator */}
        <div className="hidden md:flex items-center gap-2">
          {isBackendHealthy === null ? (
            <span className="flex items-center gap-1.5 text-[11px] text-slate-400 bg-slate-100 px-2.5 py-1 rounded-full">
              <span className="w-2 h-2 rounded-full bg-slate-400 animate-ping"></span>
              {STRINGS.header.status.checking}
            </span>
          ) : isBackendHealthy ? (
            <span className="flex items-center gap-1.5 text-[11px] text-emerald-700 bg-emerald-50 border border-emerald-200 px-2.5 py-1 rounded-full font-medium">
              <span className="w-2 h-2 rounded-full bg-emerald-500"></span>
              {STRINGS.header.status.ready}
            </span>
          ) : (
            <span className="flex items-center gap-1.5 text-[11px] text-rose-700 bg-rose-50 border border-rose-200 px-2.5 py-1 rounded-full font-medium">
              <span className="w-2 h-2 rounded-full bg-rose-500"></span>
              {STRINGS.header.status.offline}
            </span>
          )}
        </div>
      </div>
    </header>
  );
};
