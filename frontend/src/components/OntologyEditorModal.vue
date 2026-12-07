<template>
  <div class="ont-mask" @click.self="$emit('close')">
    <div class="ont-modal">
      <div class="ont-head">
        <div>
          <h3>领域本体管理与扩展（Ontology v{{ draft.version }}）</h3>
          <p class="ont-sub">
            先定义清晰宽泛的实体类别与语义关系，知识图谱将严格遵循此本体抽取三元组，也可随时手动增改后更新图谱。
          </p>
        </div>
        <button type="button" class="icon-btn" @click="$emit('close')">
          <Icon name="close" :size="20" />
        </button>
      </div>

      <div class="ont-body">
        <div class="ont-meta-grid">
          <label class="ont-field">
            <span>本体名称</span>
            <input v-model="draft.title" class="input" placeholder="例如：数字人文跨语种文献领域本体" />
          </label>
          <label class="ont-field">
            <span>主题域概括</span>
            <input v-model="draft.domain_summary" class="input" placeholder="概述本体覆盖的学科领域与关键实体范畴" />
          </label>
        </div>

        <div class="ont-ai-row">
          <button
            type="button"
            class="btn"
            :disabled="loading"
            @click="onAiExpand"
          >
            <Icon name="sparkles" :size="16" />
            {{ loading ? '正在基于馆藏扩充...' : '大模型基于全库智能扩充本体' }}
          </button>
          <span class="ont-tip">自动结合馆藏新文献提炼新实体类目与关系词，不覆盖您手动添加的条目。</span>
        </div>

        <!-- Entity Classes -->
        <section class="ont-sec">
          <div class="ont-sec-head">
            <strong>实体类型（{{ draft.entity_types.length }} 类）</strong>
            <button type="button" class="btn btn-sm" @click="addEntityType">+ 新增实体类型</button>
          </div>
          <div class="ont-rows">
            <div v-for="(et, idx) in draft.entity_types" :key="idx" class="ont-row">
              <input v-model="et.color" type="color" class="ont-color" title="节点配色" />
              <input v-model="et.name" class="input ont-name" placeholder="类型名（如：故事母题）" />
              <input v-model="et.description" class="input ont-desc" placeholder="定义与适用范围" />
              <input
                :value="et.aliases.join('、')"
                class="input ont-aliases"
                placeholder="别名（顿号分隔）"
                @input="et.aliases = parseCommaList(($event.target as HTMLInputElement).value)"
              />
              <button
                type="button"
                class="btn btn-sm btn-danger-outline"
                :disabled="draft.entity_types.length <= 2"
                @click="draft.entity_types.splice(idx, 1)"
              >
                删
              </button>
            </div>
          </div>
        </section>

        <!-- Relation Predicates -->
        <section class="ont-sec">
          <div class="ont-sec-head">
            <strong>关系谓词（{{ draft.relation_types.length }} 种）</strong>
            <button type="button" class="btn btn-sm" @click="addRelationType">+ 新增关系类型</button>
          </div>
          <div class="ont-rows">
            <div v-for="(rt, idx) in draft.relation_types" :key="idx" class="ont-row rel">
              <input v-model="rt.name" class="input ont-name" placeholder="关系词（如：翻译改编）" />
              <input v-model="rt.description" class="input ont-desc" placeholder="关系语义约束说明" />
              <input
                :value="rt.source_types.join('、')"
                class="input ont-aliases"
                placeholder="主体类目（顿号分隔）"
                @input="rt.source_types = parseCommaList(($event.target as HTMLInputElement).value)"
              />
              <input
                :value="rt.target_types.join('、')"
                class="input ont-aliases"
                placeholder="客体类目（顿号分隔）"
                @input="rt.target_types = parseCommaList(($event.target as HTMLInputElement).value)"
              />
              <button
                type="button"
                class="btn btn-sm btn-danger-outline"
                :disabled="draft.relation_types.length <= 2"
                @click="draft.relation_types.splice(idx, 1)"
              >
                删
              </button>
            </div>
          </div>
        </section>
      </div>

      <div class="ont-foot">
        <button type="button" class="btn" @click="$emit('close')">取消</button>
        <button type="button" class="btn" :disabled="loading" @click="saveOnly">
          仅保存本体定义
        </button>
        <button type="button" class="btn btn-primary" :disabled="loading" @click="saveAndRebuildKg">
          {{ loading ? '处理中...' : '保存本体并重抽更新知识图谱' }}
        </button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { reactive, watch } from 'vue'
import Icon from './Icon.vue'
import type { LibraryOntology } from '@/types/ocr'

const props = defineProps<{
  ontology: LibraryOntology
  loading?: boolean
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'expand'): void
  (e: 'save', payload: LibraryOntology, rebuildAfter: boolean): void
}>()

function cloneOnt(src: LibraryOntology): LibraryOntology {
  return {
    title: src.title || '数字人文跨语种文献领域本体',
    domain_summary: src.domain_summary || '',
    version: src.version || 1,
    entity_types: (src.entity_types || []).map((e) => ({ ...e, aliases: [...(e.aliases || [])] })),
    relation_types: (src.relation_types || []).map((r) => ({
      ...r,
      source_types: [...(r.source_types || [])],
      target_types: [...(r.target_types || [])],
    })),
  }
}

const draft = reactive<LibraryOntology>(cloneOnt(props.ontology))

watch(
  () => props.ontology,
  (next) => {
    const cloned = cloneOnt(next)
    draft.title = cloned.title
    draft.domain_summary = cloned.domain_summary
    draft.version = cloned.version
    draft.entity_types = cloned.entity_types
    draft.relation_types = cloned.relation_types
  },
  { deep: true }
)

function parseCommaList(raw: string): string[] {
  return raw
    .split(/[,，、;；]+/)
    .map((s) => s.trim())
    .filter(Boolean)
}

function addEntityType() {
  draft.entity_types.push({
    name: '',
    description: '',
    color: '#6366f1',
    aliases: [],
  })
}

function addRelationType() {
  draft.relation_types.push({
    name: '',
    description: '',
    source_types: [],
    target_types: [],
  })
}

function onAiExpand() {
  emit('expand')
}

function sanitized(): LibraryOntology {
  return {
    title: draft.title.trim() || '领域本体模型',
    domain_summary: draft.domain_summary.trim(),
    version: draft.version,
    entity_types: draft.entity_types.filter((e) => e.name.trim()),
    relation_types: draft.relation_types.filter((r) => r.name.trim()),
  }
}

function saveOnly() {
  emit('save', sanitized(), false)
}

function saveAndRebuildKg() {
  emit('save', sanitized(), true)
}
</script>

<style scoped>
.ont-mask {
  position: fixed;
  inset: 0;
  z-index: 300;
  background: rgba(15, 23, 42, 0.45);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 18px;
}
.ont-modal {
  width: min(920px, 100%);
  max-height: 88vh;
  background: #ffffff;
  border-radius: 14px;
  border: 1px solid var(--c-border);
  box-shadow: 0 24px 60px rgba(15, 23, 42, 0.28);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.ont-head {
  padding: 14px 18px;
  border-bottom: 1px solid var(--c-border);
  background: #f8fafc;
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}
.ont-head h3 {
  margin: 0;
  font-size: 16px;
}
.ont-sub {
  margin: 3px 0 0;
  font-size: 12px;
  color: var(--c-text-muted);
}
.ont-body {
  padding: 16px 18px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.ont-meta-grid {
  display: grid;
  grid-template-columns: 1fr 1.6fr;
  gap: 10px;
}
.ont-field {
  display: flex;
  flex-direction: column;
  gap: 5px;
  font-size: 12px;
  font-weight: 600;
  color: var(--c-text-2);
}
.ont-ai-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  padding: 9px 12px;
  background: #f5f3ff;
  border: 1px solid #ddd6fe;
  border-radius: 10px;
}
.ont-tip {
  font-size: 12px;
  color: #5b21b6;
}
.ont-sec {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.ont-sec-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 13.5px;
}
.ont-rows {
  display: flex;
  flex-direction: column;
  gap: 7px;
}
.ont-row {
  display: grid;
  grid-template-columns: 34px 135px 1.2fr 1fr 44px;
  gap: 7px;
  align-items: center;
}
.ont-row.rel {
  grid-template-columns: 135px 1.2fr 1fr 1fr 44px;
}
.ont-color {
  width: 34px;
  height: 32px;
  border: 1px solid var(--c-border);
  border-radius: 6px;
  padding: 2px;
  background: #ffffff;
  cursor: pointer;
}
.btn-sm {
  height: 28px;
  padding: 0 9px;
  font-size: 12px;
}
.ont-foot {
  padding: 12px 18px;
  border-top: 1px solid var(--c-border);
  background: #f8fafc;
  display: flex;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 8px;
}
@media (max-width: 720px) {
  .ont-meta-grid,
  .ont-row,
  .ont-row.rel {
    grid-template-columns: 1fr;
  }
}
</style>
