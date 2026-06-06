import React, { useState, useEffect, useRef } from 'react';
import { 
  Send, 
  User, 
  Bot, 
  Trash2, 
  PlusCircle, 
  Search, 
  RefreshCcw, 
  RotateCcw,
  MessageSquare,
  Sparkles,
  LayoutGrid,
  MousePointer2
} from 'lucide-react';

const App = () => {

  const EC2_PUBLIC_IP = "52.0.92.55"; 
  const AGENT_NODE_PORT = "30141"; 
  const API_URL = `http://${EC2_PUBLIC_IP}:${AGENT_NODE_PORT}/agent/query`;

  const [messages, setMessages] = useState([
    { 
      role: 'bot', 
      text: "Hello! I am your AI Survey Assistant. How can I help you manage your student surveys today?" 
    }
  ]);
  const [input, setInput] = useState('');
  const [isTyping, setIsTyping] = useState(false);
  const [sessionId] = useState(`sess_${Math.random().toString(36).substring(2, 10)}`);
  const [logs, setLogs] = useState([
    { id: 1, time: '05:46:09 PM', text: 'Request Processed' },
    { id: 2, time: '05:45:00 PM', text: 'Request Processed' },
    { id: 3, time: '05:13:50 PM', text: 'Data Captured' }
  ]);
  const chatEndRef = useRef(null);

  const scrollToBottom = () => {
    setTimeout(() => {
      chatEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
    }, 100);
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, isTyping]);

  const handleSend = async (overrideText) => {
    const userText = overrideText || input;
    if (!userText.trim()) return;

    setInput('');
    setMessages(prev => [...prev, { role: 'user', text: userText }]);
    setIsTyping(true);

    try {
      const response = await fetch(API_URL, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: userText, session_id: sessionId })
      });
      
      if (!response.ok) throw new Error("Network response was not ok");

      const data = await response.json();
      setMessages(prev => [...prev, { role: 'bot', text: data.response }]);
      
      setLogs(prev => [
        { id: Date.now(), time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }), text: 'Request Processed' },
        ...prev
      ].slice(0, 5));

    } catch (err) {
      setMessages(prev => [...prev, { 
        role: 'bot', 
        text: `Error: Connection failed. Verify Agent is on NodePort and port is open in AWS SG. (Target: ${API_URL})` 
      }]);
    } finally {
      setIsTyping(false);
    }
  };

  const handleReset = () => {
    setMessages([{ role: 'bot', text: "Hello! I am your AI Survey Assistant. How can I help you manage your student surveys today?" }]);
    setLogs(prev => [{ id: Date.now(), time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }), text: 'Chat Reset' }, ...prev].slice(0, 5));
  };

  const renderMessageText = (text) => {
    if (!text) return null;
    let formattedText = text
      .replace(/\n/g, '<br />')
      .replace(/\*\*(.*?)\*\*/g, '<b>$1</b>');
    
    return <div dangerouslySetInnerHTML={{ __html: formattedText }} />;
  };

  return (
    <div className="flex h-screen bg-[#f8faff] text-slate-900 font-sans overflow-hidden">
      <aside className="hidden md:flex flex-col w-[320px] bg-white border-r border-slate-100 p-8 shadow-sm overflow-y-auto">
        <header className="flex items-center gap-3 mb-10">
          <div className="bg-[#4f46e5] p-2 rounded-xl text-white shadow-lg">
            <Bot size={24} />
          </div>
          <h1 className="text-xl font-bold text-[#2d3fe0] tracking-tight">AI Survey Assistant</h1>
        </header>

        <section className="mb-10">
          <h2 className="text-[11px] font-black text-slate-400 uppercase tracking-[0.2em] mb-5">What you can do:</h2>
          <div className="space-y-5">
            {[
              { icon: <PlusCircle size={20} />, label: "Create a new survey" },
              { icon: <Search size={20} />, label: "Search surveys" },
              { icon: <RefreshCcw size={20} />, label: "Update records" },
              { icon: <Trash2 size={20} />, label: "Delete records" }
            ].map((item, i) => (
              <div key={i} className="flex items-center gap-4 text-[14px] font-semibold text-slate-600">
                <span className="text-[#6366f1]">{item.icon}</span>
                {item.label}
              </div>
            ))}
          </div>
        </section>

        <section className="bg-amber-50 rounded-[20px] p-6 mb-10 border border-amber-100/50">
          <h2 className="text-[10px] font-black text-amber-900 uppercase tracking-[0.2em] mb-3">To Create a Survey:</h2>
          <p className="text-[13px] text-amber-800 leading-relaxed italic font-medium">
            Include Full Name, Address, Phone, Email, Date, Interests, and Likelihood.
          </p>
        </section>

        <section className="mb-10">
          <h2 className="text-[11px] font-black text-slate-400 uppercase tracking-[0.2em] mb-5 text-center">Example Prompts</h2>
          <div className="space-y-3">
            {[
              "Create survey for John Doe...",
              "Show surveys with dorms...",
              "Delete Mary's survey..."
            ].map((p, i) => (
              <button 
                key={i} 
                onClick={() => handleSend(p.replace('...', ''))}
                className="w-full text-left px-5 py-3.5 text-[13px] font-bold text-slate-500 border border-slate-200 rounded-full hover:bg-slate-50 transition-all active:scale-95 shadow-sm"
              >
                "{p}"
              </button>
            ))}
          </div>
        </section>

        <button 
          onClick={handleReset}
          className="w-full py-3.5 px-4 bg-white border border-slate-200 text-slate-400 rounded-2xl text-[11px] font-bold uppercase tracking-widest hover:bg-slate-50 hover:text-slate-600 transition-all mb-10 flex items-center justify-center gap-2"
        >
          <RotateCcw size={14} /> Reset Current Chat
        </button>

        <div className="mt-auto pt-6 border-t border-slate-50">
          <h2 className="text-[9px] font-black text-slate-300 uppercase tracking-[0.2em] mb-4 flex items-center gap-2">
            <span className="w-1.5 h-1.5 bg-slate-200 rounded-full"></span> Recent AI Actions
          </h2>
          <div className="space-y-3">
            {logs.map(log => (
              <div key={log.id} className="flex gap-3 items-center">
                <span className="text-[10px] font-mono text-indigo-400 font-bold bg-indigo-50 px-1.5 py-0.5 rounded">{log.time}</span>
                <span className="text-[11px] text-slate-500 font-medium">{log.text}</span>
              </div>
            ))}
          </div>
        </div>
      </aside>

      <main className="flex-1 flex flex-col relative bg-[#fcfdfe]">
        <div className="absolute right-6 top-1/2 -translate-y-1/2 flex flex-col gap-4 z-30">
          <div className="flex flex-col bg-slate-900 p-2 rounded-2xl shadow-2xl gap-3">
            <button className="p-3 text-white hover:bg-white/10 rounded-xl transition-colors"><LayoutGrid size={20} /></button>
            <button className="p-3 text-white hover:bg-white/10 rounded-xl transition-colors"><Sparkles size={20} /></button>
            <button className="p-3 text-white hover:bg-white/10 rounded-xl rotate-45 transition-colors"><MousePointer2 size={20} /></button>
          </div>
        </div>

        <div className="absolute top-6 right-10 z-20">
          <span className="flex items-center gap-2 text-[10px] font-black uppercase bg-white/80 backdrop-blur px-4 py-2 rounded-full border border-slate-100 shadow-sm text-slate-400 tracking-[0.15em]">
            <div className="w-1.5 h-1.5 bg-green-500 rounded-full animate-pulse" /> Agent Online
          </span>
        </div>

        <div className="flex-1 overflow-y-auto scroll-smooth">
          <div className="max-w-4xl mx-auto p-6 md:p-12 pt-20 space-y-8">
            {messages.map((m, i) => (
              <div key={i} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'} animate-in fade-in slide-in-from-bottom-2 duration-500`}>
                <div className={`flex gap-4 max-w-[85%] ${m.role === 'user' ? 'flex-row-reverse' : ''}`}>
                  <div className={`w-9 h-9 rounded-xl flex items-center justify-center shrink-0 shadow-sm border ${
                    m.role === 'user' ? 'bg-[#4f46e5] text-white' : 'bg-white text-indigo-600 border-slate-100'
                  }`}>
                    {m.role === 'user' ? <User size={18} /> : <Bot size={18} />}
                  </div>
                  <div className={`p-5 rounded-[22px] text-[15px] leading-relaxed tracking-tight whitespace-pre-wrap ${
                    m.role === 'user' 
                    ? 'bg-[#4f46e5] text-white rounded-tr-none shadow-indigo-100 shadow-lg' 
                    : 'bg-white text-slate-700 rounded-tl-none border border-slate-100 shadow-sm'
                  }`}>
                    {m.role === 'bot' ? renderMessageText(m.text) : m.text}
                  </div>
                </div>
              </div>
            ))}
            {isTyping && (
              <div className="flex gap-4 items-center animate-pulse">
                <div className="w-9 h-9 rounded-xl bg-white border border-slate-100 flex items-center justify-center text-indigo-400 shadow-sm"><Bot size={18} /></div>
                <div className="flex gap-1.5">
                  <div className="w-1.5 h-1.5 bg-indigo-300 rounded-full animate-bounce"></div>
                  <div className="w-1.5 h-1.5 bg-indigo-300 rounded-full animate-bounce [animation-delay:0.2s]"></div>
                  <div className="w-1.5 h-1.5 bg-indigo-300 rounded-full animate-bounce [animation-delay:0.4s]"></div>
                </div>
              </div>
            )}
            <div ref={chatEndRef} className="h-10" />
          </div>
        </div>

        <div className="p-8 bg-white/50 backdrop-blur-sm border-t border-slate-100">
          <div className="max-w-4xl mx-auto relative group">
            <div className="relative flex items-end bg-white border border-slate-200 rounded-[28px] shadow-2xl p-2 pr-4 focus-within:border-indigo-400 transition-all">
              <div className="pb-5 pl-5 text-slate-300">
                <MessageSquare size={20} />
              </div>
              <textarea
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    handleSend();
                  }
                }}
                placeholder="Ask the assistant (e.g., 'Show surveys where students liked dorms')..."
                className="flex-1 px-4 py-5 bg-transparent border-none focus:ring-0 text-[15px] font-medium placeholder:text-slate-400 resize-none max-h-40 overflow-y-auto scrollbar-hide"
                rows={Math.min(input.split('\n').length, 4)}
              />
              <div className="pb-2">
                <button
                  onClick={() => handleSend()}
                  disabled={isTyping || !input.trim()}
                  className="bg-[#4f46e5] text-white p-4 rounded-full hover:bg-indigo-700 disabled:opacity-30 transition-all shadow-lg shadow-indigo-200 flex items-center justify-center active:scale-95"
                >
                  <Send size={22} />
                </button>
              </div>
            </div>
            <p className="text-[9px] text-center text-slate-400 font-bold uppercase tracking-[0.2em] mt-5">
              LLM Orchestration via LangGraph • CRUD Tools via FastMCP
            </p>
          </div>
        </div>
      </main>
    </div>
  );
};

export default App;