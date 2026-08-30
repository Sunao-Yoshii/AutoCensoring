import { computed, onBeforeUnmount, ref } from 'vue'
import {
  getModelInstallationJob,
  getModelInstallationStatus,
  retryModelInstallation,
  startModelInstallation
} from '../api/backendApi.js'
import { logDebug, logError, logInfo } from '../utils/debugLogger.js'

export function useModelInstallation() {
  const installState = ref('checking')
  const installed = ref(false)
  const errorMessage = ref('')
  const job = ref(null)
  let pollTimer = null
  const processing = computed(() => ['starting', 'running'].includes(installState.value))

  async function checkStatus() {
    installState.value = 'checking'
    try {
      const status = await getModelInstallationStatus()
      installed.value = status.installed === true
      installState.value = installed.value ? 'success' : 'waiting'
      logInfo('status-check-completed', status)
      return installed.value
    } catch (error) {
      fail(error)
      return false
    }
  }

  async function start() {
    installState.value = 'starting'
    errorMessage.value = ''
    try {
      const started = await startModelInstallation()
      logInfo('installation-job-started', started)
      await monitor(started.jobId)
    } catch (error) {
      fail(error)
    }
  }

  async function retry() {
    if (!job.value?.jobId) return
    installState.value = 'starting'
    errorMessage.value = ''
    try {
      await retryModelInstallation(job.value.jobId)
      await monitor(job.value.jobId)
    } catch (error) {
      fail(error)
    }
  }

  async function monitor(jobId) {
    try {
      job.value = await getModelInstallationJob(jobId)
      logDebug('installation-job-updated', {
        jobId, status: job.value.status, phase: job.value.phase,
        completedBytes: job.value.completedBytes, totalBytes: job.value.totalBytes
      })
      if (job.value.status === 'completed') {
        installed.value = true
        installState.value = 'success'
        logInfo('installation-succeeded', job.value)
      } else if (job.value.status === 'failed') {
        errorMessage.value = job.value.error?.message || 'モデルのインストールに失敗しました。'
        installState.value = 'error'
        logError('installation-failed', new Error(errorMessage.value), { code: job.value.error?.code })
      } else {
        installState.value = 'running'
        pollTimer = window.setTimeout(() => monitor(jobId), 500)
      }
    } catch (error) {
      fail(error)
    }
  }

  function fail(error) {
    errorMessage.value = error instanceof Error ? error.message : 'モデルのインストールに失敗しました。'
    installState.value = 'error'
    logError('installation-request-failed', error)
  }

  onBeforeUnmount(() => window.clearTimeout(pollTimer))
  return { installState, installed, errorMessage, job, processing, checkStatus, start, retry }
}
