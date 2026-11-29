export async function api(path, method = 'GET', body) {
  const r = await fetch('/api' + path, {
    method,
    headers: { 'x-text-to-video': '1', ...(body ? { 'content-type': 'application/json' } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  })
  const data = await r.json().catch(() => ({}))
  if (!r.ok) {
    const d = data.detail
    throw new Error(Array.isArray(d) ? d.map((e) => `${e.loc.at(-1)}: ${e.msg}`).join('. ') : d || 'The server did not respond')
  }
  return data
}

const ACCENTS = { af: 'American', am: 'American', bf: 'British', bm: 'British', hf: 'Hindi', hm: 'Hindi' }
export function voicesFor(all, lang) {
  return all
    .filter((v) => (lang === 'hi' ? v[0] === 'h' : 'ab'.includes(v[0])))
    .map((v) => {
      const name = v.split('_')[1]
      return { id: v, label: `${name[0].toUpperCase()}${name.slice(1)} · ${ACCENTS[v.slice(0, 2)]} ${v[1] === 'f' ? 'female' : 'male'}` }
    })
}

// Turn the pipeline's log into steps and a 0-1 fraction
export const STEPS = ['Script', 'Photos', 'Voice', 'Render']
export function progress(job) {
  let step = 0, inStep = 0, scenes = 0
  const formats = new Set()
  for (const l of job.lines) {
    const s = l.match(/^([1-4])\/4 /)
    if (s) { step = +s[1] - 1; inStep = 0 }
    const n = l.match(/\((\d+) scenes\) in /)
    if (n) { scenes = +n[1]; step = Math.max(step, 1) }
    const p = l.match(/^ {2}(reel|wide) (scene )?\d+/)
    if (p) { formats.add(p[1]); inStep++ }
    if (/^ {2}voice \d+:/.test(l)) inStep++
  }
  if (job.state === 'done') return { step: 4, fraction: 1 }
  // Until a second format shows up in the log, assume there may be one
  const total = scenes * (step === 2 ? 1 : step === 3 ? Math.max(1, formats.size) : 2)
  const part = scenes && step ? Math.min(0.95, inStep / total) : 0.4
  const weights = [0.15, 0.4, 0.1, 0.35]
  return { step, fraction: weights.slice(0, step).reduce((a, b) => a + b, 0) + weights[step] * part }
}
