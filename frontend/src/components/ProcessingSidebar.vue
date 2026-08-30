<script setup>
const props = defineProps({ settings: Object, models: Array, disabled: Boolean, valid: Boolean })

function selected(modelId, classId) {
  return props.settings.models.find(item => item.modelId === modelId)?.classIds.includes(classId) || false
}
function toggle(modelId, classId, checked) {
  const index = props.settings.models.findIndex(item => item.modelId === modelId)
  if (checked) {
    if (index < 0) props.settings.models.push({ modelId, classIds: [classId] })
    else if (!props.settings.models[index].classIds.includes(classId)) props.settings.models[index].classIds.push(classId)
  } else if (index >= 0) {
    props.settings.models[index].classIds = props.settings.models[index].classIds.filter(value => value !== classId)
    if (!props.settings.models[index].classIds.length) props.settings.models.splice(index, 1)
  }
}
</script>
<template>
  <aside class="processing-sidebar border-end bg-white p-3 overflow-auto">
    <fieldset :disabled="disabled">
      <legend class="h5">処理設定</legend>
      <h2 class="h6 mt-4 border-bottom pb-2">モザイク</h2>
      <label class="form-label">モザイクの荒さ <span class="float-end">{{ settings.mosaicBlockPercent }}%</span></label>
      <input v-model.number="settings.mosaicBlockPercent" class="form-range" type="range" min="0.1" max="10" step="0.1">
      <label class="form-label">境界バッファ <span class="float-end">{{ settings.maskBufferPercent }}%</span></label>
      <input v-model.number="settings.maskBufferPercent" class="form-range" type="range" min="0" max="10" step="0.1">
      <label class="form-label">境界フェザー <span class="float-end">{{ settings.featherPercent }}%</span></label>
      <input v-model.number="settings.featherPercent" class="form-range" type="range" min="0" max="2" step="0.1">
      <h2 class="h6 mt-4 border-bottom pb-2">検出</h2>
      <label class="form-label">検出信頼度</label>
      <input v-model.number="settings.confidenceThreshold" class="form-control mb-3" type="number" min="0.01" max="1" step="0.01">
      <label class="form-label">最小検出サイズ (%)</label>
      <input v-model.number="settings.minimumDetectionAreaPercent" class="form-control mb-3" type="number" min="0" max="1" step="0.001">
      <div class="form-label">検出対象</div>
      <details v-for="model in models" :key="model.modelId" class="border rounded p-2 mb-2" :open="model.selectedByDefault">
        <summary class="small fw-semibold text-break">{{ model.displayName }} <span class="badge text-bg-secondary">{{ model.task }}</span></summary>
        <div class="small text-secondary text-break mt-1">{{ model.repositoryId }}</div>
        <div v-for="item in model.classes" :key="item.id" class="form-check mt-1">
          <input :id="`${model.modelId}-${item.id}`" class="form-check-input" type="checkbox"
                 :checked="selected(model.modelId,item.id)"
                 @change="toggle(model.modelId,item.id,$event.target.checked)">
          <label class="form-check-label small" :for="`${model.modelId}-${item.id}`">{{ item.name }}</label>
        </div>
      </details>
      <div v-if="!settings.models.length" class="text-danger small mt-2">検出クラスを1件以上選択してください。</div>
      <div v-if="!valid" class="text-danger small mt-2">設定値を指定範囲内で入力してください。</div>
    </fieldset>
  </aside>
</template>
<style scoped>.processing-sidebar{width:300px;min-width:300px;height:calc(100vh - 112px)}</style>
