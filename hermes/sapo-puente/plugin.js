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

    const status = (sent, rid) => {
      const msg = { type: 'hermes_status', composer: typeof host.composer?.submit === 'function' }
      if (typeof sent === 'boolean') msg.sent = sent
      if (rid) msg.rid = rid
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

    const order = async msg => {
      const focused = host.state.focusedSessionId?.get?.()
      if (msg.op === 'open') {
        await host.openSession(msg.session)
        return true
      }
      if (msg.op === 'stop' && !msg.session) {
        if (!focused) return false
        await host.request('session.interrupt', { session_id: focused })
        return true
      }
      if (!msg.session) return false
      const live = await host.request('session.resume', { session_id: msg.session, omit_messages: true })
      const sid = live?.session_id
      if (!sid) return false
      if (msg.op === 'stop') {
        await host.request('session.interrupt', { session_id: sid })
        return true
      }
      if (msg.op !== 'write' || typeof msg.text !== 'string' || !msg.text.trim()) return false
      if (sid === focused) {
        try {
          if (host.composer.submit(null, msg.text)) return true
        } catch {}
      }
      await host.request('prompt.submit', { session_id: sid, text: msg.text, queued: true })
      return true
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
        if (msg && msg.type === 'hermes_order' && typeof msg.rid === 'string') {
          order(msg).then(
            ok => status(ok, msg.rid),
            () => status(false, msg.rid)
          )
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

    const live = async () => {
      try {
        const r = await host.request('session.active_list', {})
        return Array.isArray(r?.sessions) ? r.sessions : []
      } catch {
        return []
      }
    }

    const looking = sid => {
      const now = host.state.focusedSessionId?.get?.()
      return document.hasFocus() && (!now || now === sid)
    }

    const asked = new Set()
    let asking = false
    const watch = async () => {
      if (asking || !ws || ws.readyState !== 1) return
      asking = true
      try {
        const rows = await live()
        const waiting = rows.filter(s => s?.status === 'waiting')
        for (const id of [...asked]) if (!waiting.some(s => s.id === id)) asked.delete(id)
        for (const s of waiting) {
          if (asked.has(s.id) || looking(s.id)) continue
          asked.add(s.id)
          send({ type: 'hermes_ask', title: String(s.title || '').slice(0, 120), session: String(s.session_key || '') })
        }
      } finally {
        asking = false
      }
    }

    ctx.onEvent('message.complete', async ev => {
      const sid = ev?.session_id || 'x'
      const state = String(ev?.payload?.status ?? '')
      const failed = state === 'error' || state === 'failed'
      const text = String(ev?.payload?.text || '') || (failed ? String(ev?.payload?.error || 'Hermes tuvo un error') : '')
      const begin = started.get(sid)
      started.delete(sid)
      if (!text.trim() || state === 'interrupted') return
      const focused = looking(ev?.session_id)
      const row = (await live()).find(s => s?.id === sid)
      send({
        type: 'hermes_done',
        text,
        seconds: begin ? Math.round((Date.now() - begin) / 1000) : 0,
        focused,
        failed,
        session: String(row?.session_key || ''),
        title: titleOf(ev, sid) || String(row?.title || '').slice(0, 120)
      })
    })

    ctx.setInterval(() => status(), 30000)
    ctx.setInterval(watch, 4000)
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
