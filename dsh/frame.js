'use strict'
// A sandboxed srcdoc has no same-origin privileges. Only the owning panel can reply.
window.shanhaiHost = (() => {
  const pending = new Map()
  let nonce = 0
  function send(op, args = {}) {
    return new Promise((resolve, reject) => {
      const seq = ++nonce
      pending.set(seq, { resolve, reject })
      parent.postMessage({ app: 'shanhai', seq, op, ...args }, '*')
    })
  }
  window.addEventListener('message', (event) => {
    const data = event.data
    if (event.source !== parent || data?.app !== 'shanhai') return
    if (data.op === 'selection') {
      parent.postMessage(
        { app: 'shanhai', op: 'selection', ids: window.shanhaiHost.selected?.() || [] },
        '*',
      )
      return
    }
    const pair = pending.get(data.seq)
    if (!pair) return
    pending.delete(data.seq)
    if (data.error) pair.reject(Error(data.error))
    else pair.resolve(data.value)
  })
  return {
    send,
    save(field, value, notice) {
      send('prefs', { field, value }).catch((e) => notice(e.message))
    },
    export(data) {
      return send('export', { data })
    },
  }
})()
