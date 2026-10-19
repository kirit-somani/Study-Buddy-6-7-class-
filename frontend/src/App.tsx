import React, { useState, useEffect } from 'react';
import { Header } from './components/Header';
import { HelpMeLearnView } from './components/HelpMeLearnView';
import { ChatView } from './components/ChatView';
import { PracticeView } from './components/PracticeView';
import { TestView } from './components/TestView';
import { TeacherView } from './components/TeacherView';
import { HistoryView } from './components/HistoryView';
import { Chapter } from './types';
import { fetchChapters, fetchHealth } from './api';

export const App: React.FC = () => {
  const [activeTab, setActiveTab] = useState<'learn' | 'chat' | 'practice' | 'test' | 'teacher' | 'history'>('learn');
  const [chapters, setChapters] = useState<Chapter[]>([]);
  const [isBackendHealthy, setIsBackendHealthy] = useState<boolean | null>(null);

  // Pre-filled chapter contexts
  const [practiceContext, setPracticeContext] = useState<{ grade: string; chapter: string }>({
    grade: '6',
    chapter: 'ch01',
  });

  const [testContext, setTestContext] = useState<{ grade: string; chapter: string }>({
    grade: '6',
    chapter: 'ch01',
  });

  useEffect(() => {
    // Check backend health
    fetchHealth().then((healthy) => setIsBackendHealthy(healthy));

    // Fetch textbook chapters
    fetchChapters().then((data) => {
      setChapters(data);
      if (data.length > 0) {
        setPracticeContext({ grade: data[0].class, chapter: data[0].chapter });
        setTestContext({ grade: data[0].class, chapter: data[0].chapter });
      }
    });

    const interval = setInterval(() => {
      fetchHealth().then((healthy) => setIsBackendHealthy(healthy));
    }, 15000);

    return () => clearInterval(interval);
  }, []);

  const handleNavigateToPractice = (grade: string, chapter: string) => {
    setPracticeContext({ grade, chapter });
    setActiveTab('practice');
  };

  const handleNavigateToTest = (grade: string, chapter: string) => {
    setTestContext({ grade, chapter });
    setActiveTab('test');
  };

  const handleNavigateToTab = (tab: 'learn' | 'chat' | 'practice' | 'test' | 'teacher', grade?: string, chapter?: string) => {
    if (grade && chapter) {
      setPracticeContext({ grade, chapter });
      setTestContext({ grade, chapter });
    }
    setActiveTab(tab);
  };

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col font-sans">
      <Header
        activeTab={activeTab}
        setActiveTab={setActiveTab}
        isBackendHealthy={isBackendHealthy}
      />

      <main className="flex-1">
        {activeTab === 'learn' && (
          <HelpMeLearnView
            chapters={chapters}
            onNavigateToPractice={handleNavigateToPractice}
            onNavigateToTest={handleNavigateToTest}
            initialGrade={practiceContext.grade}
            initialChapter={practiceContext.chapter}
          />
        )}

        {activeTab === 'chat' && (
          <ChatView
            chapters={chapters}
            onNavigateToPractice={handleNavigateToPractice}
            onNavigateToLearn={(grade, chapter) => {
              if (grade && chapter) {
                setPracticeContext({ grade, chapter });
              }
              setActiveTab('learn');
            }}
          />
        )}

        {activeTab === 'practice' && (
          <PracticeView
            chapters={chapters}
            initialGrade={practiceContext.grade}
            initialChapter={practiceContext.chapter}
          />
        )}

        {activeTab === 'test' && (
          <TestView
            chapters={chapters}
            initialGrade={testContext.grade}
            initialChapter={testContext.chapter}
          />
        )}

        {activeTab === 'teacher' && <TeacherView chapters={chapters} />}

        {activeTab === 'history' && (
          <HistoryView
            chapters={chapters}
            onNavigateToTab={handleNavigateToTab}
          />
        )}
      </main>
    </div>
  );
};

export default App;
