
import { useState } from "react";
import { register } from "../api";
import "../css/RegisterPage.css";

export default function RegisterPage({ goLogin, toast }) {
  const [form, setForm]   = useState({ name:"", email:"", username:"", password:"", confirm:"", role:"USER" });
  const [loading, setLoading] = useState(false);
  const [error, setError]     = useState("");
  const [done, setDone]       = useState(false);

  const handle = async (e) => {
    e.preventDefault();
    setError("");
    if (form.password !== form.confirm) { setError("Les mots de passe ne correspondent pas"); return; }
    if (form.password.length < 6)       { setError("Minimum 6 caractères"); return; }
    setLoading(true);
    try {
      await register(form);
      setDone(true);
      toast && toast("Compte créé avec succès !", "success");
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
          <h2 className="form-title">Créer un compte</h2>
          <p className="form-sub">Remplissez le formulaire ci-dessous</p>

          {done ? (
            <div>
              <div className="ok-box">✓ Compte créé ! Votre accès sera activé sous 24h après validation.</div>
              <button className="btn btn-primary btn-full" onClick={goLogin}>Retour à la connexion</button>
            </div>
          ) : (
            <form onSubmit={handle}>
              {error && <div className="err-box">{error}</div>}

              <div className="grid-2">
                <div className="form-group">
                  <label className="form-label">Nom complet</label>
                  <input className="form-input" placeholder="Mohamed Ben Ali" value={form.name} onChange={e => setForm(f => ({ ...f, name: e.target.value }))} required />
                </div>
                <div className="form-group">
                  <label className="form-label">Identifiant</label>
                  <input className="form-input" placeholder="m.benali" value={form.username} onChange={e => setForm(f => ({ ...f, username: e.target.value }))} required />
                </div>
              </div>

              <div className="form-group">
                <label className="form-label">Email professionnel</label>
                <input className="form-input" type="email" placeholder="m.benali@bct.gov.tn" value={form.email} onChange={e => setForm(f => ({ ...f, email: e.target.value }))} required />
              </div>

              <div className="grid-2">
                <div className="form-group">
                  <label className="form-label">Mot de passe</label>
                  <input className="form-input" type="password" placeholder="••••••••" value={form.password} onChange={e => setForm(f => ({ ...f, password: e.target.value }))} required />
                </div>
                <div className="form-group">
                  <label className="form-label">Confirmation</label>
                  <input className="form-input" type="password" placeholder="••••••••" value={form.confirm} onChange={e => setForm(f => ({ ...f, confirm: e.target.value }))} required />
                </div>
              </div>

              <button className="btn btn-primary btn-full" disabled={loading}>
                {loading ? "Création en cours..." : "Créer mon compte"}
              </button>
              <p className="auth-switch" style={{ marginTop: 20 }}>
                Déjà inscrit ? <span className="auth-link" onClick={goLogin}>Se connecter</span>
              </p>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
