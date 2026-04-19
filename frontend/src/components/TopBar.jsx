import { useState, useEffect } from 'react';
import { getModels, getReportDownloadUrl } from '../lib/api';

export default function TopBar({ modelId, onModelChange, coveragePct, phase, sessionId, loading, onBack, user }) {
  const [models, setModels] = useState([
    { id: 'azure-gpt5.3', name: 'GPT 5.3', provider: 'azure-openai' },
    { id: 'azure-gpt4o-mini', name: 'GPT-4o Mini', provider: 'azure-openai' },
    { id: 'azure-gpt4o', name: 'GPT-4o', provider: 'azure-openai' },
    { id: 'claude-sonnet', name: 'Claude Sonnet 4', provider: 'anthropic' },
  ]);

  useEffect(() => {
    getModels().then(data => setModels(data.models)).catch(() => {});
  }, []);

  const PHASE_LABELS = {
    intake: 'Listening', gap_analysis: 'Analyzing', targeted_qa: 'Clarifying',
    drafting: 'Nearly done', review: 'In review', complete: 'Complete',
  };

  return (
    <header className="h-14 border-b border-gray-100 px-5 flex items-center justify-between bg-white shrink-0">
      <div className="flex items-center gap-4">
        {/* Back button */}
        <button onClick={onBack} className="text-gray-400 hover:text-gray-600 transition-colors" title="Back to dashboard">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M19 12H5M12 19l-7-7 7-7"/>
          </svg>
        </button>

        <div className="flex items-center gap-2.5">
          <div className="w-7 h-7 rounded-lg bg-gradient-to-br from-violet-500 to-indigo-600 flex items-center justify-center">
            <span className="text-xs font-bold text-white">D</span>
          </div>
          <span className="text-sm font-semibold text-gray-900">Devio</span>
        </div>

        {sessionId && (
          <div className="flex items-center gap-3 pl-4 border-l border-gray-200">
            <div className="flex items-center gap-2">
              <div className="w-24 h-1.5 bg-gray-100 rounded-full overflow-hidden">
                <div className="h-full bg-gradient-to-r from-violet-400 to-indigo-500 rounded-full transition-all duration-500"
                  style={{ width: `${coveragePct}%` }} />
              </div>
              <span className="text-xs font-medium text-gray-500">{coveragePct}%</span>
            </div>
            <span className="text-[11px] px-2 py-0.5 bg-gray-100 text-gray-500 rounded-full font-medium">
              {PHASE_LABELS[phase] || phase}
            </span>
          </div>
        )}
      </div>

      <div className="flex items-center gap-3">
        {user && <span className="text-xs text-gray-400">{user.name}</span>}

        <select value={modelId} onChange={e => onModelChange(e.target.value)} disabled={loading}
          className="text-sm border border-gray-200 rounded-lg px-3 py-1.5 bg-white text-gray-700 focus:outline-none focus:ring-2 focus:ring-gray-900 disabled:opacity-50 cursor-pointer">
          {models.map(m => <option key={m.id} value={m.id}>{m.name}</option>)}
        </select>

        {sessionId && (
          <a href={getReportDownloadUrl(sessionId)} download
            className="text-sm px-3 py-1.5 rounded-lg border border-gray-200 text-gray-600 font-medium hover:bg-gray-50 transition-colors">
            .docx
          </a>
        )}
      </div>
    </header>
  );
}
