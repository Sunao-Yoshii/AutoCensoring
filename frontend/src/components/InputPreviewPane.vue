<script setup>defineProps({ input: Object, result: Object, disabled: Boolean, dragging: Boolean })</script>
<template>
  <section class="pane border rounded bg-white p-3 d-flex flex-column align-items-center justify-content-center" :class="{'drop-active':dragging}">
    <template v-if="input?.type === 'file'">
      <img :src="`/api/image-processing/source/${input.inputId}`" class="preview-image" alt="元画像">
      <div class="mt-3 w-100 small"><strong>{{ input.filename }}</strong><div v-if="result">{{ result.width }} × {{ result.height }} / {{ result.format }}</div><div class="text-truncate" :title="input.path">{{ input.path }}</div></div>
    </template>
    <template v-else><h2 class="h5">{{ dragging ? 'ここにドロップしてください' : '画像またはフォルダを\nここへドラッグ＆ドロップ' }}</h2><p class="text-secondary text-center mb-0">画像: 処理後にプレビューを確認して保存します。<br>フォルダ: 直下の対応画像を一括処理します。</p></template>
  </section>
</template>
<style scoped>.pane{min-width:360px;min-height:420px;white-space:pre-line}.drop-active{border-color:#0d6efd!important;background:#e7f1ff!important}.preview-image{max-width:100%;max-height:58vh;image-rendering:auto}</style>
