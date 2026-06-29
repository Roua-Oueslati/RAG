import '../css/Topbar.css';

export default function Topbar({ title, sub, user }) {
  return (
    <div className="topbar">
      <div>
        <div className="topbar-title">{title}</div>
        <div className="topbar-sub">{sub}</div>
      </div>
      <span className="role-badge">
        {user?.role === "ADMIN" ? "🛡 Administrateur" : "👤 Utilisateur"}
      </span>
    </div>
  );
}

