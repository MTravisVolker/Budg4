import { useEffect, useRef, useState } from 'react';
import axios from 'axios';
import { parseApiError } from '../utils/apiError';

interface ChatMessage {
  role: 'user' | 'assistant';
  content: string;
}

const STARTER = 'What bills aren\'t listed this month that are listed in the past 6 months?';

export default function AiChat({ token: _token }: { token: string }) {
  const [open, setOpen] = useState(false);
  const [apiKey, setApiKey] = useState('');
  const [keyDraft, setKeyDraft] = useState('');
  const [showKey, setShowKey] = useState(false);
  const [editingKey, setEditingKey] = useState(true);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [allowed, setAllowed] = useState(false);
  const [consentLoaded, setConsentLoaded] = useState(false);
  const threadRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (!open) return;
    axios.get('/api/account/ai-consent/')
      .then((response) => setAllowed(Boolean(response.data.ai_chat_enabled)))
      .catch(() => setError('AI chat permission could not be loaded.'))
      .finally(() => setConsentLoaded(true));
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setOpen(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open]);

  useEffect(() => {
    if (open) inputRef.current?.focus();
  }, [open, editingKey]);

  useEffect(() => {
    const thread = threadRef.current;
    if (thread) thread.scrollTop = thread.scrollHeight;
  }, [messages, sending, open]);

  const saveKey = () => {
    const next = keyDraft.trim();
    setApiKey(next);
    setKeyDraft(next);
    setEditingKey(!next);
    setShowKey(false);
  };

  const ask = async (question: string) => {
    const content = question.trim();
    if (!_token || !content || sending) return;
    if (!allowed) {
      setError('Turn on AI chat before sending a question.');
      return;
    }
    if (!apiKey) {
      setEditingKey(true);
      setError('Add your Grok API key first. It stays in this tab until you refresh.');
      return;
    }
    const nextMessages: ChatMessage[] = [...messages, { role: 'user', content }];
    setMessages(nextMessages);
    setInput('');
    setError(null);
    setSending(true);
    try {
      const response = await axios.post('/api/ai/chat/', {
        provider: 'grok',
        api_key: apiKey,
        messages: nextMessages,
      }, {
        timeout: 130000,
      });
      setMessages([...nextMessages, { role: 'assistant', content: response.data.answer }]);
    } catch (requestError) {
      const parsed = parseApiError(requestError);
      setError(parsed.message || 'Grok could not answer just now.');
    } finally {
      setSending(false);
    }
  };

  return (
    <>
      {open && (
        <section
          className="fixed bottom-20 right-4 z-40 flex w-[min(100vw-2rem,24rem)] max-h-[min(70vh,36rem)] flex-col overflow-hidden rounded-2xl border border-base-300 bg-base-100 shadow-xl"
          aria-label="Budget chat"
        >
          <header className="flex items-start justify-between gap-3 border-b border-base-300 px-4 py-3">
            <div>
              <h2 className="font-bold">Ask Budg</h2>
              <p className="text-xs opacity-70">Grok answers from your budget. The key stays in this tab until you refresh, and your bills are sent to xAI to answer.</p>
            </div>
            <button type="button" className="btn btn-sm btn-ghost btn-circle" onClick={() => setOpen(false)} aria-label="Close chat">✕</button>
          </header>
          <div className="border-b border-base-300 px-4 py-2 text-sm">
            {consentLoaded && !allowed && (
              <div className="flex flex-col gap-2">
                <p>AI chat sends the question and the budget records needed to answer it to xAI. Budg does not store your Grok key.</p>
                <button
                  type="button"
                  className="btn btn-sm btn-primary"
                  onClick={() => {
                    axios.post('/api/account/ai-consent/', { enabled: true })
                      .then(() => setAllowed(true))
                      .catch(() => setError('AI chat could not be turned on.'));
                  }}
                >
                  Turn on AI chat
                </button>
              </div>
            )}
            {allowed && editingKey ? (
              <form className="flex flex-col gap-2" onSubmit={event => { event.preventDefault(); saveKey(); }}>
                <label className="font-medium" htmlFor="grok-api-key">Grok API key</label>
                <div className="flex gap-2">
                  <input
                    id="grok-api-key"
                    className="input input-bordered input-sm w-full"
                    type={showKey ? 'text' : 'password'}
                    value={keyDraft}
                    autoComplete="off"
                    onChange={event => setKeyDraft(event.target.value)}
                  />
                  <button type="button" className="btn btn-sm btn-ghost" onClick={() => setShowKey(current => !current)}>
                    {showKey ? 'Hide' : 'Show'}
                  </button>
                </div>
                <div className="flex gap-2">
                  <button type="submit" className="btn btn-sm btn-primary">Save key</button>
                  {apiKey && (
                    <button type="button" className="btn btn-sm btn-ghost" onClick={() => { setKeyDraft(apiKey); setEditingKey(false); }}>Cancel</button>
                  )}
                </div>
              </form>
            ) : allowed ? (
              <div className="flex items-center justify-between gap-2">
                <span>Grok key saved for this tab</span>
                <button type="button" className="btn btn-xs btn-ghost" onClick={() => setEditingKey(true)}>Change</button>
              </div>
            ) : null}
          </div>
          <div ref={threadRef} className="flex min-h-40 flex-1 flex-col gap-3 overflow-y-auto px-4 py-3">
            {messages.length === 0 && (
              <button
                type="button"
                className="rounded-lg bg-base-200 px-3 py-2 text-left text-sm"
                onClick={() => ask(STARTER)}
              >
                {STARTER}
              </button>
            )}
            {messages.map((message, index) => (
              <p
                key={`${message.role}-${index}`}
                className={`whitespace-pre-wrap rounded-lg px-3 py-2 text-sm ${message.role === 'user' ? 'self-end bg-primary text-primary-content' : 'self-start bg-base-200'}`}
              >
                {message.content}
              </p>
            ))}
            {sending && <p className="text-sm opacity-70">Looking through your budget...</p>}
            {error && <p className="text-sm text-error">{error}</p>}
          </div>
          <form
            className="flex items-end gap-2 border-t border-base-300 p-3"
            onSubmit={event => { event.preventDefault(); void ask(input); }}
          >
            <textarea
              ref={inputRef}
              className="textarea textarea-bordered min-h-12 flex-1"
              rows={2}
              value={input}
              placeholder="Ask about your bills and balances"
              aria-label="Message"
              disabled={sending}
              onChange={event => setInput(event.target.value)}
              onKeyDown={event => {
                if (event.key === 'Enter' && !event.shiftKey) {
                  event.preventDefault();
                  void ask(input);
                }
              }}
            />
            <button type="submit" className="btn btn-primary" disabled={sending || !input.trim()}>Send</button>
          </form>
        </section>
      )}
      <button
        type="button"
        className="btn btn-primary btn-circle fixed bottom-4 right-4 z-40 h-14 w-14 shadow-lg"
        aria-label={open ? 'Close budget chat' : 'Ask about your budget'}
        aria-expanded={open}
        onClick={() => setOpen(current => !current)}
      >
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-7 w-7" aria-hidden="true">
          <path strokeLinecap="round" strokeLinejoin="round" d="M7 8h10M7 12h6" />
          <path strokeLinecap="round" strokeLinejoin="round" d="M6 18.5 4 21V6.5A2.5 2.5 0 0 1 6.5 4h11A2.5 2.5 0 0 1 20 6.5v8A2.5 2.5 0 0 1 17.5 17H8z" />
        </svg>
      </button>
    </>
  );
}
