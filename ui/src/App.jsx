import { useCallback, useEffect, useRef, useState } from 'react'
import { Clapperboard, Folder, Loader, PanelLeft, Plus, Search, Settings as Gear } from 'lucide-react'
import { api } from './api.js'
import Settings from './Settings.jsx'
import { NewVideo, Progress, Project } from './views.jsx'

const start = () => {
  const w = Math.min(1180, innerWidth - 48), h = Math.min(780, innerHeight - 150)
  return { x: (innerWidth - w) / 2, y: 48, w, h }
}

function Clock() {
  const [now, setNow] = useState(new Date())
  useEffect(() => { const t = setInterval(() => setNow(new Date()), 5000); return () => clearInterval(t) }, [])
  const day = now.toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' })
  return <span>{day}&ensp;{now.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}</span>
}

function MenuBar({ menus, children }) {
  const [open, setOpen] = useState(null)
  useEffect(() => {
    if (open === null) return
    const close = (e) => { if (e.type === 'keydown' ? e.key === 'Escape' : !e.target.closest('.menubar')) setOpen(null) }
    addEventListener('pointerdown', close); addEventListener('keydown', close)
    return () => { removeEventListener('pointerdown', close); removeEventListener('keydown', close) }
  }, [open])
  return (
    <nav className="menubar">
      {menus.map(([name, items], i) => (
        <div key={name} className="menu">
          <button aria-haspopup="menu" aria-expanded={open === i} onClick={() => setOpen(open === i ? null : i)} onPointerEnter={() => open !== null && setOpen(i)}>{name}</button>
          {open === i && (
            <ul role="menu" className="glass thick">
              {items.map(([text, fn]) => <li key={text} role="none"><button role="menuitem" onClick={() => { setOpen(null); fn() }}>{text}</button></li>)}
            </ul>
          )}
        </div>
      ))}
      <div className="right">{children}</div>
    </nav>
  )
}

export default function App() {
  const [status, setStatus] = useState(null)
  const [projects, setProjects] = useState([])
  const [job, setJob] = useState(null)
  const [view, setView] = useState({ name: 'new' })
  const [error, setError] = useState('')
  const [query, setQuery] = useState('')
  const [win, setWin] = useState('open') // open, zoomed, hidden
  const [sidebar, setSidebar] = useState(innerWidth > 760)
  const [box, setBox] = useState(start)
  const [theme, setTheme] = useState(localStorage.theme || 'auto')
  const dirty = useRef(false)
  const onDirty = useCallback((d) => { dirty.current = d }, [])

  const loadProjects = useCallback(() => api('/projects').then(setProjects).catch(() => {}), [])
  const check = useCallback(() => api('/status').then(setStatus).catch(() => setStatus((s) => (s ? { ...s, ai: false, ai_note: 'App server is off' } : { offline: true }))), [])
  useEffect(() => {
    check(); loadProjects()
    api('/job').then((j) => { setJob(j); if (j?.state === 'running') setView({ name: 'job' }) }).catch(() => {})
    const t = setInterval(check, 10000)
    return () => clearInterval(t)
  }, [])
  const running = job?.state === 'running'
  useEffect(() => {
    if (!running) { loadProjects(); return }
    const t = setInterval(() => api('/job').then(setJob).catch(() => {}), 1000)
    return () => clearInterval(t)
  }, [running])
  useEffect(() => {
    if (theme === 'auto') delete document.documentElement.dataset.theme
    else document.documentElement.dataset.theme = theme
    localStorage.theme = theme
  }, [theme])
  useEffect(() => {
    const fit = () => setBox((b) => ({ ...b, w: Math.min(b.w, innerWidth - 24), h: Math.min(b.h, innerHeight - 60),
      x: Math.max(0, Math.min(b.x, innerWidth - Math.min(b.w, innerWidth - 24))), y: Math.max(30, Math.min(b.y, innerHeight - 100)) }))
    addEventListener('resize', fit)
    return () => removeEventListener('resize', fit)
  }, [])

  const [pending, setPending] = useState(null) // where to go after confirming
  const go = (v, force) => {
    if (dirty.current && !force) { setPending(v); return }
    setPending(null); setWin((w) => (w === 'hidden' ? 'open' : w)); setView(v)
  }
  const startJob = async (path, body) => {
    try { setJob(await api(path, 'POST', body)); go({ name: 'job' }, true) } catch (e) { setError(e.message) }
  }
  const cancel = () => api('/job', 'DELETE').then(() => api('/job')).then(setJob).catch((e) => setError(e.message))
  const zoom = () => setWin((w) => (w === 'zoomed' ? 'open' : 'zoomed'))

  // Drag the window by any empty part of its top strip, or resize from the corner
  const drag = (e, kind) => {
    if (win !== 'open' || e.button !== 0 || (kind === 'move' && e.target.closest('button,input,a'))) return
    e.preventDefault()
    const from = { x: e.clientX, y: e.clientY, ...{ bx: box.x, by: box.y, w: box.w, h: box.h } }
    const move = (m) => {
      const dx = m.clientX - from.x, dy = m.clientY - from.y
      setBox((b) => kind === 'move'
        ? { ...b, x: Math.max(120 - b.w, Math.min(innerWidth - 120, from.bx + dx)), y: Math.max(30, Math.min(innerHeight - 100, from.by + dy)) }
        : { ...b, w: Math.max(620, from.w + dx), h: Math.max(420, from.h + dy) })
    }
    const up = () => { removeEventListener('pointermove', move); removeEventListener('pointerup', up) }
    addEventListener('pointermove', move); addEventListener('pointerup', up)
  }

  const menus = [
    ['Text to Video', [['New Video', () => go({ name: 'new' })], ['Settings…', () => go({ name: 'settings' })], ['Hide Window', () => setWin('hidden')]]],
    ['View', [['Toggle Sidebar', () => setSidebar((s) => !s)], ['Zoom Window', zoom]]],
    ['Appearance', [['Auto', () => setTheme('auto')], ['Light', () => setTheme('light')], ['Dark', () => setTheme('dark')]]],
  ]
  const list = projects.filter((p) => p.title.toLowerCase().includes(query.toLowerCase()))
  const style = win === 'zoomed' ? undefined : { left: box.x, top: box.y, width: box.w, height: box.h }

  return (
    <>
      <div className="wallpaper"><i /><i /><i /><i /></div>
      <MenuBar menus={menus}>
        {running && <button className="mini" onClick={() => go({ name: 'job' })}><Loader size={13} className="spin" /> Making video</button>}
        <Clock />
      </MenuBar>

      <main className={`window ${win} ${sidebar ? '' : 'noside'}`} style={style} aria-hidden={win === 'hidden'} inert={win === 'hidden'}>
        <div className="strip" onPointerDown={(e) => drag(e, 'move')} onDoubleClick={(e) => { if (!e.target.closest('button')) zoom() }}>
          <div className="lights">
            <button className="red" aria-label="Close window" onClick={() => setWin('hidden')} />
            <button className="yellow" aria-label="Minimise window" onClick={() => setWin('hidden')} />
            <button className="green" aria-label="Zoom window" onClick={zoom} />
          </div>
          <button className="icon" aria-label="Toggle sidebar" title="Toggle sidebar" onClick={() => setSidebar(!sidebar)}><PanelLeft size={17} /></button>
        </div>

        {sidebar && (
          <aside className="glass">
            <label className="search"><Search size={14} /><input placeholder="Search" aria-label="Search videos" value={query} onChange={(e) => setQuery(e.target.value)} /></label>
            <button className={'item' + (view.name === 'new' ? ' on' : '')} onClick={() => go({ name: 'new' })}><Plus size={16} /> New Video</button>
            {job && <button className={'item' + (view.name === 'job' ? ' on' : '')} onClick={() => go({ name: 'job' })}>
              <Loader size={16} className={running ? 'spin' : ''} /> {running ? 'In Progress' : 'Last Run'}</button>}
            <h3>Videos</h3>
            <div className="list">
              {list.map((p) => (
                <button key={p.id} className={'item video' + (view.id === p.id ? ' on' : '')} onClick={() => view.id !== p.id && go({ name: 'project', id: p.id })}>
                  {p.thumb ? <img src={p.thumb} alt="" /> : <span className="noimg"><Clapperboard size={15} /></span>}
                  <span><b>{p.title}</b><small>{new Date(p.created * 1000).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })} · {Object.entries(p.videos).filter(([, v]) => v).map(([k]) => (k === 'reel' ? 'Reel' : 'Wide')).join(', ') || 'Script'}</small></span>
                </button>
              ))}
              {!list.length && <p className="muted none">{query ? 'No matches' : 'Your videos appear here'}</p>}
            </div>
            {status && !status.offline && (
              <footer>
                <div><i className={status.ai ? 'ok' : 'bad'} /> AI <small>{status.ai_note}</small></div>
                <div><i className={status.unsplash ? 'ok' : 'bad'} /> Unsplash <small>{status.unsplash ? 'Key added' : 'No key'}</small></div>
                <button className={'item' + (view.name === 'settings' ? ' on' : '')} onClick={() => go({ name: 'settings' })}><Gear size={16} /> Settings</button>
              </footer>
            )}
          </aside>
        )}

        <section className="content">
          {!status ? null : status.offline
            ? <div className="page narrow"><h1>Server not running</h1><p className="muted">Run <code>uv run python server.py</code> in the text-to-video folder. This page reconnects by itself.</p></div>
            : view.name === 'settings' ? <Settings busy={running} onChanged={check} />
            : view.name === 'job' && job
              ? <Progress job={job} onCancel={cancel} onDismiss={() => go({ name: 'new' })} onOpen={(id) => go({ name: 'project', id })} />
              : view.name === 'project'
                ? <Project key={view.id} id={view.id} status={status} busy={running} onStart={startJob} onError={setError} onSaved={loadProjects} onDirty={onDirty} />
                : <NewVideo status={status} busy={running} onStart={startJob} />}
        </section>
        {win === 'open' && <div className="grip" onPointerDown={(e) => drag(e, 'size')} />}

        {(error || pending) && (
          <div className="veil">
            <div className="alert glass thick" role="alertdialog" aria-modal="true" aria-label={error ? 'Error' : 'Unsaved changes'}>
              <span className="appicon"><Clapperboard size={30} /></span>
              <b>{error ? 'Something went wrong' : 'Leave without saving?'}</b>
              <p>{error || 'Your changes to this script will be lost.'}</p>
              <div>
                {error
                  ? <button autoFocus className="btn primary" onClick={() => setError('')}>OK</button>
                  : <><button className="btn" onClick={() => go(pending, true)}>Leave</button><button autoFocus className="btn primary" onClick={() => setPending(null)}>Keep Editing</button></>}
              </div>
            </div>
          </div>
        )}
      </main>

      <div className="dock glass">
        <button aria-label="Text to Video" data-tip="Text to Video" onClick={() => setWin((w) => (w === 'hidden' ? 'open' : w))}><span className="appicon"><Clapperboard size={28} /></span><i /></button>
        {projects.slice(0, 4).filter((p) => p.thumb).length > 0 && <hr />}
        {projects.slice(0, 4).filter((p) => p.thumb).map((p) => (
          <button key={p.id} aria-label={p.title} data-tip={p.title} onClick={() => go({ name: 'project', id: p.id })}><img src={p.thumb} alt="" /></button>
        ))}
        {projects[0] && <><hr /><button aria-label="Latest folder in Finder" data-tip="Latest folder" onClick={() => api(`/projects/${projects[0].id}/reveal`, 'POST').catch((e) => setError(e.message))}><span className="appicon folder"><Folder size={28} /></span></button></>}
      </div>
    </>
  )
}
