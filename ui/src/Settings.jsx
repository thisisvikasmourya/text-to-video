import { useEffect, useState } from 'react'
import { Eye, EyeOff } from 'lucide-react'
import { api } from './api.js'
import { Popup, Row } from './controls.jsx'

const Message = ({ note }) => note ? <span className={note.ok ? 'good' : 'error'} role={note.ok ? 'status' : 'alert'}>{note.text}</span> : null
const split = (ref) => (ref.includes('::') ? ref.split(/::(.*)/s).slice(0, 2) : ['ollama', ref])

// Runs a save or test and keeps its message
function useTask() {
  const [note, setNote] = useState(null)
  const [working, setWorking] = useState('')
  const run = async (name, fn) => {
    setWorking(name); setNote(null)
    try { setNote({ ok: true, text: await fn() }) }
    catch (e) { setNote({ ok: false, text: e.message }) }
    finally { setWorking('') }
  }
  return { note, setNote, working, run }
}

function KeyForm({ label, hint, url, optional, onSave, onRemove, onCancel }) {
  const [key, setKey] = useState('')
  const [address, setAddress] = useState(url || '')
  const [visible, setVisible] = useState(false)
  const { note, setNote, working, run } = useTask()
  const ready = (key.trim() || optional) && (url === undefined || address.trim())
  return (
    <form className="keyform" autoComplete="off" onSubmit={(e) => {
      e.preventDefault()
      if (ready && !working) run('save', async () => { const text = await onSave(key, address); setKey(''); setVisible(false); return text })
    }}>
      {url !== undefined && (
        <input className="field" aria-label="Service address" placeholder="https://api.example.com/v1" spellCheck={false} value={address}
          onChange={(e) => { setAddress(e.target.value); setNote(null) }} />
      )}
      <span className="secret">
        <input type={visible ? 'text' : 'password'} aria-label={label} placeholder={optional ? 'API key, if it needs one' : 'Paste the key'} autoComplete="new-password" spellCheck={false}
          value={key} onChange={(e) => { setKey(e.target.value); setNote(null) }} />
        <button type="button" aria-label={visible ? 'Hide key' : 'Show key'} onClick={() => setVisible(!visible)}>{visible ? <EyeOff size={15} /> : <Eye size={15} />}</button>
      </span>
      <div className="foot">
        {note ? <Message note={note} /> : <span className="muted">{hint}</span>}
        {onRemove && <button type="button" className="btn" disabled={!!working} onClick={() => run('remove', onRemove)}>Remove</button>}
        {onCancel && <button type="button" className="btn" onClick={onCancel}>Cancel</button>}
        <button className="btn primary" disabled={!ready || !!working}>{working === 'save' ? 'Checking…' : 'Check and Save'}</button>
      </div>
    </form>
  )
}

function ModelPicker({ title, note, value, models, services, vision, onChange }) {
  const [provider, id] = split(value)
  const list = models.filter((m) => !vision || m.vision !== false)
  const [typing, setTyping] = useState(false)
  const known = list.some((m) => m.ref === value)
  const groups = [{ id: 'ollama', name: 'Ollama, on this Mac' }, ...services.filter((s) => s.connected)].map((g) => ({
    label: g.name,
    options: [
      ...list.filter((m) => m.provider === g.id).map((m) => ({ id: m.ref, label: m.label })),
      ...(g.id === 'ollama' ? [] : [{ id: `type:${g.id}`, label: 'Type a model ID…' }]),
    ],
  })).filter((g) => g.options.length)
  if (!known && !typing) groups.unshift({ id: value, label: id || value })
  return (
    <>
      <Row title={title} note={note}>
        <Popup label={title} value={typing ? `type:${provider}` : value} options={groups} onChange={(v) => {
          if (v.startsWith('type:')) { setTyping(true); onChange(v.slice(5) + '::') } else { setTyping(false); onChange(v) }
        }} />
      </Row>
      {typing && (
        <div className="typed"><input className="field" autoFocus aria-label={`${title} ID`} placeholder="Model ID, as the service writes it" spellCheck={false}
          value={id} onChange={(e) => onChange(`${provider}::${e.target.value.trim()}`)} /></div>
      )}
    </>
  )
}

export default function Settings({ busy, onChanged }) {
  const [s, setS] = useState(null)
  const [loadError, setLoadError] = useState('')
  const [models, setModels] = useState(null)
  const [open, setOpen] = useState('')
  const { note, setNote, working, run } = useTask()

  const load = (reset) => api('/settings').then((d) => {
    setS(d); setLoadError('')
    setModels((m) => (reset || !m ? { script_model: d.script_model, photo_model: d.photo_model } : m))
  }).catch((e) => setLoadError(e.message))
  useEffect(() => { load(true) }, [])
  if (!s) return <div className="page narrow"><h1>Settings</h1>{loadError ? <p className="error" role="alert">{loadError}</p> : <p className="muted">Loading models…</p>}</div>

  const chosen = [models.script_model, models.photo_model]
  const usable = chosen.every((ref) => {
    const [p, id] = split(ref)
    return id && (p === 'ollama' ? s.models.some((m) => m.ref === ref) : s.providers.some((x) => x.id === p && x.connected))
  })
  const changed = chosen[0] !== s.script_model || chosen[1] !== s.photo_model
  const usesOllama = chosen.some((r) => split(r)[0] === 'ollama')
  const online = chosen.some((r) => split(r)[0] !== 'ollama' || s.models.some((m) => m.ref === r && m.cloud))
  const pick = (x) => { setModels({ ...models, ...x }); setNote(null) }

  const test = () => run('test', async () => {
    const parts = []
    for (const [name, model, vision] of [['Script', chosen[0], false], ['Photo', chosen[1], true]]) {
      const r = await api('/settings/test-model', 'POST', { model, vision }).catch((e) => { throw new Error(`${name} model: ${e.message}`) })
      parts.push(`${name} ${r.seconds.toFixed(1)}s`)
    }
    return `Both models work (${parts.join(', ')})`
  })
  const save = () => run('save', async () => {
    await api('/settings/models', 'PUT', models)
    setS({ ...s, ...models }); onChanged()
    return busy ? 'Saved. It applies to the next video' : 'Saved'
  })

  return (
    <div className="page narrow settings">
      <h1>Settings</h1>
      <h2>Models</h2>
      <section className="group">
        <ModelPicker title="Script model" note="Writes the narration" value={chosen[0]} models={s.models} services={s.providers} onChange={(script_model) => pick({ script_model })} />
        <ModelPicker vision title="Photo model" note="Must be able to see images" value={chosen[1]} models={s.models} services={s.providers} onChange={(photo_model) => pick({ photo_model })} />
        {usesOllama && s.ollama_error && <p className="inform error" role="alert">{s.ollama_error}</p>}
        {online && <p className="inform muted">Online models receive your topic, script and photo previews, and the service may charge you for them.</p>}
        <div className="foot">
          <Message note={note} />
          {usesOllama && s.ollama_error && <button className="btn" onClick={() => load()}>Try Again</button>}
          <button className="btn" disabled={!usable || !!working || (busy && usesOllama)} onClick={test}>{working === 'test' ? 'Testing…' : 'Test'}</button>
          <button className="btn primary" disabled={!changed || !usable || !!working} onClick={save}>Save</button>
        </div>
      </section>

      <h2>Online AI</h2>
      <section className="group services">
        {s.providers.map((p) => (
          <div key={p.id} className="service">
            <Row title={p.name} note={p.error || (p.connected ? (p.key_end ? `Key ends in ${p.key_end}` : 'Connected') : p.id === 'custom' ? 'Any OpenAI-compatible service, such as Groq, Mistral or LM Studio' : 'Not connected')}>
              <span className="state">
                {p.connected && <i className={p.error ? 'bad' : 'ok'} aria-hidden="true" />}
                <button className="btn" aria-expanded={open === p.id} onClick={() => setOpen(open === p.id ? '' : p.id)}>{open === p.id ? 'Close' : p.connected ? 'Change' : 'Connect'}</button>
              </span>
            </Row>
            {open === p.id && (
              <KeyForm key={p.id + p.connected} label={`${p.name} API key`} optional={p.id === 'custom'} url={p.id === 'custom' ? p.url : undefined}
                hint={p.keys ? <>Get a key at <a href={p.keys} target="_blank" rel="noreferrer">{new URL(p.keys).hostname}</a></> : 'The address usually ends in /v1'}
                onSave={async (key, url) => {
                  const r = await api('/settings/providers/' + p.id, 'PUT', { key, url })
                  await load(); onChanged()
                  setNote({ ok: true, text: `${p.name} connected${r.models ? ` with ${r.models} models` : ''}. Choose its model above` })
                  setOpen('')
                  return 'Saved'
                }}
                onRemove={p.connected ? async () => {
                  await api('/settings/providers/' + p.id, 'DELETE')
                  if (chosen.some((r) => split(r)[0] === p.id)) setModels({ script_model: s.script_model, photo_model: s.photo_model })
                  await load(); onChanged(); setOpen('')
                  return 'Removed'
                } : undefined} />
            )}
          </div>
        ))}
      </section>

      <h2>Unsplash</h2>
      <section className="group services">
        <div className="service">
          <Row title="Access Key" note={s.key_end ? `Key ends in ${s.key_end}` : 'No key yet'}>
            <span className="state">
              {s.key_end && <i className="ok" aria-hidden="true" />}
              <button className="btn" aria-expanded={open === 'unsplash'} onClick={() => setOpen(open === 'unsplash' ? '' : 'unsplash')}>{open === 'unsplash' ? 'Close' : s.key_end ? 'Change' : 'Connect'}</button>
            </span>
          </Row>
          {open === 'unsplash' && (
            <KeyForm label="Unsplash Access Key" hint="Use the Access Key, not the Secret Key" onSave={async (key) => {
              const d = await api('/settings/key', 'PUT', { key })
              setS({ ...s, key_end: d.key_end }); onChanged()
              return `Key works and is saved${d.left ? `. ${d.left} requests left this hour` : ''}`
            }} />
          )}
        </div>
      </section>
      <p className="muted private">Keys are stored only on this Mac, in .env. This page never receives a saved key.</p>
    </div>
  )
}
