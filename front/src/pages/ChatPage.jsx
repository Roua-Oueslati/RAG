import { useState, useEffect, useRef, useCallback } from "react";
import { askQuestion, getHistory, deleteConversation, getSessionMessages } from "../api";
import { getUsername } from "../api";
import "../css/ChatPage.css";

const SUGGESTIONS = [
  "Quel est le taux maximum pour un crédit à la consommation ?",
  "Conditions de résiliation anticipée d'un crédit ?",
  "Documents requis pour ouverture d'un compte professionnel ?",
];

// Rendu markdown basique : gras, italique, listes, sauts de ligne
function renderMarkdown(text) {
  if (!text) return "";
  const lines = text.split("\n");
  const result = [];
  let listBuffer = [];

  const flushList = () => {
    if (listBuffer.length > 0) {
      result.push(
        <ul key={`ul-${result.length}`} className="md-list">
          {listBuffer.map((item, i) => <li key={i}>{inlineFormat(item)}</li>)}
        </ul>
      );
      listBuffer = [];
    }
  };

  lines.forEach((line, i) => {
    const listMatch = line.match(/^[-*•]\s+(.+)/);
    const numMatch = line.match(/^\d+\.\s+(.+)/);
    if (listMatch || numMatch) {
      listBuffer.push(listMatch ? listMatch[1] : numMatch[1]);
    } else {
      flushList();
      if (line.trim() === "") {
        result.push(<br key={`br-${i}`} />);
      } else {
        result.push(<p key={`p-${i}`} className="md-p">{inlineFormat(line)}</p>);
      }
    }
  });
  flushList();
  return result;
}

function inlineFormat(text) {
  // Gras **text**
  const parts = text.split(/(\*\*[^*]+\*\*|\*[^*]+\*)/g);
  return parts.map((p, i) => {
    if (p.startsWith("**") && p.endsWith("**"))
      return <strong key={i}>{p.slice(2, -2)}</strong>;
    if (p.startsWith("*") && p.endsWith("*"))
      return <em key={i}>{p.slice(1, -1)}</em>;
    return p;
  });
}

// Détecte si un texte contient principalement de l'arabe
function isArabic(text) {
  if (!text) return false;
  const arabicChars = (text.match(/[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]/g) || []).length;
  const latinChars = (text.match(/[a-zA-ZÀ-ÿ]/g) || []).length;
  return arabicChars > latinChars;
}

function formatTime(date) {
  return new Date(date).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
}

function SourcesSection({ sources }) {
  const [openIdx, setOpenIdx] = useState(null);
  const unique = [...new Map(sources.map(s => [`${s.fichier}|${s.page}`, s])).values()];

  return (
    <div className="sources-row">
      <span className="sources-label">Sources :</span>
      {unique.map((s, j) => (
        <div key={j} className="src-chip-wrap">
          <button
            className={`src-chip ${openIdx === j ? "src-chip--open" : ""}`}
            onClick={() => setOpenIdx(openIdx === j ? null : j)}
            type="button"
          >
            📄 {s.fichier?.length > 24 ? s.fichier.slice(0, 24) + "…" : s.fichier} &nbsp;p.{s.page}
            <span className="src-chip-arrow">{openIdx === j ? "▲" : "▼"}</span>
          </button>
          {openIdx === j && s.extrait && (
            <div className="src-popover">
              <div className="src-popover-header">
                <span>📄 {s.fichier}</span>
                <span className="src-popover-page">Page {s.page}</span>
              </div>
              <div className="src-popover-body">
                <blockquote 
                  className={`src-extrait ${/[\u0600-\u06FF]/.test(s.extrait || s.fichier) ? '' : 'src-extrait--fr'}`} 
                  dir={/[\u0600-\u06FF]/.test(s.extrait || s.fichier) ? "rtl" : "ltr"} 
                  lang={/[\u0600-\u06FF]/.test(s.extrait || s.fichier) ? "ar" : "fr"}
                >
                  "{s.extrait}"
                </blockquote>
              </div>
            </div>
          )}
        </div>
      ))}
    </div>
  );
}


export default function ChatPage({ toast, initialConv, onConvConsumed }) {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [history, setHistory] = useState([]);
  const [recording, setRecording] = useState(false);
  const [activeConv, setActiveConv] = useState(null); // id conversation active dans la sidebar
  const [deleteConf, setDeleteConf] = useState(null); // id en confirmation suppression sidebar
  const bottomRef = useRef();
  const recognRef = useRef(null);
  const username = getUsername() || "U";
  const userInitial = username.charAt(0).toUpperCase();

  // Charger l'historique sidebar
  useEffect(() => {
    getHistory()
      .then(h => setHistory(h))
      .catch(() => { });
  }, []);

  // Pré-charger une conversation depuis HistoryPage
  useEffect(() => {
    if (initialConv) {
      setMessages([
        { type: "user", text: initialConv.question, time: new Date() },
        { type: "bot", text: initialConv.reponse, sources: initialConv.sources || [], time: new Date() },
      ]);
      setActiveConv(initialConv.id);
      onConvConsumed?.();
    }
  }, [initialConv]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  const loadHistoryItem = async (h) => {
    setActiveConv(h.id);
    try {
      const msgs = await getSessionMessages(h.id);
      const formatted = [];
      msgs.forEach(m => {
        formatted.push({ type: "user", text: m.question, time: new Date(m.date) });
        formatted.push({ type: "bot", text: m.reponse || "", sources: m.sources || [], time: new Date(m.date) });
      });
      setMessages(formatted);
    } catch {
      toast?.("Erreur chargement messages", "error");
    }
  };

  const newChat = () => {
    setMessages([]);
    setActiveConv(null);
    setInput("");
  };

  const handleDeleteSidebar = async (e, id) => {
    e.stopPropagation();
    try {
      await deleteConversation(id);
      setHistory(h => h.filter(item => item.id !== id));
      if (activeConv === id) newChat();
      setDeleteConf(null);
      toast?.("Conversation supprimée", "success");
    } catch {
      toast?.("Erreur lors de la suppression", "error");
      setDeleteConf(null);
    }
  };

  const send = async () => {
    const q = input.trim();
    if (!q || loading) return;
    setInput("");
    setLoading(true);
    const now = new Date();
    setMessages(m => [...m, { type: "user", text: q, time: now }]);

    try {
      const res = await askQuestion(q, activeConv);
      const botTime = new Date();
      setMessages(m => [...m, {
        type: "bot",
        text: res.reponse,
        sources: res.sources || [],
        convId: res.conversation_id,
        time: botTime,
      }]);
      
      const returnedSessionId = res.session_id;

      if (!activeConv && returnedSessionId) {
        setActiveConv(returnedSessionId);
        const newItem = {
          id: returnedSessionId,
          question: q,
          date: now.toISOString(),
        };
        setHistory(h => [newItem, ...h]);
      } else if (activeConv) {
         setHistory(h => {
           const idx = h.findIndex(item => item.id === activeConv);
           if (idx > -1) {
             const updated = { ...h[idx], date: now.toISOString() };
             const newH = [...h];
             newH.splice(idx, 1);
             newH.unshift(updated);
             return newH;
           }
           return h;
         });
      }
    } catch {
      setMessages(m => [...m, {
        type: "bot",
        text: "Une erreur est survenue. Veuillez réessayer.",
        sources: [],
        time: new Date(),
      }]);
      toast?.("Erreur serveur", "error");
    }
    setLoading(false);
  };

  // Chat vocal – Web Speech API
  const toggleVoice = useCallback(() => {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      toast?.("Votre navigateur ne supporte pas la saisie vocale (utilisez Chrome ou Edge)", "error");
      return;
    }

    if (recording) {
      recognRef.current?.stop();
      setRecording(false);
      return;
    }

    const recogn = new SpeechRecognition();
    recogn.lang = "fr-FR";
    recogn.interimResults = false;
    recogn.maxAlternatives = 1;
    recognRef.current = recogn;

    recogn.onresult = (event) => {
      const transcript = event.results[0][0].transcript;
      setInput(prev => prev ? prev + " " + transcript : transcript);
    };
    recogn.onerror = () => {
      toast?.("Erreur de reconnaissance vocale", "error");
    };
    recogn.onend = () => setRecording(false);

    recogn.start();
    setRecording(true);
  }, [recording, toast]);

  return (
    <div className="chat-layout">
      {/* ───── Sidebar historique ───── */}
      <div className="history-panel">
        <div className="history-hd">
          <span>Conversations</span>
          <button className="new-chat-btn" onClick={newChat} title="Nouveau chat">
            ✏️
          </button>
        </div>

        {history.length === 0 ? (
          <div className="history-empty">Aucune conversation</div>
        ) : history.map(h => (
          <div
            key={h.id}
            className={`history-item ${activeConv === h.id ? "history-item--active" : ""}`}
            onClick={() => loadHistoryItem(h)}
          >
            <div className="history-item-content">
              <div className="history-q">{h.question}</div>
              <div className="history-d">
                {h.date ? new Date(h.date).toLocaleDateString("fr-FR", { day: "2-digit", month: "short" }) : ""}
              </div>
            </div>
            {/* Bouton suppression sidebar */}
            {deleteConf === h.id ? (
              <div className="sidebar-confirm" onClick={e => e.stopPropagation()}>
                <button className="sc-yes" onClick={e => handleDeleteSidebar(e, h.id)}>✓</button>
                <button className="sc-no" onClick={e => { e.stopPropagation(); setDeleteConf(null); }}>✕</button>
              </div>
            ) : (
              <button
                className="history-delete-btn"
                title="Supprimer"
                onClick={e => { e.stopPropagation(); setDeleteConf(h.id); }}
              >
                🗑️
              </button>
            )}
          </div>
        ))}
      </div>

      {/* ───── Zone de chat ───── */}
      <div className="chat-wrap">

        {/* Header chat */}
        <div className="chat-header">
          <div className="chat-header-left">
            <div className="chat-header-icon">🏦</div>
            <div>
              <div className="chat-header-title">Assistant BCT</div>
              <div className="chat-header-sub">Circulaires de la Banque Centrale de Tunisie</div>
            </div>
          </div>
          <button className="btn btn-outline btn-sm" onClick={newChat}>
            Nouveau chat
          </button>
        </div>

        {/* Messages */}
        <div className="chat-body">
          {messages.length === 0 ? (
            <div className="chat-empty">
              <div className="chat-empty-icon">🏦</div>
              <h3>Assistant Circulaires BCT</h3>
              <p>Posez votre question sur les circulaires disponibles — sources citées automatiquement.</p>
              <div className="suggestions">
                {SUGGESTIONS.map(s => (
                  <button key={s} className="suggestion-chip" onClick={() => setInput(s)}>
                    {s.slice(0, 55)}…
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <>
              {messages.map((m, i) =>
                m.type === "user" ? (
                  <div key={i} className="msg-user">
                    <div className="msg-content">
                      <div 
                        className={`bubble-user ${isArabic(m.text) ? 'rtl-text' : ''}`}
                        dir={isArabic(m.text) ? "rtl" : "ltr"}
                        lang={isArabic(m.text) ? "ar" : "fr"}
                      >{m.text}</div>
                      {m.time && <div className="msg-time">{formatTime(m.time)}</div>}
                    </div>
                    <div className="msg-avatar user-avatar">{userInitial}</div>
                  </div>
                ) : (
                  <div key={i} className="msg-bot">
                    <div className="msg-avatar bot-avatar">🤖</div>
                    <div className="msg-content">
                      <div 
                        className={`bubble-bot ${isArabic(m.text) ? 'rtl-text' : ''}`}
                        dir={isArabic(m.text) ? "rtl" : "ltr"}
                        lang={isArabic(m.text) ? "ar" : "fr"}
                      >
                        <div className="bot-text">{renderMarkdown(m.text)}</div>
                        {m.sources?.length > 0 && (
                          <SourcesSection sources={m.sources} />
                        )}
                      </div>
                      {m.time && <div className="msg-time">{formatTime(m.time)}</div>}
                    </div>
                  </div>
                )
              )}

              {loading && (
                <div className="msg-bot">
                  <div className="msg-avatar bot-avatar">🤖</div>
                  <div className="msg-content">
                    <div className="bubble-bot">
                      <div className="typing">
                        <span /><span /><span />
                      </div>
                    </div>
                  </div>
                </div>
              )}
            </>
          )}
          <div ref={bottomRef} />
        </div>

        {/* Barre de saisie */}
        <div className="chat-bar">
          <div className="chat-input-wrap">
            <textarea
              className="chat-input"
              rows={1}
              placeholder="Posez votre question sur les circulaires BCT…"
              value={input}
              onChange={e => setInput(e.target.value)}
              onKeyDown={e => {
                if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); }
              }}
            />
            {/* Bouton microphone */}
            <button
              className={`mic-btn ${recording ? "mic-btn--active" : ""}`}
              onClick={toggleVoice}
              title={recording ? "Arrêter l'enregistrement" : "Saisie vocale"}
              type="button"
            >
              {recording ? (
                <svg viewBox="0 0 24 24" width="18" height="18" fill="currentColor">
                  <rect x="6" y="6" width="12" height="12" rx="2" />
                </svg>
              ) : (
                <svg viewBox="0 0 24 24" width="18" height="18" fill="currentColor">
                  <path d="M12 1a4 4 0 0 1 4 4v6a4 4 0 0 1-8 0V5a4 4 0 0 1 4-4zm-1.5 15.93A7.002 7.002 0 0 1 5 11H3a9 9 0 0 0 8 8.94V22h2v-2.06A9 9 0 0 0 21 11h-2a7 7 0 0 1-5.5 6.93z" />
                </svg>
              )}
            </button>
          </div>

          <button
            className="btn btn-primary send-btn"
            onClick={send}
            disabled={!input.trim() || loading}
          >
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2.5">
              <line x1="22" y1="2" x2="11" y2="13" />
              <polygon points="22 2 15 22 11 13 2 9 22 2" />
            </svg>
          </button>
        </div>
      </div>
    </div>
  );
}
