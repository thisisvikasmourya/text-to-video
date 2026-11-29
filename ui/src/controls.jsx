import { useLayoutEffect, useRef, useState } from 'react'
import { ChevronsUpDown } from 'lucide-react'

export function Segmented({ value, options, onChange, label }) {
  const ref = useRef(null)
  const [pill, setPill] = useState(null)
  useLayoutEffect(() => {
    const el = ref.current?.querySelector('[aria-checked=true]')
    if (el) setPill({ left: el.offsetLeft, width: el.offsetWidth })
  }, [value, options.length])
  return (
    <div className="segmented" role="radiogroup" aria-label={label} ref={ref}>
      {pill && <span className="pill" style={pill} />}
      {options.map(([id, text]) => (
        <button key={id} type="button" role="radio" aria-checked={id === value} onClick={() => onChange(id)}>{text}</button>
      ))}
    </div>
  )
}

export function Popup({ value, options, onChange, label }) {
  return (
    <span className="popup">
      <select aria-label={label} value={value} onChange={(e) => onChange(e.target.value)}>
        {options.map((o) => o.options
          ? <optgroup key={o.label} label={o.label}>{o.options.map((x) => <option key={x.id} value={x.id}>{x.label}</option>)}</optgroup>
          : <option key={o.id} value={o.id}>{o.label}</option>)}
      </select>
      <ChevronsUpDown size={13} />
    </span>
  )
}

export function Switch({ checked, onChange, label }) {
  return (
    <button type="button" className="switch" role="switch" aria-checked={checked} aria-label={label} onClick={() => onChange(!checked)}>
      <i />
    </button>
  )
}

export function Slider({ value, min, max, step, onChange, format, label }) {
  const fill = ((value - min) / (max - min)) * 100
  return (
    <span className="slider">
      <input type="range" aria-label={label} {...{ value, min, max, step }} style={{ '--at': `${fill}%` }}
        onChange={(e) => onChange(+e.target.value)} />
      <output>{format(value)}</output>
    </span>
  )
}

export const Row = ({ title, note, children }) => (
  <div className="row"><div><b>{title}</b>{note && <small>{note}</small>}</div>{children}</div>
)
