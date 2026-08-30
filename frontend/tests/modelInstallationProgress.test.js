import assert from 'node:assert/strict'
import test from 'node:test'

import { calculateInstallationPercent } from '../src/composables/modelInstallationProgress.js'

test('installation progress prefers actual byte totals', () => {
  assert.equal(calculateInstallationPercent({ totalBytes: 200, completedBytes: 50,
    totalFiles: 1, completedFiles: 1 }), 25)
})

test('installation progress falls back to file counts when sizes are unknown', () => {
  assert.equal(calculateInstallationPercent({ totalBytes: 0, completedBytes: 0,
    totalFiles: 4, completedFiles: 3 }), 75)
})

test('installation progress never reports a fabricated value without totals', () => {
  assert.equal(calculateInstallationPercent({}), 0)
})
