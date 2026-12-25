import { execFileSync } from 'node:child_process'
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
  let tool, api, shutdown
  t.after(() => shutdown?.())
  const ctx = {
    on: (name, fn) => { if (name === 'dispose') shutdown = fn },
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
    if (result.data?.ticket) {
      const parts = []
      for (let part = 0; part < result.data.parts; part++)
        parts.push(await call('part', { ticket: result.data.ticket, part }))
      if (result.data.encoding === 'json') return JSON.parse(parts.join(''))
      result.data.html = parts.join('')
    }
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
  const lookup = (op, request = {}) => call('lookup', { key, data: { op, request } })
  await assert.rejects(lookup('compare-ai'))
  await assert.rejects(lookup('settings'))
  await assert.rejects(lookup('expand'))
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
  assert.equal((await agent('search', { query: 'PRIVATE' })).count, 0)
  await assert.rejects(agent('lookup', { data: { op: 'state', request: {} } }))
  assert.equal((await lookup('state')).records[id].note, 'PRIVATE')
  const named = await lookup('write', {
    project: { id: 'p1', name: 'PRIVATE project', ids: [id] },
    savedItem: { id: 's1', name: 'PRIVATE query', q: 'title:铁电 AND year:2026' },
    glossary: 'PRIVATE|Secret',
  })
  assert.equal(named.saved[0].q, 'title:铁电 AND year:2026')
  assert.deepEqual(named.projects[0].ids, [id])
  assert.equal((await lookup('fields', { ids: [id] })).items[0].id, id)
  assert.equal((await lookup('related', { id })).count, 0)
  assert.equal((await lookup('duplicates')).count, 0)
  const criteria = { q: 'title:铁电 AND year:2026', si: true }
  assert.ok((await lookup('find', criteria)).matches[id] !== undefined)
  assert.ok((await lookup('find', criteria)).cached)
  assert.equal((await agent('search', { query: criteria.q })).count, 1)
  assert.equal((await agent('search', { query: 'year:2015' })).count, 0)
  // Synthetic FTS index, so the panel is tested without pip or a PDF renderer.
  const sid = first.papers[0].docs.find(d => d.role === 'si').id
  const fakeIndex = (path, paperId) => execFileSync(process.platform === 'win32' ? 'python' : 'python3', [
    '-I', '-B', '-c', `
import sqlite3, sys
with sqlite3.connect(sys.argv[1]) as db:
    db.execute("CREATE VIRTUAL TABLE pages USING fts5(body)")
    db.execute("CREATE TABLE docs(n,paper,doc,si,recognized,scans,pages,error)")
    db.execute("INSERT INTO docs VALUES(1,?,?,1,'[]','[]',2,'')",sys.argv[2:4])
    db.execute("INSERT INTO pages(rowid,body) VALUES(1000004,'unshared quantum excerpt')")
`, path, paperId, sid
  ], { windowsHide: true })
  fakeIndex(join(root, '.shanhai', 'fulltext.sqlite3'), id)
  const query = { q:'year:2026 AND si:quantum', si:true }
  const hits = await lookup('find', query)
  assert.ok(hits.matches[id] !== undefined)
  const proof = await lookup('evidence', {
    key: hits.key, ids: [id], criteria: {q: ''}, limit: 1, offset: 0
  })
  assert.equal(proof[id][0].page, 2)
  assert.equal(proof[id][0].si, true)
  const check = await agent('search', { query: query.q })
  assert.equal(check.papers[0].hits[0].page, 2)
  assert.ok(!JSON.stringify(check).match(/PRIVATE|unshared/))
  await assert.rejects(call('open', {key, data:{id, page:-1}}), /页码/)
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
  const second = sha256.slice(0, 20)
  const grouped = await lookup('merge', {id,ids:[second]})
  assert.deepEqual(grouped.versions[id], [second])
  assert.equal((await lookup('resolve', {id:second})).primary, id)
  assert.deepEqual((await lookup('unmerge', {id})).versions, {})
  const large = 'PRIVATE'.repeat(15000)
  const state = await lookup('write', {records:{[id]:{note:large}, [second]:{note:large}}})
  assert.equal(state.records[second].note.length, large.length)
  assert.ok(!JSON.stringify(await agent('search', {query:second})).includes('PRIVATE'))
  assert.ok(!(await call('load')).html.includes('PRIVATE'))
  principal.kind = 'guest'
  await assert.rejects(lookup('state'), /所有者/)
  principal.kind = 'owner'
  await call('grant', { key, enable: false })
  await assert.rejects(agent('inbox'))
  const other = join(home, 'other')
  await mkdir(other)
  await call('choose', { path: other })
  await assert.rejects(lookup('state'), /切换/)
  await assert.rejects(call('group', { key, data: {} }), /切换/)

  // A customized library supplies data only. Do not regenerate its index or load its code.
  const custom = join(home, '定制库')
  const app = join(custom, 'shanhai-library')
  const data = join(app, 'data')
  await mkdir(data, {recursive:true})
  await mkdir(join(app, 'src'))
  await mkdir(join(custom, '铁电', '极化'), {recursive:true})
  await writeFile(join(app, 'src', 'library.py'), 'raise RuntimeError("unexpected import")')
  await writeFile(join(app, 'index.html'), '<script>unsafeUserHtml()</script>')
  const mainPath = '铁电/极化/2026-APL-极化.pdf'
  await writeFile(join(custom, mainPath), 'sample')
  await writeFile(join(custom, mainPath.replace('.pdf','-SI.pdf')), 'si')
  const cat = JSON.stringify({categories:['铁电'], papers:[{
    id:second, category:'铁电', title_zh:'测试极化', year:'2026', abstract_zh:'定制摘要',
    documents:[{id:second, role:'main', pdf_path:mainPath, sha256},
      {id:sid, role:'supplement', pdf_path:mainPath.replace('.pdf','-SI.pdf'),
       sha256:createHash('sha256').update('si').digest('hex')}],
  }]})
  await writeFile(join(data, 'catalog.json'), cat)
  const legacy = await call('choose', {path:custom})
  assert.equal(legacy.count, 1)
  assert.ok(legacy.filesReadOnly)
  assert.ok(!legacy.html.includes('unsafeUserHtml'))
  const customCall = (op, request = {}) => call('lookup', {key:legacy.key, data:{op,request}})
  assert.deepEqual((await customCall('children',{path:'铁电'})).items, ['铁电/极化'])
  assert.equal((await customCall('fields',{ids:[second]})).items[0].abstract_zh,'定制摘要')
  assert.ok(second in (await customCall('find',{q:'title:极化 AND year:2026'})).matches)
  fakeIndex(join(data,'fulltext.sqlite3'),second)
  const customHits = await customCall('find',query)
  assert.ok(second in customHits.matches)
  const evidence = await customCall('evidence',{key:customHits.key, ids:[second]})
  assert.equal(evidence[second][0].page,2)
  assert.ok(evidence[second][0].si)
  await customCall('write', {project:{id:'local',name:'极化课题',ids:[second]},records:{[second]:{note:'PRIVATE'}}})
  assert.equal((await call('choose', {path:app})).key, legacy.key)
  assert.equal((await call('load')).key, legacy.key)
  const saved = await customCall('state')
  assert.deepEqual(saved.projects[0].ids,[second])
  assert.equal(saved.records[second].note,'PRIVATE')
  await call('grant',{key:legacy.key,enable:true})
  const details = await agent('search',{query:second})
  // Windows runners can expose the temporary directory through a DOS 8.3 alias.
  // Compare the actual file identities rather than the two path spellings.
  execFileSync(process.platform === 'win32' ? 'python' : 'python3', [
    '-I','-B','-c','import os, sys; sys.exit(0 if os.path.samefile(*sys.argv[1:3]) else 1)',
    details.papers[0].docs[0].path, join(custom,mainPath)
  ], {windowsHide:true})
  assert.ok(!JSON.stringify(details).includes('PRIVATE'))
  await assert.rejects(agent('inbox'),/定制库/)
  for (const op of ['group','preview','apply'])
    await assert.rejects(call(op,{key:legacy.key,data:{},plan}),/定制库/)
  await assert.rejects(customCall('update'))
  await assert.rejects(call('open',{key:legacy.key,data:{id:second,page:-1}}),/页码/)
  assert.equal(await readFile(join(app,'index.html'),'utf8'),'<script>unsafeUserHtml()</script>')
  assert.equal(await readFile(join(data,'catalog.json'),'utf8'),cat)
  assert.equal(await readFile(join(custom,mainPath),'utf8'),'sample')
  for (const path of [join(custom,'.shanhai'),join(app,'.shanhai'),join(custom,'index.html'),join(custom,'Inbox')])
    await assert.rejects(access(path))
  await rm(join(data,'catalog.json'))
  await assert.rejects(call('load'),/定制库/)
})
