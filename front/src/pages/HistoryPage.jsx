import { useState, useEffect } from "react";
import { getHistory, sendFeedback, deleteConversation } from "../api";
import "../css/HistoryPage.css";

// Déduplique les sources par (fichier, page)
function dedupSources(sources) {
  if (!sources?.length) return [];
  return [...new Map(sources.map(s => [`${s.fichier}|${s.page}`, s])).values()];
}

export default function HistoryPage({ toast, setPage, setInitialConv }) {
  const [convs, setConvs] = useState([]);
  const [open, setOpen] = useState(null);
  const [loading, setLoading] = useState(true);
  const [confirmDelete, setConfirmDelete] = useState(null); // id en attente de confirmation

  useEffect(() => {
    getHistory()
      .then(setConvs)
      .finally(() => setLoading(false));
  }, []);

  const handleFeedback = async (id, fb) => {
    try {
      await sendFeedback(id, fb);
      setConvs(cs => cs.map(c => c.id === id ? { ...c, feedback: fb } : c));
    } catch { toast?.("Erreur lors du feedback", "error"); }
  };

  const handleDelete = async (id) => {
    try {
      await deleteConversation(id);
      setConvs(cs => cs.filter(c => c.id !== id));
      if (open === id) setOpen(null);
      setConfirmDelete(null);
      toast?.("Conversation supprimée", "success");
    } catch {
      toast?.("Erreur lors de la suppression", "error");
      setConfirmDelete(null);
    }
  };

  const openInChat = (c) => {
    setInitialConv(c);
    setPage("chat");
  };

  const formatDate = (raw) => {
    if (!raw) return "";
    try {
      return new Date(raw).toLocaleString("fr-FR", {
        day: "2-digit", month: "short", year: "numeric",
        hour: "2-digit", minute: "2-digit",
      });
    } catch { return raw; }
  };

  if (loading) return (
    <div className="page-body">
      <div className="loading-text">
        <span className="loading-dot" /><span className="loading-dot" /><span className="loading-dot" />
        Chargement de l'historique…
      </div>
    </div>
  );

  return (
    <div className="page-body">
      <div className="card">
        {/* Header */}
        <div className="card-header">
          <div className="history-header-left">
            <span className="history-icon">🕐</span>
            <span className="card-title">Historique des conversations</span>
            <span className="conv-count-badge">{convs.length}</span>
          </div>
        </div>

        {convs.length === 0 ? (
          <div className="history-empty-state">
            <div className="empty-icon">💬</div>
            <p>Aucune conversation pour le moment.</p>
            <button className="btn btn-primary btn-sm" onClick={() => setPage("chat")}>
              Démarrer une conversation
            </button>
          </div>
        ) : convs.map(c => (
          <div key={c.id} className={`conv-block ${open === c.id ? "conv-block--open" : ""}`}>

            {/* En-tête cliquable */}
            <div className="conv-header" onClick={() => setOpen(open === c.id ? null : c.id)}>
              <div className="conv-header-left">
                <div className="conv-num-badge">Q</div>
                <div>
                  <div className="conv-question">{c.question}</div>
                  <div className="conv-meta">
                    <span>🕐 {formatDate(c.date)}</span>
                    <span className="meta-sep">·</span>
                    <span>📄 {dedupSources(c.sources).length} source(s)</span>
                    {c.feedback && (
                      <span className={`feedback-tag ${c.feedback}`}>
                        {c.feedback === "positive" ? "👍 Utile" : "👎 Non utile"}
                      </span>
                    )}
                  </div>
                </div>
              </div>
              <div className="conv-header-right">
                {/* Bouton supprimer */}
                {confirmDelete === c.id ? (
                  <div className="confirm-delete-inline" onClick={e => e.stopPropagation()}>
                    <span className="confirm-text">Supprimer ?</span>
                    <button
                      className="btn-confirm-yes"
                      onClick={() => handleDelete(c.id)}
                    >✓ Oui</button>
                    <button
                      className="btn-confirm-no"
                      onClick={() => setConfirmDelete(null)}
                    >✕ Non</button>
                  </div>
                ) : (
                  <button
                    className="conv-delete-btn"
                    title="Supprimer cette conversation"
                    onClick={e => { e.stopPropagation(); setConfirmDelete(c.id); }}
                  >
                    🗑️
                  </button>
                )}
                <span className="conv-toggle">{open === c.id ? "▲" : "▼"}</span>
              </div>
            </div>

            {/* Corps dépliable */}
            {open === c.id && (
              <div className="conv-body">
                {/* Réponse bot */}
                <div className="conv-reponse-wrap">
                  <div className="conv-bot-avatar">🤖</div>
                  <div className="conv-reponse">{c.reponse}</div>
                </div>

                {/* Sources dédupliquées */}
                {dedupSources(c.sources).length > 0 && (
                  <div className="sources-row">
                    {dedupSources(c.sources).map((s, j) => (
                      <span key={j} className="src-chip">📄 {s.fichier} p.{s.page}</span>
                    ))}
                  </div>
                )}

                {/* Actions */}
                <div className="history-actions">
                  {!c.feedback && (
                    <div className="feedback-row">
                      <span className="feedback-label">Cette réponse était-elle utile ?</span>
                      <button className="fb-btn" onClick={() => handleFeedback(c.id, "positive")}>👍</button>
                      <button className="fb-btn" onClick={() => handleFeedback(c.id, "negative")}>👎</button>
                    </div>
                  )}
                  <button
                    className="btn btn-outline btn-sm open-chat-btn"
                    onClick={() => openInChat(c)}
                  >
                    💬 Continuer dans le chat
                  </button>
                </div>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
