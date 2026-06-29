import { useState, useEffect } from "react";
import { getMe, updateProfile, changePassword } from "../api";
import "../css/ProfilePage.css";

function formatDate(raw) {
  if (!raw) return "—";
  try {
    return new Date(raw).toLocaleString("fr-FR", {
      day: "2-digit", month: "long", year: "numeric",
      hour: "2-digit", minute: "2-digit",
    });
  } catch { return raw; }
}

export default function ProfilePage({ toast }) {
  const [profile, setProfile] = useState(null);
  const [loading, setLoading] = useState(true);

  // ── Édition infos
  const [editMode, setEditMode] = useState(false);
  const [editUser, setEditUser] = useState("");
  const [editEmail, setEditEmail] = useState("");
  const [savingInfo, setSavingInfo] = useState(false);

  // ── Changement mot de passe
  const [showPwdForm, setShowPwdForm] = useState(false);
  const [oldPwd, setOldPwd] = useState("");
  const [newPwd, setNewPwd] = useState("");
  const [confPwd, setConfPwd] = useState("");
  const [savingPwd, setSavingPwd] = useState(false);

  useEffect(() => {
    getMe()
      .then(data => {
        setProfile(data);
        setEditUser(data.username);
        setEditEmail(data.email);
      })
      .catch(() => toast?.("Erreur lors du chargement du profil", "error"))
      .finally(() => setLoading(false));
  }, []);

  // ── Sauvegarder infos
  const handleSaveInfo = async (e) => {
    e.preventDefault();
    if (!editUser.trim() || !editEmail.trim()) {
      toast?.("Le nom et l'email sont requis", "error");
      return;
    }
    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    if (!emailRegex.test(editEmail)) {
      toast?.("Adresse e-mail invalide", "error");
      return;
    }
    setSavingInfo(true);
    try {
      const updated = await updateProfile(editUser.trim(), editEmail.trim());
      setProfile(prev => ({ ...prev, username: updated.username, email: updated.email }));
      // Met à jour aussi le localStorage si le username change
      if (updated.username !== profile.username) {
        localStorage.setItem("username", updated.username);
      }
      toast?.("Profil mis à jour avec succès", "success");
      setEditMode(false);
    } catch (err) {
      toast?.(err.message, "error");
    }
    setSavingInfo(false);
  };

  const cancelEdit = () => {
    setEditUser(profile.username);
    setEditEmail(profile.email);
    setEditMode(false);
  };

  // ── Changer mot de passe
  const handleChangePassword = async (e) => {
    e.preventDefault();
    if (newPwd !== confPwd) { toast?.("Les mots de passe ne correspondent pas", "error"); return; }
    if (newPwd.length < 6) { toast?.("Le mot de passe doit comporter au moins 6 caractères", "error"); return; }
    setSavingPwd(true);
    try {
      await changePassword(oldPwd, newPwd);
      toast?.("Mot de passe mis à jour avec succès", "success");
      setOldPwd(""); setNewPwd(""); setConfPwd("");
      setShowPwdForm(false);
    } catch (err) {
      toast?.(err.message, "error");
    }
    setSavingPwd(false);
  };

  if (loading) return (
    <div className="page-body loading-text">
      <span className="ld" /><span className="ld" /><span className="ld" />
      Chargement du profil…
    </div>
  );

  const isAdmin = profile?.role === "ADMIN";
  const initials = (profile?.username || "U").slice(0, 2).toUpperCase();

  return (
    <div className="page-body">
      <div className="profile-layout">

        {/* ── Carte identité gauche ── */}
        <div className="profile-card">
          <div className="profile-avatar-wrap">
            <div className={`profile-avatar ${isAdmin ? "profile-avatar--admin" : ""}`}>
              {initials}
            </div>
            {isAdmin && <div className="admin-crown">👑</div>}
          </div>

          <div className="profile-name">{profile?.username}</div>
          <div className="profile-email">{profile?.email}</div>

          <span className={`badge ${isAdmin ? "b-navy" : "b-green"} profile-role-badge`}>
            <span className="b-dot" />
            {isAdmin ? "Administrateur" : "Utilisateur"}
          </span>

          <div className="profile-stats">
            <div className="profile-stat">
              <div className="profile-stat-val">{profile?.nb_convs ?? 0}</div>
              <div className="profile-stat-label">Conversations</div>
            </div>
            <div className="profile-stat-divider" />
            <div className="profile-stat">
              <div className="profile-stat-val">
                <span style={{ color: profile?.is_active ? "var(--green)" : "var(--red)" }}>●</span>
              </div>
              <div className="profile-stat-label">
                {profile?.is_active ? "Compte actif" : "Compte inactif"}
              </div>
            </div>
          </div>

          <div className="profile-joined">
            🗓️ Membre depuis {formatDate(profile?.created_at)}
          </div>
        </div>

        {/* ── Colonne droite ── */}
        <div className="profile-right">

          {/* ─ Informations du compte ─ */}
          <div className="card profile-info-card">
            <div className="card-header">
              <span className="card-title">✏️ Informations du compte</span>
              {!editMode && (
                <button
                  className="btn btn-outline btn-sm"
                  onClick={() => setEditMode(true)}
                >
                  Modifier
                </button>
              )}
            </div>

            {editMode ? (
              /* Formulaire d'édition */
              <div className="card-body">
                <form onSubmit={handleSaveInfo} className="info-edit-form">
                  <div className="form-group">
                    <label className="form-label">Nom d'utilisateur</label>
                    <input
                      type="text"
                      className="form-input"
                      value={editUser}
                      onChange={e => setEditUser(e.target.value)}
                      placeholder="Nom d'utilisateur"
                      required
                      minLength={3}
                      maxLength={50}
                      autoFocus
                    />
                    <div className="field-hint">3 à 50 caractères, sans espaces</div>
                  </div>
                  <div className="form-group">
                    <label className="form-label">Adresse e-mail</label>
                    <input
                      type="email"
                      className="form-input"
                      value={editEmail}
                      onChange={e => setEditEmail(e.target.value)}
                      placeholder="votre@email.com"
                      required
                    />
                  </div>

                  {/* Champs en lecture seule */}
                  <div className="info-readonly-row">
                    <div className="info-label">Rôle</div>
                    <span className={`badge ${isAdmin ? "b-navy" : "b-green"}`}>
                      {isAdmin ? "Administrateur" : "Utilisateur"}
                    </span>
                  </div>
                  <div className="info-readonly-row">
                    <div className="info-label">Créé le</div>
                    <span style={{ fontSize: 13, color: "var(--text-sub)" }}>{formatDate(profile?.created_at)}</span>
                  </div>

                  <div className="info-edit-actions">
                    <button type="submit" className="btn btn-primary" disabled={savingInfo}>
                      {savingInfo ? "Enregistrement…" : "✓ Enregistrer"}
                    </button>
                    <button type="button" className="btn btn-outline" onClick={cancelEdit}>
                      Annuler
                    </button>
                  </div>
                </form>
              </div>
            ) : (
              /* Affichage en lecture */
              <div className="card-body profile-info-grid">
                <div className="info-row">
                  <div className="info-label">Nom d'utilisateur</div>
                  <div className="info-val">{profile?.username}</div>
                </div>
                <div className="info-row">
                  <div className="info-label">Adresse e-mail</div>
                  <div className="info-val">{profile?.email}</div>
                </div>
                <div className="info-row">
                  <div className="info-label">Rôle</div>
                  <div className="info-val">
                    <span className={`badge ${isAdmin ? "b-navy" : "b-green"}`}>
                      {isAdmin ? "Administrateur" : "Utilisateur"}
                    </span>
                  </div>
                </div>
                <div className="info-row">
                  <div className="info-label">Statut</div>
                  <div className="info-val">
                    <span className={`badge ${profile?.is_active ? "b-green" : "b-red"}`}>
                      <span className="b-dot" />
                      {profile?.is_active ? "Actif" : "Inactif"}
                    </span>
                  </div>
                </div>
                <div className="info-row">
                  <div className="info-label">Créé le</div>
                  <div className="info-val">{formatDate(profile?.created_at)}</div>
                </div>
              </div>
            )}
          </div>

          {/* ─ Sécurité – Mot de passe ─ */}
          <div className="card profile-security-card">
            <div className="card-header">
              <span className="card-title">🔒 Sécurité</span>
              {!showPwdForm && (
                <button className="btn btn-outline btn-sm" onClick={() => setShowPwdForm(true)}>
                  Changer le mot de passe
                </button>
              )}
            </div>

            {showPwdForm ? (
              <div className="card-body">
                <form onSubmit={handleChangePassword} className="pwd-form">
                  <div className="form-group">
                    <label className="form-label">Mot de passe actuel</label>
                    <input
                      type="password"
                      className="form-input"
                      value={oldPwd}
                      onChange={e => setOldPwd(e.target.value)}
                      placeholder="••••••••"
                      required
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label">Nouveau mot de passe</label>
                    <input
                      type="password"
                      className="form-input"
                      value={newPwd}
                      onChange={e => setNewPwd(e.target.value)}
                      placeholder="Min. 6 caractères"
                      required
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label">Confirmer le nouveau mot de passe</label>
                    <input
                      type="password"
                      className={`form-input ${confPwd && newPwd !== confPwd ? "input-error" : ""}`}
                      value={confPwd}
                      onChange={e => setConfPwd(e.target.value)}
                      placeholder="Répétez le mot de passe"
                      required
                    />
                    {confPwd && newPwd !== confPwd && (
                      <div className="field-error">Les mots de passe ne correspondent pas</div>
                    )}
                  </div>

                  {newPwd && (
                    <div className="pwd-strength">
                      <div className="pwd-strength-bar">
                        <div
                          className={`pwd-strength-fill ${newPwd.length >= 12 ? "strong" :
                              newPwd.length >= 8 ? "medium" : "weak"
                            }`}
                          style={{ width: `${Math.min(100, (newPwd.length / 12) * 100)}%` }}
                        />
                      </div>
                      <span className="pwd-strength-label">
                        {newPwd.length >= 12 ? "Fort" : newPwd.length >= 8 ? "Moyen" : "Faible"}
                      </span>
                    </div>
                  )}

                  <div className="pwd-form-actions">
                    <button type="submit" className="btn btn-primary" disabled={savingPwd}>
                      {savingPwd ? "Mise à jour…" : "✓ Enregistrer"}
                    </button>
                    <button
                      type="button"
                      className="btn btn-outline"
                      onClick={() => { setShowPwdForm(false); setOldPwd(""); setNewPwd(""); setConfPwd(""); }}
                    >
                      Annuler
                    </button>
                  </div>
                </form>
              </div>
            ) : (
              <div className="card-body security-hint">
                <div className="security-icon"></div>
                <p>Votre mot de passe est sécurisé. Changez-le régulièrement pour protéger votre compte.</p>
              </div>
            )}
          </div>

        </div>
      </div>
    </div>
  );
}
