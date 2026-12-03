<template>
  <div class="typo-bar">
    <select v-model="store.typography.serifPreset" class="field-select" aria-label="衬线字型">
      <option value="classic">典籍宋体</option>
      <option value="editorial">刊物衬线</option>
      <option value="multilingual">高棉多语衬线</option>
    </select>

    <select v-model.number="store.typography.fontSizePt" class="field-select" aria-label="字号">
      <option :value="14">14pt</option>
      <option :value="15">15pt</option>
      <option :value="16">16pt</option>
      <option :value="18">18pt</option>
      <option :value="20">20pt</option>
      <option :value="22">22pt</option>
      <option :value="24">24pt</option>
    </select>

    <select v-model.number="store.typography.lineHeight" class="field-select" aria-label="行距">
      <option :value="1.6">行距 1.6</option>
      <option :value="1.85">行距 1.85</option>
      <option :value="2.1">行距 2.1</option>
    </select>

    <select v-model="store.typography.paperTheme" class="field-select" aria-label="纸张主题">
      <option value="ivory">宣纸主题</option>
      <option value="parchment">典籍米黄</option>
      <option value="white">纯白对比</option>
      <option value="ink">墨夜主题</option>
    </select>

    <button
      class="btn"
      :class="{ 'btn-active': store.typography.letterSpacing === 'wide' }"
      @click="
        store.typography.letterSpacing =
          store.typography.letterSpacing === 'wide' ? 'normal' : 'wide'
      "
    >
      舒展字距
    </button>

    <button
      class="btn"
      :class="{ 'btn-active': store.typography.showLanguageTags }"
      @click="store.typography.showLanguageTags = !store.typography.showLanguageTags"
    >
      语种标注
    </button>

    <button
      class="btn"
      :class="{ 'btn-active': store.typography.showBlockBorders }"
      @click="store.typography.showBlockBorders = !store.typography.showBlockBorders"
    >
      区块框线
    </button>
  </div>
</template>

<script setup lang="ts">
import { useOcrStore } from '@/stores/ocrStore'

const store = useOcrStore()
</script>

<style scoped>
.typo-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 18px;
  border-bottom: 1px solid var(--border-main);
  background: var(--bg-elevated);
  flex-wrap: wrap;
}
</style>
