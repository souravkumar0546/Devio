import Markdown from 'react-markdown';

export default function ChatMessage({ message }) {
  const isUser = message.role === 'user';

  return (
    <div className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}>
      <div
        className={`max-w-[80%] rounded-2xl px-4 py-3 text-sm leading-relaxed
          ${isUser
            ? 'bg-gray-900 text-white rounded-br-md'
            : 'bg-gray-50 text-gray-800 rounded-bl-md border border-gray-100'
          }
          ${message.isDraft ? 'border-2 border-green-200 bg-green-50' : ''}
        `}
      >
        {!isUser && (
          <div className="flex items-center gap-1.5 mb-1.5">
            <div className="w-5 h-5 rounded-full bg-gradient-to-br from-violet-500 to-indigo-600 flex items-center justify-center">
              <span className="text-[10px] text-white font-bold">D</span>
            </div>
            <span className="text-[11px] font-semibold text-gray-500">
              {message.isDraft ? 'Draft Report' : 'Devio'}
            </span>
          </div>
        )}
        <div className="prose prose-sm prose-gray max-w-none [&>*:first-child]:mt-0 [&>*:last-child]:mb-0">
          <Markdown>{message.content}</Markdown>
        </div>
        {message.fields_updated && message.fields_updated.length > 0 && (
          <div className="mt-2 pt-2 border-t border-gray-200 flex flex-wrap gap-1">
            {message.fields_updated.map(f => (
              <span key={f} className="text-[10px] px-1.5 py-0.5 bg-green-100 text-green-700 rounded-full">
                {f.replace(/_/g, ' ')}
              </span>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
