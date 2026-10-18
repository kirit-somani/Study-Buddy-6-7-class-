import React, { useState, useEffect } from 'react';
import { Header } from './components/Header';
import { ChatView } from './components/ChatView';
import { PracticeView } from './components/PracticeView';
import { TestView } from './components/TestView';
import { TeacherView } from './components/TeacherView';
import { Chapter } from './types';
import { fetchChapters, fetchHealth } from './api';

export const App: React.FC = () => {
  const [activeTab, setActiveTab] = useState<'chat' | 'practice' | 'test' | 'teacher'>('chat');
  const [chapters, setChapters] = useState<Chapter[]>([]);
  const [isBackendHealthy, setIsBackendHealthy] = useState<boolean | null>(null);

  // Navigate to practice with pre-filled chapter
  const [practiceContext, setPracticeContext] = useState<{ grade: string; chapter: string }>({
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

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col font-sans">
      <Header
        activeTab={activeTab}
        setActiveTab={setActiveTab}
        isBackendHealthy={isBackendHealthy}
      />

      <main className="flex-1">
        {activeTab === 'chat' && (
          <ChatView
            chapters={chapters}
            onNavigateToPractice={handleNavigateToPractice}
          />
        )}

        {activeTab === 'practice' && (
          <PracticeView
            chapters={chapters}
            initialGrade={practiceContext.grade}
            initialChapter={practiceContext.chapter}
          />
        )}

        {activeTab === 'test' && <TestView chapters={chapters} />}

        {activeTab === 'teacher' && <TeacherView chapters={chapters} />}
      </main>
    </div>
  );
};

export default App;
