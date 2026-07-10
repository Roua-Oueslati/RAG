const BASE = "http://localhost:8000";

function getToken() {
  return localStorage.getItem("token");
}

function authHeaders(json = false) {
  const h = { Authorization: `Bearer ${getToken()}` };
  if (json) h["Content-Type"] = "application/json";
  return h;
}

export async function login(username, password) {
  const res = await fetch(`${BASE}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "Identifiants incorrects");
  }
  const data = await res.json();
  localStorage.setItem("token", data.access_token);
  localStorage.setItem("role",  data.role);
  localStorage.setItem("username", data.username || username);
  return data;
}

export async function register(form) {
  const res = await fetch(`${BASE}/auth/register`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(form),
  });
  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "Erreur lors de l'inscription");
  }
  return res.json();
}

export function logout() {
  localStorage.removeItem("token");
  localStorage.removeItem("role");
  localStorage.removeItem("username");
}

export function getRole()     { return localStorage.getItem("role"); }
export function getUsername() { return localStorage.getItem("username"); }

export async function getMe() {
  const res = await fetch(`${BASE}/me`, { headers: authHeaders() });
  if (!res.ok) throw new Error("Erreur chargement profil");
  return res.json();
}

export async function updateProfile(username, email) {
  const res = await fetch(`${BASE}/me`, {
    method: "PUT",
    headers: authHeaders(true),
    body: JSON.stringify({ username, email }),
  });
  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "Erreur mise à jour du profil");
  }
  return res.json();
}

export async function changePassword(oldPassword, newPassword) {
  const res = await fetch(`${BASE}/me/password`, {
    method: "PUT",
    headers: authHeaders(true),
    body: JSON.stringify({ old_password: oldPassword, new_password: newPassword }),
  });
  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "Erreur changement de mot de passe");
  }
  return res.json();
}


export async function uploadPDF(formData) {
  const res = await fetch(`${BASE}/admin/upload`, {
    method: "POST",
    headers: { Authorization: `Bearer ${getToken()}` },
    body: formData,
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function getDocuments() {
  const res = await fetch(`${BASE}/admin/documents`, {
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error("Erreur chargement documents");
  return res.json();
}

export async function deleteDocument(id) {
  const res = await fetch(`${BASE}/admin/documents/${id}`, {
    method: "DELETE",
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error("Erreur suppression");
  return res.json();
}

export function getDocumentFileUrl(id) {
  return `${BASE}/admin/documents/${id}/file`;
}

export async function getDocumentsAVerifier() {
  const res = await fetch(`${BASE}/admin/documents/a-verifier`, {
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error("Erreur chargement documents à vérifier");
  return res.json();
}

export async function confirmerRemplacement(docId, ancienDocId) {
  const res = await fetch(`${BASE}/admin/documents/${docId}/confirmer-remplacement`, {
    method: "POST",
    headers: authHeaders(true),
    body: JSON.stringify({ ancien_doc_id: ancienDocId }),
  });
  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "Erreur confirmation remplacement");
  }
  return res.json();
}

export async function askQuestion(question, sessionId = null) {
  const body = { question };
  if (sessionId) body.session_id = sessionId;

  const res = await fetch(`${BASE}/question`, {
    method: "POST",
    headers: authHeaders(true),
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error("Erreur serveur");
  return res.json();
}

export async function getHistory() {
  const res = await fetch(`${BASE}/conversations`, {
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error("Erreur chargement historique");
  return res.json();
}

export async function getSessionMessages(sessionId) {
  const res = await fetch(`${BASE}/conversations/${sessionId}/messages`, {
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error("Erreur chargement messages");
  return res.json();
}

export async function sendFeedback(convId, feedback) {
  const res = await fetch(`${BASE}/conversations/${convId}/feedback?feedback=${feedback}`, {
    method: "PATCH",
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error("Erreur feedback");
  return res.json();
}

export async function deleteConversation(sessionId) {
  const res = await fetch(`${BASE}/conversations/${sessionId}`, {
    method: "DELETE",
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error("Erreur suppression conversation");
  return res.json();
}

export async function getUsers() {
  const res = await fetch(`${BASE}/admin/users`, {
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error("Erreur chargement utilisateurs");
  return res.json();
}

export async function getStats() {
  const res = await fetch(`${BASE}/admin/stats`, {
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error("Erreur stats");
  return res.json();
}

export async function getCategories() {
  const res = await fetch(`${BASE}/admin/categories`, {
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error("Erreur chargement catégories");
  return res.json();
}

export async function addCategory(name) {
  const res = await fetch(`${BASE}/admin/categories`, {
    method: "POST",
    headers: authHeaders(true),
    body: JSON.stringify({ name }),
  });
  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "Erreur ajout catégorie");
  }
  return res.json();
}

export async function deleteCategory(id) {
  const res = await fetch(`${BASE}/admin/categories/${id}`, {
    method: "DELETE",
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error("Erreur suppression catégorie");
  return res.json();
}

export async function rejeterSuggestion(docId) {
  const res = await fetch(`${BASE}/admin/documents/${docId}/rejeter-suggestion`, {
    method: "POST",
    headers: authHeaders(),
  });
  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "Erreur rejet suggestion");
  }
  return res.json();
}