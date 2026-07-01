import { useState, useEffect, useRef } from "react";
import { getDocuments, deleteDocument, getDocumentFileUrl, getCategories } from "../api";
import "../css/DocumentsPage.css";

export default function DocumentsPage({ toast }) {
  const [docs,       setDocs]       = useState([]);
  const [categories, setCategories] = useState([]);
  const [filter,     setFilter]     = useState("all");
  const [search,     setSearch]     = useState("");
  const [loading,    setLoading]    = useState(true);
  const [selected,   setSelected]   = useState(null);
  const [pdfUrl,     setPdfUrl]     = useState(null);
  const [pdfLoading, setPdfLoading] = useState(false);
  const blobRef = useRef(null);

  const load = () => {
    setLoading(true);
    
    Promise.all([getDocuments(), getCategories()])
      .then(([documentsData, categoriesData]) => {
        setDocs(documentsData);
        setCategories(categoriesData.map(c => c.name));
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

  const filtered = docs.filter(d => {
    if (filter !== "all" && d.categorie !== filter) return false;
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
          {["all", ...categories].map(c => (
            <button
              key={c}
              className={`filter-chip ${filter === c ? "on" : ""}`}
              onClick={() => setFilter(c)}
            >
              {c === "all" ? "Toutes" : c}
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
                  {!selected && <><th>Catégorie</th><th>Date</th><th>Chunks</th></>}
                  <th>Statut</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {loading ? (
                  <tr><td colSpan={6} className="tbl-empty">Chargement…</td></tr>
                ) : filtered.length === 0 ? (
                  <tr><td colSpan={6} className="tbl-empty">Aucune circulaire trouvée</td></tr>
                ) : filtered.map(d => (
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
                    {!selected && (
                      <>
                        <td><span className="badge b-navy">{d.categorie}</span></td>
                        <td className="doc-date">{new Date(d.date).toLocaleDateString("fr-FR")}</td>
                        <td className="doc-chunks">{d.chunks > 0 ? d.chunks : "—"}</td>
                      </>
                    )}
                    <td>
                      <span className={`badge ${d.statut === "indexed" ? "b-green" : d.statut === "error" ? "b-red" : "b-amber"}`}>
                        <span className="b-dot" />{d.statut}
                      </span>
                    </td>
                    <td>
                      <button
                        className="btn btn-danger btn-sm"
                        onClick={e => { e.stopPropagation(); handleDelete(d.id, d.nom); }}
                        title="Supprimer"
                      >
                        🗑
                      </button>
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
