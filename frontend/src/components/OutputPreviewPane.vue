<script setup>defineProps({ state:String, result:Object, progress:Object, zoom:Number })</script>
<template><section class="pane border rounded bg-white p-3 d-flex flex-column align-items-center justify-content-center">
  <div v-if="['singleProcessing','singleSaving','directoryProcessing'].includes(state)" class="text-center"><div class="spinner-border text-primary mb-3"></div><template v-if="state==='directoryProcessing'"><h2 class="h5">フォルダを処理しています。</h2><div>{{ progress.processedFiles }} / {{ progress.totalFiles }}</div><div class="small">{{ progress.currentFilename }}</div><div class="progress mt-3" style="width:280px"><div class="progress-bar" :style="{width:`${progress.totalFiles?progress.processedFiles/progress.totalFiles*100:0}%`}"></div></div></template><p v-else>画像を検出・処理しています。<br>しばらくお待ちください。</p></div>
  <template v-else-if="state==='singleReady'"><img :src="`${result.previewUrl}?v=${Date.now()}`" class="preview-image" :style="{transform:`scale(${zoom})`}" alt="処理後画像"><div class="small mt-3">検出領域 {{ result.detectionCount }}件 / 使用モデル {{ result.usedModels.length }}件 / 表示倍率 {{ Math.round(zoom * 100) }}%</div></template>
  <div v-else-if="state==='settingsChanged'" class="text-center"><h2 class="h5">設定が変更されています。</h2><p>現在の設定を反映するには再処理してください。</p></div>
  <div v-else-if="state==='singleUndetected'" class="text-center"><h2 class="h5">有効な検出領域は見つかりませんでした。</h2><p>この画像は保存対象になりません。</p></div>
  <div v-else-if="state.endsWith('Error')" class="text-center text-danger">画像の処理に失敗しました。<br>ファイルまたは設定を確認してください。</div>
  <p v-else class="text-secondary">処理後の画像がここに表示されます</p>
</section></template>
<style scoped>.pane{min-width:360px;min-height:420px;overflow:auto}.preview-image{max-width:100%;max-height:58vh;transform-origin:center;transition:transform .15s}</style>
