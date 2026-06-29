import { useState, useEffect } from "react";
import { getRole, getUsername, logout } from "./api";
import Sidebar from "./pages/Sidebar";
import Topbar  from "./pages/Topbar";
import LoginPage    from "./pages/LoginPage";
import RegisterPage from "./pages/RegisterPage";
import Dashboard    from "./pages/Dashboard";
import UploadPage   from "./pages/UploadPage";
import DocumentsPage from "./pages/DocumentsPage";
import ChatPage     from "./pages/ChatPage";
import HistoryPage  from "./pages/HistoryPage";
import ProfilePage  from "./pages/ProfilePage";
import "./index.css";

/* Toast global simple */
export function Toast({ toasts }) {
  return (
    <div style={{ position:"fixed", top:14, right:14, zIndex:9999, display:"flex", flexDirection:"column", gap:7 }}>
      {toasts.map(t => (
        <div key={t.id} style={{
          background: t.type==="success" ? "#1E6B45" : t.type==="error" ? "#B03020" : "#13265E",
          color:"white", padding:"10px 14px", borderRadius:8, fontSize:12.5,
          boxShadow:"0 8px 28px rgba(19,38,94,.14)", display:"flex", alignItems:"center", gap:7,
          animation:"slideIn .2s ease"
        }}>
          {t.type==="success" && "✓ "}{t.type==="error" && "✕ "}{t.msg}
        </div>
      ))}
    </div>
  );
}

export function useToast() {
  const [toasts, setToasts] = useState([]);
  const toast = (msg, type = "default") => {
    const id = Date.now();
    setToasts(t => [...t, { id, msg, type }]);
    setTimeout(() => setToasts(t => t.filter(x => x.id !== id)), 3400);
  };
  return { toasts, toast };
}

const PAGE_TITLES = {
  dashboard:  { title: "Tableau de bord",          sub: "Statistiques et activité des utilisateurs" },
  upload:     { title: "Upload circulaire",         sub: "Indexer un nouveau document PDF" },
  documents:  { title: "Circulaires",               sub: "Gérer les documents indexés" },
  history:    { title: "Mon historique",            sub: "Vos conversations précédentes" },
  profile:    { title: "Mon profil",                sub: "Informations de votre compte" },
};

export default function App() {
  const [auth, setAuth]           = useState(null);
  const [screen, setScreen]       = useState("login");
  const [page, setPage]           = useState(null);
  const [initialConv, setInitialConv] = useState(null);
  const { toasts, toast }         = useToast();

  // Vérifie si déjà connecté au chargement
  useEffect(() => {
    const role = getRole();
    const username = getUsername();
    if (role && username) {
      setAuth({ role, username });
      setPage(role === "ADMIN" ? "dashboard" : "chat");
    }
  }, []);

  const handleLogin = (data) => {
    setAuth({ role: data.role, username: data.username || getUsername() });
    setPage(data.role === "ADMIN" ? "dashboard" : "chat");
  };

  const handleLogout = () => {
    logout();
    setAuth(null);
    setPage(null);
    setScreen("login");
  };

  const renderPage = () => {
    switch (page) {
      case "dashboard":  return <Dashboard    toast={toast} />;
      case "upload":     return <UploadPage   toast={toast} />;
      case "documents":  return <DocumentsPage toast={toast} />;
      case "chat":       return <ChatPage toast={toast} initialConv={initialConv} onConvConsumed={() => setInitialConv(null)} />;
      case "history":    return <HistoryPage  toast={toast} setPage={setPage} setInitialConv={setInitialConv} />;
      case "profile":    return <ProfilePage  toast={toast} />;
      default:           return auth?.role === "ADMIN" ? <Dashboard toast={toast} /> : <ChatPage toast={toast} />;
    }
  };

  /* ── Non connecté ── */
  if (!auth) {
    return (
      <>
        <Toast toasts={toasts} />
        {screen === "login"
          ? <LoginPage onLogin={handleLogin} goRegister={() => setScreen("register")} />
          : <RegisterPage goLogin={() => setScreen("login")} toast={toast} />
        }
      </>
    );
  }

  /* ── Connecté ── */
  const isChat = page === "chat";
  const meta   = PAGE_TITLES[page];

  return (
    <>
      <style>{`@keyframes slideIn{from{transform:translateX(36px);opacity:0}to{transform:none;opacity:1}}`}</style>
      <Toast toasts={toasts} />
      <div style={{ display:"flex", minHeight:"100vh" }}>
        <Sidebar user={auth} page={page} setPage={setPage} onLogout={handleLogout} />
        <div style={{ marginLeft:248, flex:1 }}>
          {!isChat && meta && (
            <Topbar title={meta.title} sub={meta.sub} user={auth} />
          )}
          {renderPage()}
        </div>
      </div>
    </>
  );
}