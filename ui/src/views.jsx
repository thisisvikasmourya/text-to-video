import { useEffect, useState } from 'react'
import { Check, ChevronRight, Download, Film, FolderOpen, Plus, RotateCcw, Trash2, Undo2 } from 'lucide-react'
import { api, progress, STEPS, voicesFor } from './api.js'
import { Popup, Row, Segmented, Slider, Switch } from './controls.jsx'

const FORMATS = [['both', 'Both'], ['reel', 'Reel 9:16'], ['wide', 'Wide 16:9']]

function VideoSettings({ value, set, status, lang }) {
  return (
    <>
      <Row title="Format"><Segmented label="Format" value={value.format} options={FORMATS} onChange={(format) => set({ format })} /></Row>
      <Row title="Voice"><Popup label="Voice" value={value.voice} options={voicesFor(status.voices, lang)} onChange={(voice) => set({ voice })} /></Row>
      <Row title="Speaking speed"><Slider label="Speaking speed" min={0.7} max={1.5} step={0.05} value={value.speed} onChange={(speed) => set({ speed })} format={(v) => `${v.toFixed(2)}×`} /></Row>
      <Row title="Captions"><Switch label="Captions" checked={value.captions} onChange={(captions) => set({ captions })} /></Row>
    </>
  )
}

export function NewVideo({ status, busy, onStart }) {
  const [f, setF] = useState({ topic: '', seconds: 45, lang: 'en', format: 'both', voice: status.defaults.en, speed: 1, captions: true })
  const set = (x) => setF((old) => ({ ...old, ...x }))
  const [sending, setSending] = useState(false)
  const ready = f.topic.trim().length > 1 && !busy && !sending
  const go = async (script_only) => {
    setSending(true)
    try { await onStart('/videos', { ...f, topic: f.topic.trim(), script_only }) } finally { setSending(false) }
  }
  const photos = Math.max(3, Math.min(10, Math.round(f.seconds / 7))) * 2 * (f.format === 'both' ? 2 : 1)
  return (
    <form className="page narrow" onSubmit={(e) => { e.preventDefault(); if (ready) go(false) }}>
      <h1>New Video</h1>
      <textarea className="topic" autoFocus rows={3} maxLength={500} aria-label="Topic" placeholder="What is your video about?"
        value={f.topic} onChange={(e) => set({ topic: e.target.value })}
        onKeyDown={(e) => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey) && ready) go(false) }} />
      <section className="group">
        <Row title="Language">
          <Segmented label="Language" value={f.lang} options={[['en', 'English'], ['hi', 'हिन्दी']]} onChange={(lang) => set({ lang, voice: status.defaults[lang] })} />
        </Row>
        <Row title="Length" note={`About ${photos} of 50 Unsplash requests per hour`}>
          <Slider label="Length" min={15} max={90} step={5} value={f.seconds} onChange={(seconds) => set({ seconds })} format={(v) => `${v} sec`} />
        </Row>
      </section>
      <section className="group"><VideoSettings value={f} set={set} status={status} lang={f.lang} /></section>
      <div className="actions">
        <span className="muted">{busy ? 'A video is being made' : status.script_model === status.photo_model ? `Using ${status.script_model}` : `Script: ${status.script_model} · Photos: ${status.photo_model}`}</span>
        <button type="button" className="btn" disabled={!ready} onClick={() => go(true)}>Write Script Only</button>
        <button className="btn primary" disabled={!ready}>Create Video</button>
      </div>
    </form>
  )
}

export function Progress({ job, onCancel, onOpen, onDismiss }) {
  const [details, setDetails] = useState(false)
  const { step, fraction } = progress(job)
  const running = job.state === 'running'
  const error = job.state === 'failed' ? [...job.lines].reverse().find((l) => l.trim()) || 'The process stopped' : ''
  const heading = { running: 'Making your video', done: 'Finished', failed: 'Could not finish', cancelled: 'Cancelled' }[job.state]
  const time = `${Math.floor(job.seconds / 60)}:${String(Math.floor(job.seconds % 60)).padStart(2, '0')}`
  return (
    <div className="page narrow">
      <h1>{heading}</h1>
      <p className="muted">{job.title}</p>
      <section className="group pad">
        <div className="bar" role="progressbar" aria-valuenow={Math.round(fraction * 100)} aria-valuemin={0} aria-valuemax={100}>
          <i className={running ? 'live' : ''} style={{ width: `${fraction * 100}%` }} />
        </div>
        <ol className="steps">
          {STEPS.map((s, i) => (
            <li key={s} className={i < step ? 'done' : i === step && running ? 'now' : ''}>
              <span>{i < step ? <Check size={13} strokeWidth={3} /> : i + 1}</span>{s}
            </li>
          ))}
          <li className="time">{time}</li>
        </ol>
      </section>
      {error && <p className="error" role="alert">{error}</p>}
      {/broken pipe|runner/.test(error) && <p className="muted">Quit and restart Ollama, then try again.</p>}
      <button className="disclose" aria-expanded={details} onClick={() => setDetails(!details)}><ChevronRight size={14} /> Details</button>
      {details && <pre className="log">{job.lines.join('\n') || 'Starting…'}</pre>}
      <div className="actions">
        {running
          ? <button className="btn" onClick={onCancel}>Cancel</button>
          : <>
              <button className="btn" onClick={onDismiss}>New Video</button>
              {job.project && <button className="btn primary" onClick={() => onOpen(job.project)}>Open Project</button>}
            </>}
      </div>
    </div>
  )
}

export function Project({ id, status, busy, onStart, onError, onSaved, onDirty }) {
  const [p, setP] = useState(null)
  const [draft, setDraft] = useState(null)
  const [settings, setSettings] = useState(null)
  const [shown, setShown] = useState('reel')
  const [sending, setSending] = useState(false)

  useEffect(() => {
    let alive = true
    api('/projects/' + id).then((d) => {
      if (!alive) return
      setP(d)
      setDraft({ title: d.title, scenes: d.scenes })
      setSettings(d.settings)
      setShown(d.videos.wide ? 'wide' : 'reel')
    }).catch((e) => alive && onError(e.message))
    return () => { alive = false }
  }, [id])

  const plain = (s) => JSON.stringify([s.title, s.scenes.map((x) => [x.narration, x.image_query])])
  const changed = !!p && plain(draft) !== plain(p)
  useEffect(() => { onDirty(changed); return () => onDirty(false) }, [changed])
  if (!p) return <div className="page" aria-busy="true" />

  const valid = draft.title.trim() && draft.scenes.length > 0 && draft.scenes.every((s) => s.narration.trim() && s.image_query.trim())
  const made = Object.keys(p.videos).filter((k) => p.videos[k])
  const edit = (i, x) => setDraft({ ...draft, scenes: draft.scenes.map((s, n) => (n === i ? { ...s, ...x } : s)) })

  const save = async () => {
    const body = {
      title: draft.title.trim(),
      scenes: draft.scenes.map((s) => ({ narration: s.narration.trim(), image_query: s.image_query.trim() })),
    }
    await api(`/projects/${id}/script`, 'PUT', body)
    const fresh = await api('/projects/' + id)
    setP(fresh)
    setDraft({ title: fresh.title, scenes: fresh.scenes })
    onSaved()
  }
  const run = async (fn) => {
    setSending(true)
    try { await fn() } catch (e) { onError(e.message) } finally { setSending(false) }
  }
  const build = () => run(async () => {
    if (changed) await save()
    await onStart(`/projects/${id}/build`, settings)
  })

  return (
    <div className="page">
      <header className="title">
        <input className="name" aria-label="Title" value={draft.title} onChange={(e) => setDraft({ ...draft, title: e.target.value })} />
        <div className="capsule glass">
          <button title="Show in Finder" aria-label="Show in Finder" onClick={() => run(() => api(`/projects/${id}/reveal`, 'POST'))}><FolderOpen size={17} /></button>
          {p.videos[shown] && <a title="Download" aria-label="Download" href={p.videos[shown]} download={`${p.title}-${shown}.mp4`}><Download size={17} /></a>}
        </div>
      </header>
      <div className="split">
        <div className="left">
          {made.length > 1 && <Segmented label="Show" value={shown} options={[['wide', 'Wide'], ['reel', 'Reel']]} onChange={setShown} />}
          {p.videos[shown]
            ? <video key={p.videos[shown]} className={'player ' + shown} src={p.videos[shown]} controls playsInline preload="metadata" />
            : <div className="player empty"><Film size={34} strokeWidth={1.4} /><span>No video yet</span></div>}
          <section className="group"><VideoSettings value={settings} set={(x) => setSettings({ ...settings, ...x })} status={status} lang={p.lang} /></section>
          {p.credits && <details className="credits"><summary>Photo credits</summary><pre>{p.credits}</pre></details>}
        </div>
        <div className="scenes">
          <h2>Scenes</h2>
          {draft.scenes.map((s, i) => {
            const img = s.photos && (s.photos.wide || s.photos.reel)
            return (
              <article className="scene group" key={i}>
                <div className="shot">{img ? <img src={img} alt="" loading="lazy" /> : <Film size={20} strokeWidth={1.4} />}<span>{i + 1}</span></div>
                <div className="fields">
                  <textarea aria-label={`Scene ${i + 1} narration`} value={s.narration} placeholder="What the voice says" onChange={(e) => edit(i, { narration: e.target.value })} />
                  <input aria-label={`Scene ${i + 1} photo search`} value={s.image_query} placeholder="Photo search, in English" maxLength={100} onChange={(e) => edit(i, { image_query: e.target.value })} />
                </div>
                <button className="remove" title="Remove scene" aria-label={`Remove scene ${i + 1}`} disabled={draft.scenes.length < 2}
                  onClick={() => setDraft({ ...draft, scenes: draft.scenes.filter((_, n) => n !== i) })}><Trash2 size={15} /></button>
              </article>
            )
          })}
          <button className="btn add" disabled={draft.scenes.length >= 20}
            onClick={() => setDraft({ ...draft, scenes: [...draft.scenes, { narration: '', image_query: '' }] })}><Plus size={15} /> Add Scene</button>
        </div>
      </div>
      <div className="actions sticky glass">
        <span className="muted">{busy ? 'A video is being made' : !valid ? 'Every scene needs narration and a photo search' : changed ? 'Edited' : ''}</span>
        {changed && <button className="btn" onClick={() => setDraft({ title: p.title, scenes: p.scenes })}><Undo2 size={15} /> Revert</button>}
        {changed && <button className="btn" disabled={!valid || busy || sending} onClick={() => run(save)}>Save</button>}
        <button className="btn primary" disabled={!valid || busy || sending} onClick={build}>
          <RotateCcw size={15} /> {made.length ? 'Rebuild Video' : 'Make Video'}
        </button>
      </div>
    </div>
  )
}
