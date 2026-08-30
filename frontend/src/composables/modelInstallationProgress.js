export function calculateInstallationPercent(progress = {}) {
  if (progress.totalBytes > 0) {
    return Math.max(0, Math.min(100, Math.round(progress.completedBytes / progress.totalBytes * 100)))
  }
  if (progress.totalFiles > 0) {
    return Math.max(0, Math.min(100, Math.round(progress.completedFiles / progress.totalFiles * 100)))
  }
  return 0
}
