import React, { useState, useEffect } from 'react';

export default function Navigation({ currentPage = '' }: { currentPage?: string }) {
  const [showEvaluate, setShowEvaluate] = useState(false);

  useEffect(() => {
    const hasConversed = localStorage.getItem('has_conversation') === 'true';
    setShowEvaluate(hasConversed);
  }, []);

  const linkClass = "text-gray-400 hover:text-white transition-colors";
  const activeLinkClass = "text-white font-medium";

  return (
    <nav className="max-w-7xl mx-auto px-6 py-4 flex justify-between items-center">
      <a href="/" className="text-xl font-bold text-white hover:text-red-400 transition-colors">
        YouTube Q&A
      </a>
      <div className="flex gap-6">
        <a href="/" className={currentPage === 'home' ? activeLinkClass : linkClass}>Home</a>
        <a href="/app" className={currentPage === 'app' ? activeLinkClass : linkClass}>App</a>
        {showEvaluate && currentPage !== 'evaluate' && (
          <a href="/evaluate" className={currentPage === 'evaluate' ? activeLinkClass : linkClass}>Evaluate</a>
        )}
      </div>
    </nav>
  );
}