<script setup>
import { Modal } from 'bootstrap'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import ProcessingSidebar from '../components/ProcessingSidebar.vue'
import InputPreviewPane from '../components/InputPreviewPane.vue'
import OutputPreviewPane from '../components/OutputPreviewPane.vue'
import MainActionBar from '../components/MainActionBar.vue'
import { getProcessingJob, inspectDirectory, processSingleImage, saveSingleImage, startDirectoryProcessing } from '../api/backendApi.js'
import { useProcessingSettings } from '../composables/useProcessingSettings.js'
import { logProcessingDebug, logProcessingError, logProcessingInfo } from '../utils/debugLogger.js'

const state = ref('idle'), input = ref(null), result = ref(null), progress = ref({})
const errorMessage = ref(''), zoom = ref(1), dragging = ref(false), directoryInspection = ref(null)
const saveResult = ref(null), directoryResult = ref(null)
const directoryModalElement = ref(null), saveModalElement = ref(null), resultModalElement = ref(null)
let directoryModal, saveModal, resultModal, pollTimer, dropTimer, modelsReady, dragDepth = 0
const { settings, models, changed, valid, persistenceError, loadModels, payload, capture, flushSettingsForClose } = useProcessingSettings()
const locked = computed(() => ['singleProcessing','singleSaving','directoryInspecting','directoryConfirming','directoryProcessing'].includes(state.value))

watch(changed, value => { if (value && state.value === 'singleReady') state.value = 'settingsChanged' })
async function processSingle() {
  if (!valid.value) {
    state.value = 'settingsChanged'
    errorMessage.value = '検出クラスと設定値を確認して「再処理」を押してください。'
    return
  }
  errorMessage.value = ''
  logProcessingInfo('single-processing-started', { inputId: input.value.inputId, filename: input.value.filename })
  state.value = 'singleProcessing'; result.value = null
  try { result.value = await processSingleImage(input.value.inputId, payload()); capture(); state.value = result.value.status === 'processed' ? 'singleReady' : 'singleUndetected'; logProcessingInfo('single-processing-completed', { status: result.value.status, detectionCount: result.value.detectionCount }) }
  catch (error) { logProcessingError('single-processing-failed', error); errorMessage.value = error.message; state.value = 'singleError' }
}
async function save() {
  state.value = 'singleSaving'
  try { saveResult.value = await saveSingleImage(input.value.inputId); state.value = 'singleReady'; await nextTick(); saveModal.show() }
  catch (error) { errorMessage.value = error.message; state.value = 'singleError' }
}
async function handleNativeDrop(event) {
  if (!dropTimer) return
  clearTimeout(dropTimer)
  dropTimer = null
  if (locked.value) return
  const detail = event.detail
  logProcessingDebug('native-drop-received', { inputId: detail.inputId, type: detail.type, filename: detail.filename, error: detail.error })
  if (detail.error) { errorMessage.value = detail.error; return }
  errorMessage.value = ''; input.value = detail; result.value = null; progress.value = {}
  directoryInspection.value = null; directoryResult.value = null; saveResult.value = null; zoom.value = 1
  if (detail.type === 'file') {
    state.value = 'singleProcessing'
    await modelsReady
    await processSingle()
  } else {
    state.value = 'directoryInspecting'
    try { directoryInspection.value = await inspectDirectory(detail.inputId); state.value = 'directoryConfirming'; await nextTick(); directoryModal.show() }
    catch (error) { errorMessage.value = error.message; state.value = 'directoryError' }
  }
}
async function startDirectory() {
  if (!valid.value) return
  logProcessingInfo('directory-processing-started', { inputId: input.value.inputId,
    targetFileCount: directoryInspection.value?.targetFileCount })
  directoryModal.hide(); state.value = 'directoryProcessing'
  try { const started = await startDirectoryProcessing(input.value.inputId, payload()); pollTimer = window.setInterval(() => poll(started.jobId), 500) }
  catch (error) { errorMessage.value = error.message; state.value = 'directoryError' }
}
async function poll(jobId) {
  try { progress.value = await getProcessingJob(jobId); if (['completed','error'].includes(progress.value.status)) { clearInterval(pollTimer); directoryResult.value = progress.value; state.value = progress.value.status === 'completed' ? 'directoryCompleted' : 'directoryError'; if (progress.value.status === 'completed') { logProcessingInfo('directory-processing-completed', progress.value); await nextTick(); resultModal.show() } else { errorMessage.value = progress.value.error?.message || 'フォルダ処理に失敗しました。'; logProcessingError('directory-processing-failed', new Error(errorMessage.value), { jobId }) } } }
  catch (error) { clearInterval(pollTimer); errorMessage.value = error.message; state.value = 'directoryError' }
}
async function openNative(path) { if (path) await window.pywebview?.api?.open_native_path(path) }
async function reloadModels() {
  try { await loadModels(); logProcessingInfo('model-list-reloaded', { modelCount: models.value.length }) }
  catch (error) { errorMessage.value = error.message; logProcessingError('model-list-reload-failed', error) }
}
function resetDrag() {
  dragDepth = 0
  dragging.value = false
}
function handleBrowserDragEnter(event) {
  event.preventDefault()
  if (locked.value || dropTimer) return
  dragDepth += 1
  dragging.value = true
}
function handleBrowserDragOver(event) {
  event.preventDefault()
  const blocked = locked.value || !!dropTimer
  if (event.dataTransfer) event.dataTransfer.dropEffect = blocked ? 'none' : 'copy'
  dragging.value = !blocked
}
function handleBrowserDragLeave() {
  dragDepth = Math.max(0, dragDepth - 1)
  if (!dragDepth) resetDrag()
}
function handleBrowserDrop(event) {
  event.preventDefault()
  resetDrag()
  if (locked.value || dropTimer) return
  const files = event.dataTransfer?.files
  if (files?.length !== 1) {
    errorMessage.value = '画像またはフォルダを1件だけドロップしてください。'
    return
  }
  const failed = () => {
    dropTimer = null
    errorMessage.value = 'ファイルの場所を取得できませんでした。エクスプローラーからもう一度ドロップしてください。'
  }
  try {
    // Send the native file in the drop event itself, before the drag data expires.
    dropTimer = window.setTimeout(failed, 5000)
    window.chrome.webview.postMessageWithAdditionalObjects('FilesDropped', files)
  } catch (error) {
    clearTimeout(dropTimer)
    failed()
    logProcessingError('native-drop-failed', error)
  }
}
onMounted(() => {
  window.autocensoringFlushSettings = flushSettingsForClose
  directoryModal = new Modal(directoryModalElement.value, { backdrop: 'static', keyboard: false })
  saveModal = new Modal(saveModalElement.value)
  resultModal = new Modal(resultModalElement.value)
  window.addEventListener('autocensoring-native-drop', handleNativeDrop)
  window.addEventListener('autocensoring-models-installed', reloadModels)
  window.addEventListener('dragenter', handleBrowserDragEnter)
  window.addEventListener('dragover', handleBrowserDragOver)
  window.addEventListener('dragleave', handleBrowserDragLeave)
  window.addEventListener('drop', handleBrowserDrop, true)
  modelsReady = reloadModels()
})
onBeforeUnmount(() => {
  delete window.autocensoringFlushSettings
  window.removeEventListener('autocensoring-native-drop', handleNativeDrop)
  window.removeEventListener('autocensoring-models-installed', reloadModels)
  window.removeEventListener('dragenter', handleBrowserDragEnter)
  window.removeEventListener('dragover', handleBrowserDragOver)
  window.removeEventListener('dragleave', handleBrowserDragLeave)
  window.removeEventListener('drop', handleBrowserDrop, true)
  clearTimeout(dropTimer)
  clearInterval(pollTimer)
})
</script>
<template>
  <div class="workspace d-flex">
    <ProcessingSidebar :settings="settings" :models="models" :disabled="locked" :valid="valid" />
    <main class="flex-grow-1 d-flex flex-column p-3 gap-3 overflow-auto">
      <div v-if="errorMessage" class="alert alert-danger mb-0">{{ errorMessage }}</div>
      <div v-if="persistenceError" class="alert alert-warning mb-0">{{ persistenceError }}</div>
      <div class="preview-grid d-grid gap-3 flex-grow-1"><InputPreviewPane :input="input" :result="result" :disabled="locked" :dragging="dragging"/><OutputPreviewPane :state="state" :result="result" :progress="progress" :zoom="zoom"/></div>
      <MainActionBar :state="state" :changed="changed" :valid="valid" @reprocess="processSingle" @save="save" @zoom-in="zoom=Math.min(3,zoom+.25)" @zoom-out="zoom=Math.max(.25,zoom-.25)" @zoom-reset="zoom=1"/>
    </main>
  </div>
  <div ref="directoryModalElement" class="modal fade" tabindex="-1"><div class="modal-dialog"><div class="modal-content"><div class="modal-header"><h2 class="modal-title fs-5">フォルダを一括処理します</h2></div><div class="modal-body"><div>対象フォルダ: {{ directoryInspection?.sourceDirectory }}</div><div>対象画像: {{ directoryInspection?.targetFileCount }}件</div><div>出力先: {{ directoryInspection?.outputDirectory }}</div><p class="mt-3">元画像は変更されません。既存出力は上書きされます。</p></div><div class="modal-footer"><button class="btn btn-secondary" data-bs-dismiss="modal" @click="state='idle'">キャンセル</button><button class="btn btn-primary" :disabled="!directoryInspection?.targetFileCount||!valid" @click="startDirectory">処理開始</button></div></div></div></div>
  <div ref="saveModalElement" class="modal fade" tabindex="-1"><div class="modal-dialog"><div class="modal-content"><div class="modal-header"><h2 class="modal-title fs-5">保存が完了しました</h2></div><div class="modal-body"><div>{{ saveResult?.filename }}</div><div class="text-break">{{ saveResult?.outputPath }}</div><div>使用モデル: {{ saveResult?.usedModels?.length }}件 / 検出領域: {{ saveResult?.detectionCount }}件</div></div><div class="modal-footer"><button class="btn btn-outline-primary" @click="openNative(saveResult?.outputPath)">保存先を開く</button><button class="btn btn-secondary" data-bs-dismiss="modal">閉じる</button></div></div></div></div>
  <div ref="resultModalElement" class="modal fade" tabindex="-1"><div class="modal-dialog modal-lg"><div class="modal-content"><div class="modal-header"><h2 class="modal-title fs-5">一括処理が完了しました</h2></div><div class="modal-body"><div>対象 {{ directoryResult?.totalFiles }}件 / 保存 {{ directoryResult?.censoredFiles }}件 / 未検出 {{ directoryResult?.undetectedFiles }}件 / 失敗 {{ directoryResult?.failedFiles }}件</div><div class="text-break">出力先: {{ directoryResult?.outputDirectory }}</div><ul v-if="directoryResult?.failures?.length"><li v-for="failure in directoryResult.failures.slice(0,20)" :key="failure.sourcePath">{{ failure.filename }}: {{ failure.message }}</li></ul><p v-if="directoryResult?.failures?.length > 20">ほか{{ directoryResult.failures.length - 20 }}件のエラーがあります。詳細は処理レポートを確認してください。</p></div><div class="modal-footer"><button class="btn btn-outline-primary" @click="openNative(directoryResult?.outputDirectory)">出力先を開く</button><button class="btn btn-outline-primary" @click="openNative(directoryResult?.reportPath)">レポートを開く</button><button class="btn btn-secondary" data-bs-dismiss="modal">閉じる</button></div></div></div></div>
</template>
<style scoped>.workspace{height:calc(100vh - 112px)}.preview-grid{grid-template-columns:minmax(360px,1fr) minmax(360px,1fr)}@media(max-width:1000px){.preview-grid{grid-template-columns:1fr;min-width:760px}}</style>
