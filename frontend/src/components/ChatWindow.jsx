import { useRef, useEffect } from 'react';
import ChatMessage from './ChatMessage';
import ChatInput from './ChatInput';

export default function ChatWindow({ messages, onSend, loading }) {
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  return (
    <div className="flex-1 flex flex-col h-full">
      {/* Messages area */}
      <div className="flex-1 overflow-y-auto">
        {messages.length === 0 ? (
          <div className="h-full flex items-center justify-center">
            <div className="text-center max-w-lg px-8">
              <div className="w-14 h-14 rounded-2xl bg-gradient-to-br from-violet-500 to-indigo-600 flex items-center justify-center mx-auto mb-5">
                <span className="text-2xl font-bold text-white">D</span>
              </div>
              <h2 className="text-xl font-semibold text-gray-900 mb-2">
                Describe the deviation
              </h2>
              <p className="text-sm text-gray-500 leading-relaxed mb-6">
                Tell me what happened - freely, in your own words. Include dates, equipment, people,
                what went wrong, what you did immediately. I'll extract everything I can into the
                investigation template and only ask for what's missing.
              </p>
              <div className="flex flex-wrap gap-2 justify-center">
                {[
                  'CIP conductivity excursion on bioreactor',
                  'Temperature deviation in cold room',
                  'EDMS system downtime incident',
                  'Equipment calibration failure',
                ].map(hint => (
                  <button
                    key={hint}
                    onClick={() => onSend(hint, [])}
                    className="text-xs px-3 py-1.5 rounded-full border border-gray-200 text-gray-500
                      hover:bg-gray-50 hover:text-gray-700 transition-colors"
                  >
                    {hint}
                  </button>
                ))}
              </div>
            </div>
          </div>
        ) : (
          <div className="flex flex-col gap-4 p-6">
            {messages.map(msg => (
              <ChatMessage key={msg.id} message={msg} />
            ))}
            {loading && (
              <div className="flex justify-start">
                <div className="bg-gray-50 rounded-2xl rounded-bl-md px-4 py-3 border border-gray-100">
                  <div className="flex items-center gap-2">
                    <div className="w-5 h-5 rounded-full bg-gradient-to-br from-violet-500 to-indigo-600 flex items-center justify-center">
                      <span className="text-[10px] text-white font-bold">D</span>
                    </div>
                    <span className="text-xs text-gray-400">Analyzing & extracting...</span>
                    <div className="flex gap-1 ml-1">
                      <div className="w-1 h-1 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: '0ms' }} />
                      <div className="w-1 h-1 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: '150ms' }} />
                      <div className="w-1 h-1 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: '300ms' }} />
                    </div>
                  </div>
                </div>
              </div>
            )}
            <div ref={bottomRef} />
          </div>
        )}
      </div>

      {/* Input - always enabled */}
      <ChatInput
        onSend={onSend}
        disabled={loading}
        placeholder={
          messages.length === 0
            ? 'Tell me about the deviation - what happened, when, where...'
            : 'Add more details or answer the questions above...'
        }
      />
    </div>
  );
}
