import { useState, useRef, useEffect } from "react";
import { uploadPDF, getCategories, addCategory, deleteCategory } from "../api";
import "../css/UploadPage.css";

const STEPS = [
  "Extraction du texte PDF (PyMuPDF)",
  "Découpage en chunks (LangChain)",
  "Vectorisation Ollama bge-m3 (local)",
  "Stockage dans Qdrant (local)",
  "Mise à jour PostgreSQL (statut: indexed)",
];

export default function UploadPage({ toast }) {
  const [file, setFile]       = useState(null);
  const [cat, setCat]         = useState("general");
  const [remplaceRef, setRemplaceRef] = useState("");
  const [status, setStatus]   = useState("idle"); 
  const [progress, setProgress] = useState(0);
  const [result, setResult]   = useState(null);
  const [drag, setDrag]       = useState(false);
  const [categories, setCategories] = useState([]);
  const [showCatManager, setShowCatManager] = useState(false);
  const [newCat, setNewCat] = useState("");
  const inputRef = useRef();

  useEffect(() => {
    fetchCategories();
  }, []);

  const fetchCategories = async () => {
    try {
      const data = await getCategories();
      setCategories(data);
      if (data.length > 0 && !data.find(c => c.name === cat)) {
        setCat(data[0].name);
      }
    } catch {
      toast?.("Erreur chargement catégories", "error");
    }
  };

  const handleAddCat = async () => {
    if (!newCat.trim()) return;
    try {
      const added = await addCategory(newCat.trim());
      setCategories([...categories, added]);
      setCat(added.name);
      setNewCat("");
      toast?.("Catégorie ajoutée", "success");
    } catch (err) {
      toast?.(err.message, "error");
    }
  };

  const handleDeleteCat = async (id) => {
    try {
      await deleteCategory(id);
      setCategories(categories.filter(c => c.id !== id));
      toast?.("Catégorie supprimée", "success");
    } catch (err) {
      toast?.(err.message, "error");
    }
  };

  const setF = (f) => { if (f?.type === "application/pdf") setFile(f); };

  const handleUpload = async () => {
    if (!file) return;
    setStatus("loading");
    setProgress(10);

    const interval = setInterval(() => {
      setProgress(p => Math.min(p + 11, 84));
    }, 300);

    const formData = new FormData();
    formData.append("file", file);
    formData.append("categorie", cat);
    if (remplaceRef.trim()) {
      formData.append("remplace_reference_manuelle", remplaceRef.trim());
    }

    try {
      const res = await uploadPDF(formData);
      clearInterval(interval);
      setProgress(100);
      setResult(res);
      setStatus("done");
      toast("Circulaire indexée avec succès !", "success");
    } catch (err) {
      clearInterval(interval);
      setStatus("error");
      toast("Erreur d'indexation : " + err.message, "error");
    }
  };

  const reset = () => { setFile(null); setStatus("idle"); setProgress(0); setResult(null); setRemplaceRef(""); };

  return (
    <div className="page-body">
      <div className="upload-layout">
        <div className="card upload-card">
          <div className="card-header"><span className="card-title">Uploader une circulaire BCT</span></div>
          <div className="card-body">
            {/* Zone drag & drop */}
            <div
              className={`upload-zone ${drag ? "over" : ""}`}
              onClick={() => inputRef.current?.click()}
              onDragOver={e => { e.preventDefault(); setDrag(true); }}
              onDragLeave={() => setDrag(false)}
              onDrop={e => { e.preventDefault(); setDrag(false); setF(e.dataTransfer.files[0]); }}
            >
              <input ref={inputRef} type="file" accept=".pdf" onChange={e => setF(e.target.files[0])} />
              <div className="upload-icon">📄</div>
              {file ? (
                <>
                  <div className="upload-filename">{file.name}</div>
                  <div className="upload-hint">{(file.size / 1024).toFixed(0)} Ko — cliquer pour changer</div>
                </>
              ) : (
                <>
                  <div className="upload-text">Glisser le PDF ici ou cliquer pour choisir</div>
                  <div className="upload-hint">Format PDF uniquement · max 50 Mo</div>
                </>
              )}
            </div>

            {/* Catégorie + bouton */}
            {file && status === "idle" && (
              <div className="upload-actions">
                <div className="form-group">
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <label className="form-label">Catégorie</label>
                    <button type="button" className="btn btn-outline btn-sm" style={{ padding: "2px 8px", fontSize: "12px", marginBottom: "8px" }} onClick={() => setShowCatManager(!showCatManager)}>
                      {showCatManager ? "Masquer la gestion" : "Gérer les catégories"}
                    </button>
                  </div>
                  
                  {showCatManager && (
                    <div style={{ marginBottom: "12px", padding: "12px", background: "#f8fafc", borderRadius: "8px", border: "1px solid #e2e8f0" }}>
                      <div style={{ display: "flex", gap: "8px", marginBottom: "12px" }}>
                        <input type="text" className="form-input" style={{ padding: "6px", fontSize: "14px", flex: 1 }} placeholder="Nouvelle catégorie..." value={newCat} onChange={e => setNewCat(e.target.value)} />
                        <button type="button" className="btn btn-primary btn-sm" onClick={handleAddCat}>Ajouter</button>
                      </div>
                      <div style={{ display: "flex", flexWrap: "wrap", gap: "8px" }}>
                        {categories.map(c => (
                          <div key={c.id} style={{ display: "flex", alignItems: "center", gap: "6px", background: "white", padding: "4px 10px", borderRadius: "16px", border: "1px solid #cbd5e1", fontSize: "13px" }}>
                            {c.name}
                            <button type="button" style={{ background: "none", border: "none", color: "#ef4444", cursor: "pointer", fontWeight: "bold" }} onClick={() => handleDeleteCat(c.id)}>✕</button>
                          </div>
                        ))}
                        {categories.length === 0 && <span style={{ fontSize: "13px", color: "#64748b" }}>Aucune catégorie</span>}
                      </div>
                    </div>
                  )}

                  <select className="form-select" value={cat} onChange={e => setCat(e.target.value)}>
                    {categories.map(c => (
                      <option key={c.id} value={c.name}>{c.name}</option>
                    ))}
                    {categories.length === 0 && <option value="general">Général</option>}
                  </select>
                </div>
                <div className="form-group">
                  <label className="form-label">Référence à remplacer (optionnel)</label>
                  <input
                    type="text"
                    className="form-input"
                    placeholder="Ex: Circulaire 2024-01"
                    value={remplaceRef}
                    onChange={e => setRemplaceRef(e.target.value)}
                  />
                </div>
                <div className="btn-row">
                  <button className="btn btn-gold" onClick={handleUpload}>⬆ Indexer la circulaire</button>
                  <button className="btn btn-outline" onClick={reset}>Annuler</button>
                </div>
              </div>
            )}

            {/* Barre de progression */}
            {status === "loading" && (
              <div className="progress-wrap">
                <div className="progress-header">
                  <span>Indexation en cours…</span>
                  <span>{progress}%</span>
                </div>
                <div className="progress-bar">
                  <div className="progress-fill" style={{ width: `${progress}%` }} />
                </div>
                <div className="progress-step">
                  {progress < 30 ? STEPS[0] : progress < 50 ? STEPS[1] : progress < 70 ? STEPS[2] : progress < 85 ? STEPS[3] : STEPS[4]}
                </div>
              </div>
            )}

            {/* Succès */}
            {status === "done" && result && (
              <div className="result-box result-ok">
                <div className="result-title">✓ Indexée avec succès</div>
                <div className="result-detail" style={{ marginBottom: "8px" }}>
                  <strong>{result.chunks}</strong> chunks extraits et indexés.
                  {result.numero_reference && <div>Référence détectée : <strong>{result.numero_reference}</strong></div>}
                  {result.remplace_doc_id && (
                    <div style={{ color: "var(--bct-gold)" }}>
                      ↻ Remplace la circulaire{" "}
                      <strong>{result.remplace_numero_reference || `n°${result.remplace_doc_id}`}</strong>
                      {result.remplace_nom_fichier && ` (${result.remplace_nom_fichier})`}
                      {" "}— marquée comme expirée.
                    </div>
                  )}
                  {result.a_verifier && <div style={{ color: "var(--red)" }}>Un remplacement potentiel a été détecté. <strong>Veuillez le vérifier dans l'onglet "À vérifier"</strong>.</div>}
                  {result.modification_partielle && (
                    <div style={{ background: "#f1f5f9", padding: "8px", borderRadius: "6px", marginTop: "8px", fontSize: "13px" }}>
                      <strong>Modification d'article détectée :</strong> L'article {result.modification_partielle.numero_article} de la circulaire {result.modification_partielle.ref_circulaire} a été modifié.
                    </div>
                  )}
                </div>
                <button className="btn btn-outline btn-sm" onClick={reset}>Uploader une autre</button>
              </div>
            )}

            {/* Erreur */}
            {status === "error" && (
              <div className="result-box result-err">
                <div className="result-title">✕ Erreur d'indexation</div>
                <div className="result-detail">Vérifiez le fichier PDF et réessayez.</div>
                <button className="btn btn-outline btn-sm" style={{ marginTop: 8 }} onClick={reset}>Réessayer</button>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}