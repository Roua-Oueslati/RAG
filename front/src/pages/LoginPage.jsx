import { useState } from "react";
import { login } from "../api";
import "../css/LoginPage.css";

export default function LoginPage({ onLogin, goRegister }) {
  const [form, setForm]       = useState({ username: "", password: "" });
  const [showPwd, setShowPwd] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError]     = useState("");

  const handle = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const data = await login(form.username, form.password);
      onLogin(data);
    } catch (err) {
      setError(err.message);
    }
    setLoading(false);
  };

  return (
    <div className="auth-shell">
      <div className="auth-card-container">
        <div className="form-wrap">
          <div className="form-logo-center">
            <img src="/logo-BCT.png" alt="BCT" className="form-logo-img" />
          </div>
          <div className="form-header-wrap">
            <h1 className="auth-inst">Banque Centrale de Tunisie</h1>
            <p className="auth-inst-sub">Système de gestion documentaire intelligent</p>
          </div>
          <h2 className="form-title">Connexion</h2>
          <p className="form-sub">Accédez à votre espace BCT-RAG</p>

          {error && <div className="err-box">{error}</div>}

          <form onSubmit={handle}>
            <div className="form-group">
              <label className="form-label">Identifiant</label>
              <input
                className="form-input"
                placeholder="Votre identifiant"
                value={form.username}
                onChange={e => setForm(f => ({ ...f, username: e.target.value }))}
                required
              />
            </div>

            <div className="form-group">
              <label className="form-label">Mot de passe</label>
              <div className="pwd-wrap">
                <input
                  className="form-input"
                  type={showPwd ? "text" : "password"}
                  placeholder="••••••••"
                  value={form.password}
                  onChange={e => setForm(f => ({ ...f, password: e.target.value }))}
                  required
                />
                <button
                  type="button"
                  className="pwd-toggle"
                  onClick={() => setShowPwd(s => !s)}
                >
                  {showPwd ? "🙈" : "👁"}
                </button>
              </div>
            </div>

            <button
              className="btn btn-primary btn-full"
              disabled={loading}
            >
              {loading ? "Connexion…" : "Se connecter"}
            </button>
          </form>

          <div className="auth-divider">— ou —</div>
          <p className="auth-switch">
            Pas encore de compte ?{" "}
            <span className="auth-link" onClick={goRegister}>
              Créer un compte
            </span>
          </p>
        </div>
      </div>
    </div>
  );
}
