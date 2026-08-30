<script setup>
import { Modal } from 'bootstrap'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useModelInstallation } from '../composables/useModelInstallation.js'
import { calculateInstallationPercent } from '../composables/modelInstallationProgress.js'
import { logInfo, logWarning } from '../utils/debugLogger.js'

const modalElement = ref(null)
let modal = null
const { installState, installed, errorMessage, job, processing, checkStatus, start, retry } = useModelInstallation()
const phaseLabels = {
  preparing: '準備中', inspecting: 'リポジトリ情報取得中', downloading: 'ダウンロード中',
  validating: 'ファイル検証中', model_loading: 'モデル読込検証中', installing: '正式配置中',
  manifest_writing: 'インストール情報保存中', completed: 'インストール完了', error: 'エラー'
}
const repositoryLabels = {
  '01miku/anime-nsfw-segm-yolo26': 'anime-nsfw-segm-yolo26',
  'NSFW-API/NSFW_Segmentation': 'NSFW_Segmentation',
  'erax-ai/EraX-NSFW-V1.0': 'EraX-NSFW-V1.0 Medium'
}
const overallPercent = computed(() => calculateInstallationPercent(job.value || {}))

function formatBytes(value) {
  if (!Number.isFinite(value) || value <= 0) return '0 MB'
  return `${(value / 1024 / 1024).toFixed(1)} MB`
}
function preventPrematureHide(event) {
  if (!installed.value) {
    event.preventDefault()
    logWarning('modal-hide-prevented', { state: installState.value })
  }
}
async function exitApplication() {
  await window.pywebview?.api?.close_application()
}

watch(installState, async value => {
  if (value !== 'success') return
  await nextTick()
  await new Promise(resolve => window.setTimeout(resolve, 800))
  modal.hide()
  window.dispatchEvent(new CustomEvent('autocensoring-models-installed'))
})

onMounted(async () => {
  modal = new Modal(modalElement.value, { backdrop: 'static', keyboard: false, focus: true })
  modalElement.value.addEventListener('hide.bs.modal', preventPrematureHide)
  if (!await checkStatus()) {
    modal.show()
    logInfo('automatic-installation-requested')
    await start()
  }
})
onBeforeUnmount(() => {
  modalElement.value?.removeEventListener('hide.bs.modal', preventPrematureHide)
  modal?.dispose()
})
</script>

<template>
  <div ref="modalElement" class="modal fade" data-bs-backdrop="static" data-bs-keyboard="false"
       tabindex="-1" aria-labelledby="model-installation-title">
    <div class="modal-dialog modal-dialog-centered modal-dialog-scrollable modal-lg">
      <div class="modal-content">
        <div class="modal-header"><h1 id="model-installation-title" class="modal-title fs-4">初回セットアップ</h1></div>
        <div class="modal-body p-4">
          <p>AutoCensoringの実行に必要な検出モデルを<br>Hugging Faceからダウンロードしています。</p>
          <p>ダウンロードとモデル検証が完了するまで、そのままお待ちください。</p>
          <h2 class="h6 mt-4">導入するモデル</h2>
          <div v-for="repository in (job?.repositories || [
                 {repositoryId:'01miku/anime-nsfw-segm-yolo26',status:'waiting'},
                 {repositoryId:'NSFW-API/NSFW_Segmentation',status:'waiting'},
                 {repositoryId:'erax-ai/EraX-NSFW-V1.0',status:'waiting'}])"
               :key="repository.repositoryId" class="border rounded p-2 mb-2">
            <div class="d-flex justify-content-between"><span>{{ repositoryLabels[repository.repositoryId] }}</span><span>{{ repository.status }}</span></div>
            <div class="small text-secondary">配布元: {{ repository.repositoryId.split('/')[0] }}</div>
            <div v-if="repository.totalBytes || repository.totalFiles" class="progress mt-2" style="height:6px"><div class="progress-bar" :style="{width:`${repository.totalBytes ? repository.completedBytes/repository.totalBytes*100 : repository.completedFiles/repository.totalFiles*100}%`}"></div></div>
          </div>
          <template v-if="processing || installState === 'checking'">
            <div class="d-flex align-items-center gap-3 mt-4"><div class="spinner-border text-primary"></div><strong>{{ phaseLabels[job?.phase] || '準備中' }}</strong></div>
            <div v-if="job?.currentFilename" class="small text-break mt-2">{{ job.currentFilename }}</div>
            <div class="progress mt-3"><div class="progress-bar" :style="{width:`${overallPercent}%`}">{{ overallPercent }}%</div></div>
            <div class="small mt-1">{{ formatBytes(job?.completedBytes) }} / {{ formatBytes(job?.totalBytes) }}</div>
          </template>
          <div v-else-if="installState === 'success'" class="alert alert-success mt-4 mb-0">モデルのインストールが完了しました。</div>
          <div v-else-if="installState === 'error'" class="alert alert-danger mt-4 mb-0">
            <div>{{ errorMessage }}</div>
            <div class="d-flex gap-2 mt-3"><button class="btn btn-primary" @click="retry">再試行</button><button class="btn btn-outline-secondary" @click="exitApplication">アプリケーションを終了</button></div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
