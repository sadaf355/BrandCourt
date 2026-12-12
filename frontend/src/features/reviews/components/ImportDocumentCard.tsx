import { useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { FileUp } from 'lucide-react'
import { teamApi } from '../../../lib/teamApi'
import { useToast } from '../../../components/common/Toast'

const CHANNELS = ['website', 'instagram', 'facebook', 'linkedin', 'email', 'paid_ad', 'packaging', 'other']

/** Create a review item from a PDF, Word or text file instead of pasting its text. */
export function ImportDocumentCard() {
  const navigate = useNavigate()
  const { showToast } = useToast()
  const input = useRef<HTMLInputElement>(null)
  const [channel, setChannel] = useState('website')
  const [busy, setBusy] = useState(false)

  async function onFile(file: File | undefined) {
    if (!file) return
    setBusy(true)
    try {
      const created = await teamApi.importDocument(file, { channel })
      showToast(`Imported ${created.characters.toLocaleString()} characters. Run the check when you are ready.`, 'success')
      navigate(`/app/reviews/${created.id}`)
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Could not import this document.', 'error')
    } finally {
      setBusy(false)
      if (input.current) input.current.value = ''
    }
  }

  return (
    <section className="import-card" aria-labelledby="import-doc-title">
      <div>
        <h2 id="import-doc-title"><FileUp size={16} aria-hidden="true" /> Import from a document</h2>
        <p className="muted-copy">Upload a .pdf, .docx or .txt file (up to 2 MB, text only). Scanned PDFs are not read.</p>
      </div>
      <div className="import-card__controls">
        <label className="field-label">Channel
          <select value={channel} onChange={(e) => setChannel(e.target.value)} disabled={busy}>
            {CHANNELS.map((c) => <option key={c} value={c}>{c.replace('_', ' ')}</option>)}
          </select>
        </label>
        <button type="button" className="secondary-button" onClick={() => input.current?.click()} disabled={busy}>
          {busy ? 'Importing…' : 'Choose file'}
        </button>
        <input ref={input} type="file" accept=".pdf,.docx,.txt" hidden onChange={(e) => void onFile(e.target.files?.[0])} aria-label="Document to import" />
      </div>
    </section>
  )
}
