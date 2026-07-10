import { useState, useEffect, useRef } from "react";
import { getDocuments, deleteDocument, getDocumentFileUrl, getCategories, getDocumentsAVerifier, confirmerRemplacement, rejeterSuggestion } from "../api";
import "../css/DocumentsPage.css";

export default function DocumentsPage({ toast }) {
  const [docs,       setDocs]       = useState([]);
  const [categories, setCategories] = useState([]);
  const [docsVerify, setDocsVerify] = useState([]);
  const [viewMode,   setViewMode]   = useState("all");
  const [filter,     setFilter]     = useState("all");
  const [search,     setSearch]     = useState("");
  const [loading,    setLoading]    = useState(true);
  const [selected,   setSelected]   = useState(null);
  const [pdfUrl,     setPdfUrl]     = useState(null);
  const [pdfLoading, setPdfLoading] = useState(false);
  const blobRef = useRef(null);

  const load = () => {
    setLoading(true);
    
    Promise.all([getDocuments(), getCategories(), getDocumentsAVerifier()])
      .then(([documentsData, categoriesData, verifyData]) => {
        setDocs(documentsData);
        setCategories(categoriesData.map(c => c.name));
        setDocsVerify(verifyData);
      })
      .catch(() => toast("Erreur chargement des données", "error"))
      .finally(() => setLoading(false));
  };

  useEffect(load, []);

  const closeViewer = () => {
    setSelected(null);
    if (blobRef.current) { URL.revokeObjectURL(blobRef.current); blobRef.current = null; }
    setPdfUrl(null);
  };

  const handleDelete = async (id, nom) => {
    if (!window.confirm(`Supprimer "${nom}" ?`)) return;
    try {
      await deleteDocument(id);
      toast("Circulaire supprimée", "success");
      if (selected?.id === id) closeViewer();
      load();
    } catch {
      toast("Erreur suppression", "error");
    }
  };

  const handleConfirmReplace = async (docId, ancienDocId) => {
    if (!window.confirm("Confirmer le remplacement ? L'ancienne circulaire sera marquée comme expirée.")) return;
    try {
      await confirmerRemplacement(docId, ancienDocId);
      toast("Remplacement confirmé", "success");
      load();
    } catch {
      toast("Erreur lors de la confirmation", "error");
    }
  };

  // NOUVEAU : à ne pas confondre avec handleDelete -- celui-ci NE supprime
  // PAS le document, juste la suggestion de remplacement (a_verifier /
  // candidat_suggere_id). Utilisé uniquement par le bouton 🗑 de l'onglet
  // "À vérifier", pour rejeter une correspondance sémantique jugée fausse
  // sans perdre le document lui-même.
  const handleRejectSuggestion = async (docId, nom) => {
    if (!window.confirm(`Rejeter la suggestion de remplacement pour "${nom}" ? Le document restera indexé.`)) return;
    try {
      await rejeterSuggestion(docId);
      toast("Suggestion rejetée", "success");
      load();
    } catch {
      toast("Erreur lors du rejet", "error");
    }
  };

  const openInline = async (doc) => {
    if (selected?.id === doc.id) { closeViewer(); return; }
    setSelected(doc);
    setPdfUrl(null);
    setPdfLoading(true);
    try {
      const token = localStorage.getItem("token");
      const res = await fetch(getDocumentFileUrl(doc.id), {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const blob = await res.blob();
      if (blobRef.current) URL.revokeObjectURL(blobRef.current);
      const url = URL.createObjectURL(blob);
      blobRef.current = url;
      setPdfUrl(url);
    } catch (e) {
      toast("Impossible de charger le PDF — vérifiez que le serveur est redémarré", "error");
      setSelected(null);
    } finally {
      setPdfLoading(false);
    }
  };

  const filtered = (viewMode === "all" ? docs : docsVerify).filter(d => {
    if (viewMode === "all" && filter !== "all" && d.categorie !== filter) return false;
    if (search && !d.nom?.toLowerCase().includes(search.toLowerCase())) return false;
    return true;
  });

  return (
    <div className="page-body docs-root">

      {/* ── Barre d'outils ── */}
      <div className="docs-toolbar">
        <div className="search-wrap">
          <span className="search-icon">🔍</span>
          <input
            className="form-input search-input"
            placeholder="Rechercher une circulaire…"
            value={search}
            onChange={e => setSearch(e.target.value)}
          />
        </div>
        <div className="filter-chips">
          <button className={`filter-chip ${viewMode === "all" ? "on" : ""}`} onClick={() => setViewMode("all")}>
            Toutes
          </button>
          <button className={`filter-chip ${viewMode === "verify" ? "on" : ""}`} onClick={() => setViewMode("verify")}>
            À vérifier {docsVerify.length > 0 && <span className="badge b-red" style={{marginLeft: 6}}>{docsVerify.length}</span>}
          </button>
          {viewMode === "all" && <div style={{ borderLeft: "1px solid #cbd5e1", margin: "0 8px", height: "24px" }} />}
          {viewMode === "all" && ["all", ...categories].map(c => (
            <button
              key={c}
              className={`filter-chip ${filter === c ? "on" : ""}`}
              onClick={() => setFilter(c)}
            >
              {c === "all" ? "Toutes Catégories" : c}
            </button>
          ))}
        </div>
      </div>

      {/* ── Layout principal ── */}
      <div className={`docs-layout ${selected ? "split" : ""}`}>

        {/* Liste des circulaires */}
        <div className="card docs-list-card">
          <div className="card-header">
            <span className="card-title">Circulaires ({filtered.length})</span>
            {selected && (
              <button className="btn btn-outline btn-sm" onClick={closeViewer}>
                ✕ Fermer
              </button>
            )}
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Fichier</th>
                  {!selected && viewMode === "all" && <><th>Réf.</th><th>Remplace</th><th>Catégorie</th><th>Date</th></>}
                  {!selected && viewMode === "verify" && <><th>Réf.</th><th>Suggéré</th></>}
                  {viewMode === "all" && <th>Validité</th>}
                  <th>Statut</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {(() => {
                  // CORRECTION : colSpan dynamique -- le tableau a un nombre
                  // de colonnes différent selon le mode (all/verify) et si un
                  // document est sélectionné (panneau PDF ouvert), donc un
                  // colSpan fixe à 6 était faux dans plusieurs cas.
                  let nbCols = 2; // Fichier + Statut
                  if (!selected && viewMode === "all") nbCols += 4;      // Réf. + Remplace + Catégorie + Date
                  if (!selected && viewMode === "verify") nbCols += 2;   // Réf. + Suggéré
                  if (viewMode === "all") nbCols += 1;                  // Validité
                  nbCols += 1; // colonne actions

                  if (loading) return <tr><td colSpan={nbCols} className="tbl-empty">Chargement…</td></tr>;
                  if (filtered.length === 0) return <tr><td colSpan={nbCols} className="tbl-empty">Aucune circulaire trouvée</td></tr>;
                  return null;
                })()}
                {!loading && filtered.length > 0 && filtered.map(d => (
                  <tr
                    key={d.id}
                    className={`doc-row ${selected?.id === d.id ? "doc-row-active" : ""}`}
                    onClick={() => openInline(d)}
                    title="Cliquer pour prévisualiser"
                  >
                    <td>
                      <div className="doc-cell">
                        <span className="pdf-icon">📄</span>
                        <span className="doc-name">{selected ? d.nom.slice(0, 22) + (d.nom.length > 22 ? "…" : "") : d.nom}</span>
                      </div>
                    </td>
                    {!selected && viewMode === "all" && (
                      <>
                        <td>{d.numero_reference || "—"}</td>
                        <td>
                          {/* Affiche quelle circulaire est remplacée
                              (ou, à défaut, par laquelle celle-ci a été
                              remplacée), ET/OU les modifications partielles
                              d'article -- les deux peuvent coexister sur un
                              même document (ex: remplace totalement une
                              circulaire ET modifie un article d'une autre),
                              donc chaque cas est vérifié indépendamment au
                              lieu d'un if/else qui n'en montrait qu'un seul. */}
                          {(() => {
                            const blocs = [];

                            if (d.remplace_numero_reference) {
                              blocs.push(
                                <div key="remplace" style={{ fontSize: 12 }} title={d.remplace_nom_fichier || ""}>
                                  <span className="badge b-navy">↻ {d.remplace_numero_reference}</span>
                                </div>
                              );
                            }
                            if (d.remplacee_par_numero_reference) {
                              blocs.push(
                                <div key="remplacee_par" style={{ fontSize: 12, color: "var(--text-muted)" }} title={d.remplacee_par_nom_fichier || ""}>
                                  Remplacée par {d.remplacee_par_numero_reference}
                                </div>
                              );
                            }
                            if (d.modifie_articles && d.modifie_articles.length > 0) {
                              d.modifie_articles.forEach((m, i) => {
                                blocs.push(
                                  <div key={`modifie-${i}`} style={{ fontSize: 12 }} title={m.nom_circulaire || (m.circulaire_en_base === false ? "Circulaire pas encore uploadée" : "")}>
                                    <span className={`badge ${m.circulaire_en_base === false ? "b-amber" : "b-navy"}`}>
                                      Art. {m.numero_article} → {m.ref_circulaire || "?"}
                                      {m.circulaire_en_base === false && " ⚠"}
                                    </span>
                                  </div>
                                );
                              });
                            }
                            if (d.modifie_par_articles && d.modifie_par_articles.length > 0) {
                              d.modifie_par_articles.forEach((m, i) => {
                                blocs.push(
                                  <div key={`modifie-par-${i}`} style={{ fontSize: 12, color: "var(--text-muted)" }} title={m.nom_circulaire || ""}>
                                    Art. {m.numero_article} modifié par {m.ref_circulaire || "?"}
                                  </div>
                                );
                              });
                            }

                            return blocs.length > 0 ? <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>{blocs}</div> : "—";
                          })()}
                        </td>
                        <td><span className="badge b-navy">{d.categorie}</span></td>
                        <td className="doc-date">{new Date(d.date).toLocaleDateString("fr-FR")}</td>
                      </>
                    )}
                    {!selected && viewMode === "verify" && (
                      <>
                        <td>{d.numero_reference || "—"}</td>
                        <td>
                          {d.candidat_suggere_nom ? (
                            <div style={{fontSize: 12}}>
                              <div style={{whiteSpace:"nowrap", overflow:"hidden", textOverflow:"ellipsis", maxWidth:"200px"}} title={d.candidat_suggere_nom}>
                                <strong>Rempl. :</strong> {d.candidat_suggere_nom}
                              </div>
                              {d.candidat_suggere_score && <div style={{color: "var(--text-muted)"}}>Score: {(d.candidat_suggere_score * 100).toFixed(0)}%</div>}
                            </div>
                          ) : "—"}
                        </td>
                      </>
                    )}
                    {viewMode === "all" && (
                      <td>
                        {d.statut_validite === "actif" ? <span className="badge b-green">Actif</span> : 
                         d.statut_validite === "expire" ? <span className="badge b-red">Expiré</span> : 
                         <span className="badge b-amber">{d.statut_validite || "—"}</span>}
                      </td>
                    )}
                    <td>
                      <span className={`badge ${d.statut === "indexed" ? "b-green" : d.statut === "error" ? "b-red" : "b-amber"}`}>
                        <span className="b-dot" />{d.statut}
                      </span>
                    </td>
                    <td>
                      <div style={{ display: "flex", gap: "6px" }}>
                        {viewMode === "verify" && d.candidat_suggere_id && (
                          <button
                            className="btn btn-primary btn-sm"
                            onClick={e => { e.stopPropagation(); handleConfirmReplace(d.id, d.candidat_suggere_id); }}
                            title="Confirmer le remplacement"
                            style={{ padding: "4px 8px" }}
                          >
                            ✓
                          </button>
                        )}
                        <button
                          className="btn btn-danger btn-sm"
                          onClick={e => {
                            e.stopPropagation();
                            // NOUVEAU : dans l'onglet "À vérifier", 🗑 rejette
                            // juste la suggestion (le document reste indexé).
                            // Dans l'onglet "Toutes", 🗑 supprime vraiment le
                            // document (fichier + Qdrant + base).
                            if (viewMode === "verify") {
                              handleRejectSuggestion(d.id, d.nom);
                            } else {
                              handleDelete(d.id, d.nom);
                            }
                          }}
                          title={viewMode === "verify" ? "Rejeter la suggestion" : "Supprimer"}
                        >
                          🗑
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Visionneuse PDF */}
        {selected && (
          <div className="pdf-panel">
            <div className="pdf-panel-header">
              <div className="pdf-panel-title">
                <span className="pdf-panel-icon">📄</span>
                <span className="pdf-panel-name">{selected.nom}</span>
                <span className="badge b-navy" style={{ marginLeft: 8 }}>{selected.categorie}</span>
              </div>
              <div className="pdf-panel-actions">
                <a
                  href={pdfUrl}
                  download={selected.nom}
                  className="btn btn-outline btn-sm"
                  style={{ textDecoration: "none" }}
                  title="Télécharger"
                >
                  ⬇ Télécharger
                </a>
                <button className="pdf-panel-close" onClick={closeViewer} title="Fermer">✕</button>
              </div>
            </div>

            <div className="pdf-panel-body">
              {pdfLoading ? (
                <div className="pdf-loader">
                  <div className="pdf-spinner" />
                  <p>Chargement du document…</p>
                </div>
              ) : pdfUrl ? (
                <iframe
                  src={pdfUrl + "#toolbar=1&navpanes=0"}
                  title={selected.nom}
                  className="pdf-iframe"
                />
              ) : null}
            </div>
          </div>
        )}

      </div>
    </div>
  );
}