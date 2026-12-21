import { atom, host, Tip, useValue } from '@hermes/plugin-sdk'
import { jsx, jsxs } from 'react/jsx-runtime'

const ID = 'sapo-puente'
const URL = 'ws://127.0.0.1:8765'
const linked = atom(false)

function Chip() {
  const on = useValue(linked)
  return jsx(Tip, {
    label: on ? 'El sapo está conectado: te avisa cuando termino y puede escribirme' : 'El sapo no está corriendo',
    children: jsxs('span', {
      className: 'inline-flex h-full items-center gap-1 px-1.5 text-[0.6875rem] text-(--ui-text-tertiary)',
      children: [
        jsx('span', {
          style: {
            width: 7,
            height: 7,
            borderRadius: 9999,
            background: on ? 'var(--ui-accent)' : 'var(--ui-text-quaternary)'
          }
        }),
        'Sapo'
      ]
    })
  })
}

export default {
  id: ID,
  name: 'Sapo',
  register(ctx) {
    let ws = null
    let closed = false
    const started = new Map()

    const send = msg => {
      try {
        if (ws && ws.readyState === 1) ws.send(JSON.stringify(msg))
      } catch {}
    }

    const status = sent => {
      const msg = { type: 'hermes_status', composer: typeof host.composer?.submit === 'function' }
      if (typeof sent === 'boolean') msg.sent = sent
      send(msg)
    }

    const write = text => {
      let ok = false
      try {
        ok = Boolean(host.composer.submit(null, text))
      } catch {}
      if (!ok) {
        try {
          host.composer.insertText(null, text, { mode: 'block' })
        } catch {}
      }
      status(ok)
    }

    const connect = () => {
      if (closed) return
      try {
        ws = new WebSocket(URL)
      } catch {
        ctx.setTimeout(connect, 5000)
        return
      }
      ws.onopen = () => {
        linked.set(true)
        send({ type: 'hello', version: 1 })
        status()
      }
      ws.onmessage = ev => {
        let msg
        try {
          msg = JSON.parse(ev.data)
        } catch {
          return
        }
        if (msg && msg.type === 'hermes_write' && typeof msg.text === 'string' && msg.text.trim()) write(msg.text.trim())
      }
      ws.onclose = () => {
        ws = null
        linked.set(false)
        if (!closed) ctx.setTimeout(connect, 5000)
      }
      ws.onerror = () => {
        try {
          ws && ws.close()
        } catch {}
      }
    }

    ctx.onEvent('message.start', ev => {
      const sid = ev?.session_id || 'x'
      if (!started.has(sid)) started.set(sid, Date.now())
    })

    const titleOf = (ev, sid) => {
      const read = v => (typeof v === 'string' ? v : '')
      let t = read(ev?.payload?.title) || read(ev?.title) || read(ev?.session_title)
      if (!t) {
        try {
          const all = host.state.sessions?.get?.()
          const list = Array.isArray(all) ? all : all && typeof all === 'object' ? Object.values(all) : []
          const hit = list.find(s => s && (s.id === sid || s.session_id === sid))
          t = read(hit?.title) || read(hit?.name)
        } catch {}
      }
      return t.trim().slice(0, 120)
    }

    ctx.onEvent('message.complete', ev => {
      const sid = ev?.session_id || 'x'
      const text = String(ev?.payload?.text ?? '')
      const begin = started.get(sid)
      started.delete(sid)
      if (!text.trim()) return
      const focusedSid = host.state.focusedSessionId?.get?.()
      const focused = document.hasFocus() && (!focusedSid || focusedSid === ev?.session_id)
      send({
        type: 'hermes_done',
        text,
        seconds: begin ? Math.round((Date.now() - begin) / 1000) : 0,
        focused,
        title: titleOf(ev, sid)
      })
    })

    ctx.setInterval(() => status(), 30000)
    ctx.register({ id: 'chip', area: 'statusBar.right', render: () => jsx(Chip, {}) })
    ctx.onDispose(() => {
      closed = true
      linked.set(false)
      try {
        ws && ws.close()
      } catch {}
    })
    connect()
  }
}
