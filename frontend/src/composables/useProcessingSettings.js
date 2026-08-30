import { computed, onScopeDispose, reactive, ref, watch } from 'vue'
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
  let initialized = false, saveTimer = null, pendingSettings = null, saving = false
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
  async function flushSaveQueue() {
    if (saving) return
    saving = true
    try {
      while (pendingSettings) {
        const value = pendingSettings
        pendingSettings = null
        try {
          await saveApplicationSettings(value)
          persistenceError.value = ''
        } catch (error) {
          persistenceError.value = error.message
        }
      }
    } finally {
      saving = false
    }
  }
  function scheduleSave() {
    if (!initialized || !persistable(settings)) return
    clearTimeout(saveTimer)
    saveTimer = setTimeout(() => {
      pendingSettings = payload()
      flushSaveQueue()
    }, SAVE_DELAY_MILLISECONDS)
  }
  watch(settings, scheduleSave, { deep: true })
  onScopeDispose(() => clearTimeout(saveTimer))
  const payload = () => clone(settings)
  const capture = () => { snapshot.value = payload() }
  return { settings, models, snapshot, changed, valid, persistenceError, loadModels, payload, capture }
}
