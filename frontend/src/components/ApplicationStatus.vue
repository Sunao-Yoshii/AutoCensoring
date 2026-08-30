<script setup>
import { computed, onMounted, ref } from 'vue'
import { getHealth } from '../api/backendApi.js'

const status = ref('checking')
const applicationName = ref('')
const version = ref('')
const errorMessage = ref('')

const statusText = computed(() => ({
  checking: 'バックエンド接続確認中',
  connected: 'バックエンド接続済み',
  error: 'バックエンド接続失敗'
})[status.value])

const alertClass = computed(() => ({
  checking: 'alert-secondary',
  connected: 'alert-success',
  error: 'alert-danger'
})[status.value])

onMounted(async () => {
  try {
    const health = await getHealth()
    applicationName.value = health.application
    version.value = health.version
    status.value = 'connected'
  } catch (error) {
    errorMessage.value = error instanceof Error
      ? error.message
      : 'バックエンドへの接続を確認できませんでした。'
    status.value = 'error'
  }
})
</script>

<template>
  <div class="alert mb-0" :class="alertClass" role="status" aria-live="polite">
    <div class="fw-semibold">{{ statusText }}</div>
    <div v-if="status === 'connected'" class="small mt-1">
      {{ applicationName }} / Version {{ version }}
    </div>
    <div v-else-if="status === 'error'" class="small mt-1">{{ errorMessage }}</div>
  </div>
</template>
