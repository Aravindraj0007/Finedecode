/** Chips under the composer: PDF upload progress, active PDF scope, recorded voice note. */
export default function UploadStatus({ uploadingName, scopedDocument, onClearScope, audioFile, onClearAudio }) {
  if (!uploadingName && !scopedDocument && !audioFile) return null
  return (
    <div className="status-chips" aria-live="polite">
      {uploadingName && (
        <span className="chip chip-busy">
          <span className="spinner" aria-hidden="true" />
          Reading {uploadingName}…
        </span>
      )}
      {scopedDocument && (
        <span className="chip chip-scope">
          <span>Searching only: <strong>{scopedDocument.filename || scopedDocument.document_name}</strong></span>
          <button type="button" className="chip-remove" onClick={onClearScope} aria-label="Stop searching only this PDF">×</button>
        </span>
      )}
      {audioFile && (
        <span className="chip chip-voice">
          <span>Voice note ready</span>
          <button type="button" className="chip-remove" onClick={onClearAudio} aria-label="Discard voice note">×</button>
        </span>
      )}
    </div>
  )
}
