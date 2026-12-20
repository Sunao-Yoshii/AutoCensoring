import assert from 'node:assert/strict'
import test from 'node:test'
import axios from 'axios'
import { effectScope, nextTick } from 'vue'

// Capture only this test file's API calls before backendApi creates its client.
let request
const adapter = axios.defaults.adapter
axios.defaults.adapter = config => request(config)
const { useProcessingSettings } = await import('../src/composables/useProcessingSettings.js')
axios.defaults.adapter = adapter

function setup(t, save = async () => {}) {
  const writes = []
  const scope = effectScope()
  t.after(() => scope.stop())
  const state = scope.run(useProcessingSettings)
  let installed = false
  request = async config => {
    if (config.url === '/models') {
      const models = installed ? [{ modelId: 'test.pt', selectedByDefault: true,
        classes: [{ id: 0, selectedByDefault: true }] }] : []
      return { data: { models } }
    }
    assert.equal(config.url, '/settings')
    if (config.method === 'get') return { data: { settings: state.payload() } }
    const { settings } = JSON.parse(config.data)
    writes.push(settings)
    await save(settings)
    return { data: { settings } }
  }
  return { ...state, writes, install: () => { installed = true } }
}

test('closing before initialization does not overwrite saved settings', async t => {
  const state = setup(t)
  assert.equal(await state.flushSettingsForClose(), true)
  assert.deepEqual(state.writes, [])
})

test('closing immediately saves the final edits once, including empty selections', async t => {
  const state = setup(t)
  await state.loadModels()
  state.install()
  await state.loadModels()
  assert.deepEqual(state.settings.models, [])
  state.settings.confidenceThreshold = 0.84
  assert.equal(await state.flushSettingsForClose(), true)
  assert.equal(await state.flushSettingsForClose(), true)
  assert.deepEqual(state.writes, [state.payload()])
})

test('closing waits for an earlier autosave and then writes only the latest selection', async t => {
  const started = Promise.withResolvers()
  const release = Promise.withResolvers()
  const state = setup(t, async () => {
    started.resolve()
    await release.promise
  })
  state.install()
  await state.loadModels()
  state.settings.confidenceThreshold = 0.52
  await started.promise
  state.settings.models.push({ modelId: 'test.pt', classIds: [0] })
  state.settings.confidenceThreshold = 0.84
  let finished = false
  const closing = state.flushSettingsForClose().then(saved => { finished = saved })
  await new Promise(resolve => setImmediate(resolve))
  assert.equal(finished, false)
  assert.equal(state.writes.length, 1)
  release.resolve()
  await closing
  assert.equal(finished, true)
  assert.deepEqual(state.writes.map(value => value.confidenceThreshold), [0.52, 0.84])
  assert.deepEqual(state.writes[1], state.payload())
})

test('invalid unfinished input does not replace the last valid snapshot', async t => {
  const state = setup(t)
  await state.loadModels()
  state.settings.confidenceThreshold = 0.61
  await nextTick()
  state.settings.confidenceThreshold = ''
  assert.equal(await state.flushSettingsForClose(), true)
  assert.deepEqual(state.writes.map(value => value.confidenceThreshold), [0.61])
})

test('failed save is reported and retried on the next close attempt', async t => {
  let fail = true
  const state = setup(t, async () => { if (fail) throw new Error('offline') })
  await state.loadModels()
  state.settings.featherPercent = 0.8
  assert.equal(await state.flushSettingsForClose(), false)
  assert.ok(state.persistenceError.value)
  fail = false
  assert.equal(await state.flushSettingsForClose(), true)
  assert.equal(state.persistenceError.value, '')
  assert.deepEqual(state.writes, [state.payload(), state.payload()])
})
