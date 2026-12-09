import { Fragment, useEffect, useRef, useState } from "react";
import ensicaenLogo from "./assets/logo-ensicaen.svg";

async function api(path, options = {}) {
  const response = await fetch(path, { credentials: "same-origin", ...options });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || "Request failed. Please try again.");
  }
  return response.status === 204 ? null : response.json();
}

function displayName(filename) {
  return filename.replace(/\.[^.]+$/, "");
}

export default function App() {
  const [documents, setDocuments] = useState([]);
  const [uploadTypes, setUploadTypes] = useState([]);
  const [authenticated, setAuthenticated] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [showLogin, setShowLogin] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [editName, setEditName] = useState("");
  const [dropPosition, setDropPosition] = useState(null);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [draggedId, setDraggedId] = useState(null);
  const fileInput = useRef(null);
  const renameInput = useRef(null);

  useEffect(() => {
    Promise.all([api("/api/documents"), api("/api/auth/me"), api("/api/upload-types")])
      .then(([docs, auth, types]) => {
        setDocuments(docs);
        setAuthenticated(auth.authenticated);
        setUploadTypes(types);
      })
      .catch((cause) => setError(cause.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (editingId !== null) renameInput.current?.focus();
  }, [editingId]);

  async function handleLogin(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      await api("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          password: form.get("password"),
        }),
      });
      setAuthenticated(true);
      setShowLogin(false);
      setMessage("Admin mode enabled.");
    } catch (cause) {
      setError(cause.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleLogout() {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await api("/api/auth/logout", { method: "POST" });
      setAuthenticated(false);
    } catch (cause) {
      setError(cause.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleUpload(event) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const file = fileInput.current?.files?.[0];
    if (!file) return;

    setBusy(true);
    setError("");
    setMessage("");
    const body = new FormData();
    body.append("file", file);
    try {
      const document = await api("/api/documents", { method: "POST", body });
      setDocuments((current) => [...current, document]);
      formElement.reset();
      setMessage("File uploaded.");
    } catch (cause) {
      setError(cause.message);
    } finally {
      setBusy(false);
    }
  }

  function beginRename(document) {
    setEditingId(document.id);
    setEditName(document.filename);
    setError("");
    setMessage("");
  }

  async function handleRename(event, document) {
    event.preventDefault();
    const trimmedName = editName.trim();
    if (!trimmedName) {
      setError("Enter a file name.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const renamed = await api(`/api/documents/${document.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: trimmedName }),
      });
      setDocuments((current) =>
        current.map((item) => item.id === renamed.id ? { ...item, filename: renamed.filename } : item),
      );
      setEditingId(null);
      setMessage("File renamed.");
    } catch (cause) {
      setError(cause.message);
    } finally {
      setBusy(false);
    }
  }

  async function saveDocumentOrder(reordered) {
    setBusy(true);
    setError("");
    try {
      await api("/api/documents/order", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ document_ids: reordered.map((document) => document.id) }),
      });
      setDocuments(reordered);
    } catch (cause) {
      setError(cause.message);
    } finally {
      setBusy(false);
    }
  }

  function moveDocument(index, offset) {
    const targetIndex = index + offset;
    if (targetIndex < 0 || targetIndex >= documents.length) return;
    const reordered = [...documents];
    [reordered[index], reordered[targetIndex]] = [reordered[targetIndex], reordered[index]];
    return saveDocumentOrder(reordered);
  }

  function handleDragStart(event, document) {
    event.dataTransfer.effectAllowed = "move";
    event.dataTransfer.setData("text/plain", String(document.id));
    setDraggedId(document.id);
  }

  function isAfterDrop(event, element) {
    const rect = element.getBoundingClientRect();
    const columns = getComputedStyle(element.parentElement).gridTemplateColumns.split(" ").length;
    return columns > 1
      ? event.clientX > rect.left + rect.width / 2
      : event.clientY > rect.top + rect.height / 2;
  }

  function handleDragOver(event, document) {
    if (draggedId === null || draggedId === document.id || busy) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = "move";
    setDropPosition({
      id: document.id,
      after: isAfterDrop(event, event.currentTarget),
    });
  }

  function handleDrop(event, targetDocument, afterOverride) {
    event.preventDefault();
    const sourceId = Number(event.dataTransfer.getData("text/plain"));
    const sourceIndex = documents.findIndex((document) => document.id === sourceId);
    const targetIndex = documents.findIndex((document) => document.id === targetDocument.id);
    const after = afterOverride ?? isAfterDrop(event, event.currentTarget);
    setDraggedId(null);
    setDropPosition(null);

    if (sourceIndex < 0 || targetIndex < 0 || sourceId === targetDocument.id) return;

    const reordered = [...documents];
    const [movingDocument] = reordered.splice(sourceIndex, 1);
    const adjustedTargetIndex = reordered.findIndex((document) => document.id === targetDocument.id);
    reordered.splice(adjustedTargetIndex + (after ? 1 : 0), 0, movingDocument);
    if (reordered.every((document, index) => document.id === documents[index].id)) return;
    return saveDocumentOrder(reordered);
  }

  function renderDropPreview(targetDocument, after) {
    const draggedDocument = documents.find((document) => document.id === draggedId);
    if (!draggedDocument) return null;
    return (
      <div
        className="pdf-entry drop-preview"
        key={`preview-${targetDocument.id}-${after ? "after" : "before"}`}
        aria-hidden="true"
        onDragOver={(event) => {
          event.preventDefault();
          event.dataTransfer.dropEffect = "move";
        }}
        onDrop={(event) => handleDrop(event, targetDocument, after)}
      >
        <div className="pdf-block">
          <span>{displayName(draggedDocument.filename)}</span>
          <span className="drop-preview-label">Drop position</span>
        </div>
      </div>
    );
  }

  async function handleDelete(document) {
    if (!window.confirm(`Delete "${displayName(document.filename)}"?`)) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await api(`/api/documents/${document.id}`, { method: "DELETE" });
      setDocuments((current) => current.filter((item) => item.id !== document.id));
      setMessage("File deleted.");
    } catch (cause) {
      setError(cause.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <img className="brand-logo" src={ensicaenLogo} alt="ENSICAEN" />
          <span className="brand-divider" aria-hidden="true" />
          <span className="brand-section">FILE LIBRARY</span>
        </div>
        {authenticated ? (
          <button className="text-button" onClick={handleLogout} disabled={busy}>Sign out</button>
        ) : (
          <button
            className="text-button"
            onClick={() => { setShowLogin((visible) => !visible); setError(""); }}
          >
            {showLogin ? "Close" : "Admin access"}
          </button>
        )}
      </header>

      <main>
        <div className="page-heading">
          <div>
            <p className="eyebrow">COURSE MATERIALS</p>
            <h1>File library</h1>
          </div>
          {authenticated && <span className="admin-indicator">ADMIN MODE</span>}
        </div>

        {showLogin && !authenticated && (
          <form className="login-panel" onSubmit={handleLogin}>
            <label>
              <span>Admin password</span>
              <input name="password" type="password" autoComplete="current-password" required autoFocus />
            </label>
            <button className="action-button action-primary" disabled={busy}>
              {busy ? "Checking…" : "Unlock admin"}
            </button>
          </form>
        )}

        {authenticated && (
          <form className="upload-panel" onSubmit={handleUpload}>
            <input
              ref={fileInput}
              type="file"
              accept={uploadTypes.flatMap((type) => type.extensions).join(",")}
              required
              aria-label="Choose a file"
            />
            <button className="action-button action-primary" disabled={busy}>
              {busy ? "Please wait…" : "Add file"}
            </button>
          </form>
        )}

        {(error || message) && (
          <div className={`feedback ${error ? "feedback-error" : ""}`} role="status">
            <span>{error || message}</span>
            <button onClick={() => { setError(""); setMessage(""); }} aria-label="Dismiss">×</button>
          </div>
        )}

        {loading ? (
          <p className="empty-state">Loading files…</p>
        ) : documents.length === 0 ? (
          <p className="empty-state">No files available.</p>
        ) : (
          <>
            {authenticated && <p className="reorder-hint">Drag a file name to change its order.</p>}
            <section className="pdf-grid" aria-label="Available files">
              {documents.map((document, index) => {
                const isDropTarget = dropPosition?.id === document.id;
                const previewBefore = isDropTarget && !dropPosition.after;
                const previewAfter = isDropTarget && dropPosition.after;
                return (
                  <Fragment key={document.id}>
                    {previewBefore && renderDropPreview(document, false)}
                    <article
                      className={`pdf-entry${draggedId === document.id ? " is-dragged" : ""}${isDropTarget ? (dropPosition.after ? " drop-after" : " drop-before") : ""}`}
                      onDragOver={(event) => handleDragOver(event, document)}
                      onDrop={(event) => handleDrop(event, document)}
                    >
                      {editingId === document.id ? (
                        <form className="rename-form" onSubmit={(event) => handleRename(event, document)}>
                          <label className="sr-only" htmlFor={`rename-${document.id}`}>File name</label>
                          <input
                            ref={renameInput}
                            id={`rename-${document.id}`}
                            value={editName}
                            onChange={(event) => setEditName(event.target.value)}
                            maxLength={251}
                            required
                          />
                          <button className="action-button action-primary" disabled={busy}>Save</button>
                          <button className="action-button" type="button" onClick={() => setEditingId(null)}>Cancel</button>
                        </form>
                      ) : (
                        <>
                          {authenticated ? (
                            <button
                              className="pdf-block pdf-drag-target"
                              type="button"
                              draggable={!busy && editingId === null}
                              aria-label={`Drag ${displayName(document.filename)} to reorder`}
                              title="Drag to reorder"
                              disabled={busy || editingId !== null}
                              onDragStart={(event) => handleDragStart(event, document)}
                              onDragEnd={() => { setDraggedId(null); setDropPosition(null); }}
                            >
                              {displayName(document.filename)}
                            </button>
                          ) : (
                            <a className="pdf-block" href={`/api/documents/${document.id}/download`}>
                              {displayName(document.filename)}
                            </a>
                          )}
                          {authenticated && (
                            <div className="pdf-actions">
                              <button
                                className="action-button"
                                aria-label={`Move ${displayName(document.filename)} up`}
                                title="Move up"
                                onClick={() => moveDocument(index, -1)}
                                disabled={busy || index === 0}
                              >↑</button>
                              <button
                                className="action-button"
                                aria-label={`Move ${displayName(document.filename)} down`}
                                title="Move down"
                                onClick={() => moveDocument(index, 1)}
                                disabled={busy || index === documents.length - 1}
                              >↓</button>
                              <button className="action-button" onClick={() => beginRename(document)} disabled={busy}>Rename</button>
                              <button className="action-button action-danger" onClick={() => handleDelete(document)} disabled={busy}>Delete</button>
                            </div>
                          )}
                        </>
                      )}
                    </article>
                    {previewAfter && renderDropPreview(document, true)}
                  </Fragment>
                );
              })}
            </section>
          </>
        )}
      </main>
    </div>
  );
}
