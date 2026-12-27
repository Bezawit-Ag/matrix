import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { DashboardLayout } from './components/layout/DashboardLayout';
import { RepositoryProvider } from './context/RepositoryContext';
import { MetricsPage } from './pages/MetricsPage';
import { OoDesignPage } from './pages/OoDesignPage';
import { OverviewPage } from './pages/OverviewPage';
import { RawDataPage } from './pages/RawDataPage';
import { ReportsPage } from './pages/ReportsPage';
import { RepositoryConfigPage } from './pages/RepositoryConfigPage';
import { ToolsPage } from './pages/ToolsPage';
import { VersionComparisonPage } from './pages/VersionComparisonPage';

export function App() {
  return (
    <RepositoryProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<DashboardLayout />}>
            <Route path="/" element={<OverviewPage />} />
            <Route path="/oo" element={<OoDesignPage />} />
            <Route path="/raw" element={<RawDataPage />} />
            <Route path="/repositories" element={<RepositoryConfigPage />} />
            <Route
              path="/metrics"
              element={<Navigate to="/metrics/complexity" replace />}
            />
            <Route path="/metrics/oo" element={<OoDesignPage />} />
            <Route path="/metrics/:category" element={<MetricsPage />} />
            <Route path="/comparison" element={<VersionComparisonPage />} />
            <Route path="/tools" element={<ToolsPage />} />
            <Route path="/reports" element={<ReportsPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </RepositoryProvider>
  );
}

export default App;
