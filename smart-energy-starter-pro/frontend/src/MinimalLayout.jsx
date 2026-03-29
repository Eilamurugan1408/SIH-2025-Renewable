import React from 'react';
import './MinimalLayout.css';

const pages = [
  { name: 'Overview', icon: '🏠' },
  { name: 'Recommendations', icon: '💡' },
  { name: 'Alerts', icon: '⚠️' },
  { name: 'Leaderboard', icon: '🏆' },
  { name: 'Devices', icon: '🔌' },
  { name: 'Settings', icon: '⚙️' },
  { name: 'Analytics', icon: '📊' },
  { name: 'Exports', icon: '⬇️' },
];

export default function MinimalLayout({ children, currentPage, setPage }) {
  return (
    <div className="minimal-layout">
      <nav className="sidebar">
        {pages.map(page => (
          <button
            key={page.name}
            className={currentPage === page.name ? 'active' : ''}
            onClick={() => setPage(page.name)}
            aria-label={page.name}
          >
            <span className="icon">{page.icon}</span>
            <span className="label">{page.name}</span>
          </button>
        ))}
      </nav>
      <main className="content">
        {children}
      </main>
    </div>
  );
}
