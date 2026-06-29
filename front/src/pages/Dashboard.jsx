import { useState, useEffect } from "react";
import { getDocuments, getStats } from "../api";
import "../css/Dashboard.css";

function StatCard({ icon, label, value, note, noteColor, accent }) {
  return (
    <div className={`stat-card ${accent ? "stat-card--" + accent : ""}`}>
      <div className="stat-icon">{icon}</div>
      <div className="stat-label">{label}</div>
      <div className="stat-val">{value}</div>
      {note && <div className="stat-note" style={{ color: noteColor }}>{note}</div>}
    </div>
  );
}

function formatDate(raw) {
  if (!raw) return "—";
  try {
    return new Date(raw).toLocaleString("fr-FR", {
      day: "2-digit", month: "short", year: "numeric",
      hour: "2-digit", minute: "2-digit",
    });
  } catch { return raw; }
}

export default function Dashboard({ toast }) {
  const [docs,   setDocs]   = useState([]);
  const [stats,  setStats]  = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([getDocuments(), getStats()])
      .then(([d, s]) => { setDocs(d); setStats(s); })
      .catch(() => toast("Erreur chargement dashboard", "error"))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return (
    <div className="page-body loading-text">
      <span className="ld" /><span className="ld" /><span className="ld" />
      Chargement du tableau de bord…
    </div>
  );

  const indexed   = docs.filter(d => d.statut === "indexed").length;
  const errors    = docs.filter(d => d.statut === "error").length;
  const userStats = stats?.user_stats || [];

  return (
    <div className="page-body">

      {/* ── KPI Cards ── */}
      <div className="stats-grid">
        <StatCard
          icon="📄"
          label="Circulaires indexées"
          value={indexed}
          note={`${docs.length} au total`}
          noteColor="var(--green)"
        />
        <StatCard
          icon="💬"
          label="Conversations totales"
          value={stats?.conversations ?? "—"}
          note="Tous les utilisateurs"
          noteColor="var(--bct-navy-light)"
        />
        <StatCard
          icon="👥"
          label="Utilisateurs"
          value={stats?.users ?? "—"}
          note="Comptes actifs"
          noteColor="var(--bct-gold)"
        />
        <StatCard
          icon="⚠️"
          label="Erreurs d'indexation"
          value={errors}
          note={errors > 0 ? "Documents en erreur" : "Aucune erreur"}
          noteColor={errors > 0 ? "var(--red)" : "var(--green)"}
        />
      </div>

      <div className="grid-2">
        {/* ── Circulaires récentes ── */}
        <div className="card">
          <div className="card-header">
            <span className="card-title">📋 Circulaires récentes</span>
            <span className="badge b-navy">{docs.length} total</span>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Fichier</th><th>Catégorie</th><th>Statut</th></tr>
              </thead>
              <tbody>
                {docs.slice(0, 6).map(d => (
                  <tr key={d.id}>
                    <td className="doc-name">{d.nom?.length > 30 ? d.nom.slice(0, 30) + "…" : d.nom}</td>
                    <td><span className="badge b-navy">{d.categorie}</span></td>
                    <td>
                      <span className={`badge ${d.statut === "indexed" ? "b-green" : d.statut === "error" ? "b-red" : "b-amber"}`}>
                        <span className="b-dot" />{d.statut}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* ── Activité récente (top 5) ── */}
        <div className="card">
          <div className="card-header">
            <span className="card-title">🏆 Top utilisateurs actifs</span>
          </div>
          {userStats.length === 0 ? (
            <div className="empty-state">Aucun utilisateur pour le moment.</div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr><th>Utilisateur</th><th>Questions</th><th>👍</th><th>👎</th></tr>
                </thead>
                <tbody>
                  {[...userStats]
                    .sort((a, b) => b.nb_convs - a.nb_convs)
                    .slice(0, 5)
                    .map(u => (
                      <tr key={u.id}>
                        <td>
                          <div className="user-cell">
                            <div className="user-mini-avatar">
                              {u.username.charAt(0).toUpperCase()}
                            </div>
                            <span className="user-cell-name">{u.username}</span>
                          </div>
                        </td>
                        <td><strong>{u.nb_convs}</strong></td>
                        <td><span className="fb-pos">{u.nb_positive}</span></td>
                        <td><span className="fb-neg">{u.nb_negative}</span></td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      {/* ── Tableau complet des utilisateurs ── */}
      <div className="card" style={{ marginTop: 24 }}>
        <div className="card-header">
          <span className="card-title">👥 Statistiques par utilisateur</span>
          <span className="badge b-navy">{userStats.length} utilisateur(s)</span>
        </div>

        {userStats.length === 0 ? (
          <div className="empty-state">Aucun utilisateur pour le moment.</div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Utilisateur</th>
                  <th>Email</th>
                  <th>Statut</th>
                  <th>Questions posées</th>
                  <th>Feedback 👍</th>
                  <th>Feedback 👎</th>
                  <th>Dernière activité</th>
                </tr>
              </thead>
              <tbody>
                {userStats.map(u => (
                  <tr key={u.id}>
                    <td>
                      <div className="user-cell">
                        <div className="user-mini-avatar">
                          {u.username.charAt(0).toUpperCase()}
                        </div>
                        <div>
                          <div className="user-cell-name">{u.username}</div>
                        </div>
                      </div>
                    </td>
                    <td style={{ color: "var(--text-sub)", fontSize: 12.5 }}>{u.email}</td>
                    <td>
                      <span className={`badge ${u.is_active ? "b-green" : "b-red"}`}>
                        <span className="b-dot" />
                        {u.is_active ? "Actif" : "Inactif"}
                      </span>
                    </td>
                    <td>
                      <div className="conv-count-cell">
                        <div
                          className="conv-bar"
                          style={{
                            width: `${Math.min(100, (u.nb_convs / Math.max(...userStats.map(x => x.nb_convs), 1)) * 100)}%`
                          }}
                        />
                        <span>{u.nb_convs}</span>
                      </div>
                    </td>
                    <td><span className="fb-pos">{u.nb_positive}</span></td>
                    <td><span className="fb-neg">{u.nb_negative}</span></td>
                    <td style={{ fontSize: 12, color: "var(--text-muted)" }}>
                      {formatDate(u.last_activity)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
