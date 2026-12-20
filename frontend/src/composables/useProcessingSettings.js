import { computed, nextTick, onScopeDispose, reactive, ref, watch } from 'vue'
import { getApplicationSettings, getModels, saveApplicationSettings } from '../api/backendApi.js'

const SAVE_DELAY_MILLISECONDS = 300

function clone(value) { return JSON.parse(JSON.stringify(value)) }

export function reconcileModelSelections(selections, models) {
  const available = new Map(models.map(model => [model.modelId,
    new Set(model.classes.map(item => item.id))]))
  return (Array.isArray(selections) ? selections : []).map(selection => ({
    modelId: selection.modelId,
    classIds: [...new Set(selection.classIds || [])].filter(id => available.get(selection.modelId)?.has(id))
  })).filter(selection => available.has(selection.modelId) && selection.classIds.length)
}

function applySettings(target, value, models) {
  target.mosaicBlockPercent = value.mosaicBlockPercent
  target.maskBufferPercent = value.maskBufferPercent
  target.featherPercent = value.featherPercent
  target.confidenceThreshold = value.confidenceThreshold
  target.minimumDetectionAreaPercent = value.minimumDetectionAreaPercent
  target.models = reconcileModelSelections(value.models, models)
}

function persistable(value) {
  return Number.isFinite(value.mosaicBlockPercent) && value.mosaicBlockPercent >= 0.1 && value.mosaicBlockPercent <= 10
    && Number.isFinite(value.maskBufferPercent) && value.maskBufferPercent >= 0 && value.maskBufferPercent <= 10
    && Number.isFinite(value.featherPercent) && value.featherPercent >= 0 && value.featherPercent <= 2
    && Number.isFinite(value.confidenceThreshold) && value.confidenceThreshold >= 0.01 && value.confidenceThreshold <= 1
    && Number.isFinite(value.minimumDetectionAreaPercent) && value.minimumDetectionAreaPercent >= 0 && value.minimumDetectionAreaPercent <= 1
}

export function useProcessingSettings() {
  const settings = reactive({ mosaicBlockPercent: 1.0, maskBufferPercent: 0.5,
    featherPercent: 0.1, confidenceThreshold: 0.30,
    minimumDetectionAreaPercent: 0.001, models: [] })
  const models = ref([])
  const snapshot = ref(null)
  const persistenceError = ref('')
  let initialized = false, saveTimer = null
  let pendingSettings = null, activeSave = null, failedSettings = null
  const changed = computed(() => snapshot.value && JSON.stringify(settings) !== JSON.stringify(snapshot.value))
  const valid = computed(() => settings.mosaicBlockPercent >= 0.1 && settings.mosaicBlockPercent <= 10
    && settings.maskBufferPercent >= 0 && settings.maskBufferPercent <= 10
    && settings.featherPercent >= 0 && settings.featherPercent <= 2
    && settings.confidenceThreshold >= 0.01 && settings.confidenceThreshold <= 1
    && settings.minimumDetectionAreaPercent >= 0 && settings.minimumDetectionAreaPercent <= 1
    && settings.models.length > 0
    && settings.models.every(model => model.modelId && model.classIds?.length > 0))
  async function loadModels() {
    models.value = (await getModels()).models
    if (!initialized) {
      const stored = await getApplicationSettings()
      applySettings(settings, stored.settings, models.value)
      initialized = true
    } else {
      settings.models = reconcileModelSelections(settings.models, models.value)
    }
  }
  function startSave() {
    if (activeSave || !pendingSettings) return
    const value = pendingSettings
    pendingSettings = null
    activeSave = saveApplicationSettings(value).then(() => {
      failedSettings = null
      persistenceError.value = ''
    }, error => {
      failedSettings = value
      persistenceError.value = error.message
    }).finally(() => {
      activeSave = null
      if (saveTimer === null) startSave()
    })
  }
  function scheduleSave() {
    if (!initialized || !persistable(settings)) return
    // Keep the last valid snapshot even if a number field is later cleared.
    pendingSettings = payload()
    clearTimeout(saveTimer)
    saveTimer = setTimeout(() => {
      saveTimer = null
      startSave()
    }, SAVE_DELAY_MILLISECONDS)
  }
  async function flushSettingsForClose() {
    // Let Vue deliver any changes made in the same tick as the close request.
    await nextTick()
    if (!activeSave && !pendingSettings) pendingSettings = failedSettings
    while (pendingSettings || activeSave) {
      clearTimeout(saveTimer)
      saveTimer = null
      startSave()
      await activeSave
    }
    return failedSettings === null
  }
  watch(settings, scheduleSave, { deep: true })
  onScopeDispose(() => clearTimeout(saveTimer))
  const payload = () => clone(settings)
  const capture = () => { snapshot.value = payload() }
  return { settings, models, snapshot, changed, valid, persistenceError, loadModels, payload, capture, flushSettingsForClose }
}
