import "../css/Sidebar.css";

const BCT_LOGO = "/logo-BCT.png";

const icons = {
  chart:   <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/></svg>,
  upload:  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>,
  files:   <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>,
  chat:    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M21 15a2 2 0 01-2 2H7l-4 4V5a2 2 0 012-2h14a2 2 0 012 2z"/></svg>,
  history: <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>,
  profile: <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M20 21v-2a4 4 0 00-4-4H8a4 4 0 00-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>,
  logout:  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M9 21H5a2 2 0 01-2-2V5a2 2 0 012-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" y1="12" x2="9" y2="12"/></svg>,
};

const ADMIN_NAV = [
  { id:"dashboard", label:"Tableau de bord",   icon: icons.chart  },
  { id:"upload",    label:"Upload circulaire",  icon: icons.upload },
  { id:"documents", label:"Circulaires",        icon: icons.files  },
  { id:"profile",   label:"Mon profil",         icon: icons.profile },
];

const USER_NAV = [
  { id:"chat",    label:"Assistant RAG",  icon: icons.chat    },
  { id:"history", label:"Mon historique", icon: icons.history },
  { id:"profile", label:"Mon profil",     icon: icons.profile },
];

export default function Sidebar({ user, page, setPage, onLogout }) {
  const nav = user?.role === "ADMIN" ? ADMIN_NAV : USER_NAV;
  const initials = (user?.username || "U").slice(0, 2).toUpperCase();

  return (
    <div className="sidebar">
      {/* Logo */}
      <div className="sidebar-logo">
        <img src={BCT_LOGO} alt="BCT" className="sidebar-logo-img" />
        <div className="sidebar-logo-text">BCT — RAG<br/>Circulaires</div>
      </div>

      {/* Navigation */}
      <nav className="sidebar-nav">
        {nav.map(item => (
          <button
            key={item.id}
            className={`nav-item ${page === item.id ? "active" : ""}`}
            onClick={() => setPage(item.id)}
          >
            {item.icon}
            {item.label}
          </button>
        ))}
      </nav>

      {/* Footer utilisateur — clic sur avatar ouvre profil */}
      <div className="sidebar-footer">
        <div className="user-row" onClick={() => setPage("profile")} style={{ cursor:"pointer" }} title="Voir mon profil">
          <div className="user-avatar">{initials}</div>
          <div className="user-info">
            <div className="user-name">{user?.username}</div>
            <div className="user-role">{user?.role === "ADMIN" ? "Administrateur" : "Utilisateur"}</div>
          </div>
          <button className="logout-btn" onClick={e => { e.stopPropagation(); onLogout(); }} title="Déconnexion">
            {icons.logout}
          </button>
        </div>
      </div>
    </div>
  );
}
