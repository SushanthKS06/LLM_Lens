/* dashboard/src/App.tsx */
/* Main App component with routing */
/* Dependencies: react, react-router-dom */

import { Routes, Route, Navigate } from 'react-router-dom'
import { useState } from 'react'
import Sidebar from './components/Sidebar'
import MetricCards from './components/MetricCards'
import CostChart from './components/CostChart'
import LatencyChart from './components/LatencyChart'
import ClusterExplorer from './components/ClusterExplorer'
import LiveFeed from './components/LiveFeed'
import AlertsPanel from './components/AlertsPanel'
import PromptTimeline from './components/PromptTimeline'

function App() {
  const [projectId] = useState('demo-project')

  return (
    <div className="flex h-screen bg-gray-50">
      <Sidebar />
      <main className="flex-1 overflow-y-auto p-6">
        <div className="max-w-7xl mx-auto">
          <header className="mb-8">
            <h1 className="text-3xl font-bold text-gray-900">LLM Observability</h1>
            <p className="text-gray-500 mt-1">Real-time cost, latency, and quality metrics</p>
          </header>

          <Routes>
            <Route path="/" element={
              <>
                <MetricCards projectId={projectId} />
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mt-6">
                  <CostChart projectId={projectId} />
                  <LatencyChart projectId={projectId} />
                </div>
                <div className="mt-6">
                  <LiveFeed projectId={projectId} />
                </div>
              </>
            } />
            <Route path="/clusters" element={<ClusterExplorer projectId={projectId} />} />
            <Route path="/alerts" element={<AlertsPanel projectId={projectId} />} />
            <Route path="/prompts" element={<PromptTimeline projectId={projectId} />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </div>
      </main>
    </div>
  )
}

export default App
