const PREFIX = '[AutoCensoring][ModelInstallation]'

export function logDebug(event, details = {}) {
  console.debug(`${PREFIX} ${new Date().toISOString()} ${event}`, details)
}

export function logInfo(event, details = {}) {
  console.info(`${PREFIX} ${new Date().toISOString()} ${event}`, details)
}

export function logWarning(event, details = {}) {
  console.warn(`${PREFIX} ${new Date().toISOString()} ${event}`, details)
}

export function logError(event, error, details = {}) {
  console.error(`${PREFIX} ${new Date().toISOString()} ${event}`, {
    ...details,
    error: summarizeError(error)
  })
}

export function summarizeFile(file) {
  if (!file) return null
  return {
    name: file.name,
    size: file.size,
    type: file.type || '(not provided)',
    lastModified: file.lastModified
  }
}

function summarizeError(error) {
  return {
    name: error?.name || 'Error',
    message: error?.message || String(error),
    status: error?.response?.status,
    code: error?.response?.data?.error?.code
  }
}

function processingMessage(level, event, details) {
  console[level](`[AutoCensoring][ImageProcessing] ${new Date().toISOString()} ${event}`, details)
}

export const logProcessingDebug = (event, details = {}) => processingMessage('debug', event, details)
export const logProcessingInfo = (event, details = {}) => processingMessage('info', event, details)
export function logProcessingError(event, error, details = {}) {
  processingMessage('error', event, { ...details, error: summarizeError(error) })
}
