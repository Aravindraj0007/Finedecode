/**
 * Chips under the composer: PDF upload progress, active PDF scope, recorded voice note.
 * The container is always rendered so screen readers announce changes to it.
 */
export default function UploadStatus({ uploadingName, scopedDocument, onRemovePdf, removingPdf, audioFile, onClearAudio }) {
  return (
    <div className="status-chips" role="status" aria-live="polite">
      {uploadingName && (
        <span className="chip chip-busy">
          <span className="spinner" aria-hidden="true" />
          <span>Reading {uploadingName}… questions can be sent when it is ready.</span>
        </span>
      )}
      {scopedDocument && (
        <span className="chip chip-scope">
          <span>Answering only from: <strong>{scopedDocument.filename || scopedDocument.document_name}</strong></span>
          <button type="button" className="chip-action" onClick={onRemovePdf} disabled={removingPdf}>
            {removingPdf ? 'Removing…' : 'Remove PDF'}
          </button>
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
