import assert from 'node:assert/strict'
import test from 'node:test'

import { reconcileModelSelections } from '../src/composables/useProcessingSettings.js'

test('saved selections are limited to installed models and classes', () => {
  const models = [{ modelId: 'repo/model.pt', classes: [{ id: 0 }, { id: 1 }] }]
  const saved = [
    { modelId: 'repo/model.pt', classIds: [1, 1, 99] },
    { modelId: 'removed/model.pt', classIds: [0] }
  ]

  assert.deepEqual(reconcileModelSelections(saved, models), [
    { modelId: 'repo/model.pt', classIds: [1] }
  ])
})

test('an explicitly empty model selection stays empty', () => {
  const models = [{ modelId: 'repo/model.pt', classes: [{ id: 0 }] }]

  assert.deepEqual(reconcileModelSelections([], models), [])
})
