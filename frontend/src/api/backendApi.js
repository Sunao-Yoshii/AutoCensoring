import axios from 'axios'
import {
  logDebug,
  logError,
  logInfo
} from '../utils/debugLogger.js'
import { logProcessingDebug, logProcessingError } from '../utils/debugLogger.js'

const apiClient = axios.create({
  baseURL: '/api',
  timeout: 10000,
  headers: {
    'Content-Type': 'application/json'
  }
})

export async function getHealth() {
  try {
    const response = await apiClient.get('/health')
    return response.data
  } catch (error) {
    throw new Error('バックエンドへの接続を確認できませんでした。', { cause: error })
  }
}

export async function getModelInstallationStatus() {
  const startedAt = performance.now()
  logDebug('status-request-started')
  try {
    const response = await apiClient.get('/model-installation/status')
    logInfo('status-request-completed', {
      installed: response.data.installed,
      elapsedMilliseconds: Math.round(performance.now() - startedAt)
    })
    return response.data
  } catch (error) {
    logError('status-request-failed', error, {
      elapsedMilliseconds: Math.round(performance.now() - startedAt)
    })
    throw toApplicationError(error, 'モデルのインストール状態を確認できませんでした。')
  }
}

export async function startModelInstallation() {
  try { return (await apiClient.post('/model-installation/start', {}, { timeout: 0 })).data }
  catch (error) { throw toApplicationError(error, 'モデルのインストールを開始できませんでした。') }
}

export async function getModelInstallationJob(jobId) {
  try { return (await apiClient.get(`/model-installation/jobs/${jobId}`)).data }
  catch (error) { throw toApplicationError(error, 'モデルのインストール状況を取得できませんでした。') }
}

export async function retryModelInstallation(jobId) {
  try { return (await apiClient.post(`/model-installation/jobs/${jobId}/retry`, {}, { timeout: 0 })).data }
  catch (error) { throw toApplicationError(error, 'モデルのインストールを再試行できませんでした。') }
}

function toApplicationError(error, fallbackMessage) {
  const message = error?.response?.data?.error?.message || fallbackMessage
  const applicationError = new Error(message, { cause: error })
  applicationError.code = error?.response?.data?.error?.code
  return applicationError
}

async function postJson(url, data) {
  const startedAt = performance.now()
  logProcessingDebug('api-request-started', { url, inputId: data?.inputId })
  try {
    const response = await apiClient.post(url, data, { timeout: 0 })
    logProcessingDebug('api-request-completed', { url, status: response.status,
      elapsedMilliseconds: Math.round(performance.now() - startedAt) })
    return response.data
  } catch (error) {
    logProcessingError('api-request-failed', error, { url,
      elapsedMilliseconds: Math.round(performance.now() - startedAt) })
    throw toApplicationError(error, '画像処理に失敗しました。')
  }
}

export async function getModels() {
  try { return (await apiClient.get('/models', { timeout: 0 })).data }
  catch (error) { throw toApplicationError(error, 'モデル一覧を取得できませんでした。') }
}

export async function getApplicationSettings() {
  try { return (await apiClient.get('/settings')).data }
  catch (error) { throw toApplicationError(error, '保存済み設定を取得できませんでした。') }
}

export async function saveApplicationSettings(settings) {
  try { return (await apiClient.put('/settings', { settings })).data }
  catch (error) { throw toApplicationError(error, '設定を保存できませんでした。') }
}

export const processSingleImage = (inputId, settings) => postJson('/image-processing/process-single', { inputId, settings })
export const saveSingleImage = inputId => postJson('/image-processing/save-single', { inputId })
export const inspectDirectory = inputId => postJson('/image-processing/inspect-directory', { inputId })
export const startDirectoryProcessing = (inputId, settings) => postJson('/image-processing/process-directory', { inputId, settings })
export async function getProcessingJob(jobId) {
  try {
    const data = (await apiClient.get(`/image-processing/jobs/${jobId}`)).data
    logProcessingDebug('job-status-received', { jobId, status: data.status,
      processedFiles: data.processedFiles, totalFiles: data.totalFiles })
    return data
  }
  catch (error) { throw toApplicationError(error, '処理状況を取得できませんでした。') }
}
