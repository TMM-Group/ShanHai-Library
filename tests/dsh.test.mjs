import { test } from 'node:test'
import { strict as assert } from 'node:assert'
import { mkdtemp, mkdir, writeFile, readFile, rm, access } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { createHash } from 'node:crypto'

test('DSH host, access window, search, preview, confirmation and stale catalogue protection', async (t) => {
  const home = await mkdtemp(join(tmpdir(), 'ShanHai DSH-'))
  t.after(() => rm(home, { recursive: true, force: true }))
  process.env.DSH_HOME = home
  const { apply } = await import('../dsh/host.js')
  let tool, api
  const ctx = {
    inject: (_, run) => run({ tools: { register: (t) => (tool = t) } }),
    provide: (name, service) => {
      assert.equal(name, 'shanhaiLibrary')
      api = service
    },
    typert: { register: ({ invocations }) => assert.equal(invocations[0].method, 'request') },
  }
  apply(ctx)
  const principal = { kind: 'guest' }
  ctx.invocation = { peer: { principal } }
  const call = async (op, args = {}) => {
    const result = await api.request({ op, ...args })
    if (!result.ok) throw Error(result.error)
    return result.data
  }
  const agent = async (action, extra = {}) =>
    JSON.parse(await tool.execute({ action, ...extra }, { signal: new AbortController().signal }))
  assert.equal(tool.name, 'shanhai_library')
  await assert.rejects(call('status'), /所有者/)
  principal.kind = 'owner'
  assert.deepEqual(await call('status'), { reader: '', path: '' })
  const old = join(home, '旧网页')
  await mkdir(old)
  await writeFile(join(old, 'index.html'), 'keep me')
  await assert.rejects(call('choose', { path: old }), /覆盖/)
  assert.equal(await readFile(join(old, 'index.html'), 'utf8'), 'keep me')
  const root = join(home, '论文')
  const folder = join(root, '铁电与多铁')
  await mkdir(folder, { recursive: true })
  await writeFile(join(folder, '2026-APL-铁电.pdf'), 'main')
  await writeFile(join(folder, '2026-APL-铁电-SI.pdf'), 'si')
  const page = await call('choose', { path: root })
  const key = page.key
  assert.ok(page.html.includes('function bindSearch()'))
  assert.equal((await call('lookup', { key, data: { op: 'status', request: {} } })).indexed, 0)
  await assert.rejects(call('lookup', { key, data: { op: 'analyze', request: {} } }))
  assert.equal(page.count, 1)
  assert.ok(
    !page.html.includes(JSON.parse(await readFile(join(root, '.shanhai/identity.json'), 'utf8')).token),
  )
  await assert.rejects(agent('search'), /15/)
  await call('grant', { key, enable: true })
  const first = await agent('search', { query: '铁电 APL' })
  assert.equal(first.count, 1)
  assert.equal(first.papers[0].docs.length, 2)
  const id = first.papers[0].id
  await call('prefs', {
    key,
    field: 'record',
    value: { id, entry: { note: 'PRIVATE', software: ['MACE'] } },
  })
  const found = await agent('search', { query: 'MACE' })
  assert.equal(found.count, 1)
  assert.ok(!JSON.stringify(found).includes('PRIVATE'))
  const source = 'Inbox/paper.pdf',
    destination = '铁电与多铁/2025-PRB-极化.pdf'
  await writeFile(join(root, source), 'sample')
  const { files } = await agent('inbox')
  assert.equal(files.length, 1)
  const sha256 = createHash('sha256').update('sample').digest('hex')
  assert.equal(files[0].sha256, sha256)
  const plan = {
    files: [{ source, destination, sha256 }],
    papers: [{ id: sha256.slice(0, 20), abstract_zh: '示例。', title_en: 'Polarization' }],
  }
  const result = await agent('propose', { plan: JSON.stringify(plan) })
  assert.equal(result.files[0].status, 'MOVE')
  assert.deepEqual(await call('draft', { key }), plan)
  const { token } = await call('preview', { key, plan })
  await assert.rejects(agent('apply', { plan, token }))
  await assert.rejects(call('apply', { key, plan, token: 'stale' }))
  await assert.rejects(call('export', { key, data: { name: '../unsafe.md', text: '123' } }))
  await assert.rejects(
    call('preview', { key, plan: { files: [{ source, destination: '../bad.pdf', sha256 }] } }),
  )
  await access(join(root, source))
  await assert.rejects(access(join(root, destination)))
  await writeFile(join(root, source), 'changed')
  await assert.rejects(call('apply', { key, plan, token }), /changed/)
  await writeFile(join(root, source), 'sample')
  assert.deepEqual(await call('apply', { key, plan, token }), { moved: 1, reviewed: 1 })
  assert.equal((await agent('search', { query: 'Polarization' })).count, 1)
  assert.equal(await readFile(join(root, destination), 'utf8'), 'sample')
  assert.equal(await call('draft', { key }), null)
  await call('grant', { key, enable: false })
  await assert.rejects(agent('inbox'))
  const other = join(home, 'other')
  await mkdir(other)
  await call('choose', { path: other })
  await assert.rejects(call('group', { key, data: {} }), /切换/)
})
