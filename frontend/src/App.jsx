import { useState, useEffect } from 'react';
import LoginPage from './components/LoginPage';
import Dashboard from './components/Dashboard';
import ChatWindow from './components/ChatWindow';
import TemplatePanel from './components/TemplatePanel';
import TopBar from './components/TopBar';
import { useChat } from './hooks/useChat';
import { login as apiLogin, getToken, clearToken } from './lib/api';

function App() {
  const [user, setUser] = useState(null);
  const [view, setView] = useState('dashboard'); // 'dashboard' | 'chat'

  const chat = useChat();

  // Check if already logged in
  useEffect(() => {
    const token = getToken();
    const savedUser = localStorage.getItem('devio_user');
    if (token && savedUser) {
      try {
        setUser(JSON.parse(savedUser));
      } catch {
        clearToken();
      }
    }
  }, []);

  const handleLogin = async (name, empId, dept) => {
    const data = await apiLogin(name, empId, dept);
    setUser(data.user);
    localStorage.setItem('devio_user', JSON.stringify(data.user));
  };

  const handleLogout = () => {
    clearToken();
    localStorage.removeItem('devio_user');
    setUser(null);
    setView('dashboard');
  };

  const handleNewSession = () => {
    chat.reset();
    setView('chat');
  };

  const handleOpenSession = (sessionId) => {
    chat.loadSession(sessionId);
    setView('chat');
  };

  const handleBackToDashboard = () => {
    setView('dashboard');
  };

  // Not logged in → Login page
  if (!user) {
    return <LoginPage onLogin={handleLogin} />;
  }

  // Dashboard view
  if (view === 'dashboard') {
    return (
      <Dashboard
        user={user}
        onNewSession={handleNewSession}
        onOpenSession={handleOpenSession}
        onLogout={handleLogout}
      />
    );
  }

  // Chat + Template view
  return (
    <div className="flex flex-col h-screen bg-white">
      <TopBar
        modelId={chat.modelId}
        onModelChange={chat.changeModel}
        coveragePct={chat.coveragePct}
        phase={chat.phase}
        sessionId={chat.sessionId}
        loading={chat.loading}
        onBack={handleBackToDashboard}
        user={user}
      />

      {chat.error && (
        <div className="px-6 py-2 bg-red-50 border-b border-red-200 text-red-700 text-sm flex justify-between items-center">
          <span>{chat.error}</span>
          <button onClick={chat.clearError} className="text-red-400 hover:text-red-600 ml-4">dismiss</button>
        </div>
      )}

      <div className="flex flex-1 min-h-0">
        <div className="w-1/2 flex flex-col min-w-0 border-r border-gray-200">
          <ChatWindow
            messages={chat.messages}
            onSend={(text, files) => chat.send(text, files)}
            loading={chat.loading}
          />
        </div>
        <div className="w-1/2 flex flex-col min-h-0 bg-gray-50">
          <TemplatePanel
            fields={chat.fields}
            coverage={chat.coverage}
            sessionId={chat.sessionId}
            onFieldChange={chat.updateField}
          />
        </div>
      </div>
    </div>
  );
}

export default App;
