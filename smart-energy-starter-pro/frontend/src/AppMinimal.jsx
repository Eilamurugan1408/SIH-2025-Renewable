import React, { useState } from 'react';
import MinimalLayout from './MinimalLayout';

const pageComponents = {
  Overview: () => <div>Overview content</div>,
  Recommendations: () => <div>Recommendations content</div>,
  Alerts: () => <div>Alerts content</div>,
  Leaderboard: () => <div>Leaderboard content</div>,
  Devices: () => <div>Devices content</div>,
  Settings: () => <div>Settings content</div>,
  Analytics: () => <div>Analytics content</div>,
  Exports: () => <div>Exports content</div>,
};

export default function AppMinimal() {
  const [currentPage, setPage] = useState('Overview');
  const PageComponent = pageComponents[currentPage] || (() => <div>Page not found</div>);

  return (
    <MinimalLayout currentPage={currentPage} setPage={setPage}>
      <PageComponent />
    </MinimalLayout>
  );
}
