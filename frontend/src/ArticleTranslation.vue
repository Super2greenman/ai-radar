<script setup lang="ts">
import { ref } from "vue";
import { Languages } from "lucide-vue-next";
import { api } from "./api";

type Translation = { title?: string; excerpt?: string };
const props = defineProps<{ path: string; enabled: boolean }>();
const result = ref<Translation>();
const expanded = ref(false);
const pending = ref(false);
const error = ref("");

async function toggle() {
  if (result.value) {
    expanded.value = !expanded.value;
    return;
  }
  if (!props.enabled || pending.value) return;
  pending.value = true;
  error.value = "";
  try {
    result.value = await api(props.path, undefined, "POST");
    expanded.value = true;
  } catch (e) {
    error.value = e instanceof Error ? e.message : "翻译失败，请重试";
  } finally {
    pending.value = false;
  }
}
</script>

<template>
  <div class="article-translation">
    <button
      type="button"
      :disabled="pending || (!enabled && !result)"
      :aria-busy="pending"
      :aria-expanded="expanded"
      @click="toggle"
    >
      <Languages aria-hidden="true" />
      {{
        pending
          ? "正在翻译…"
          : expanded
            ? "收起译文"
            : result
              ? "查看中文译文"
              : error
                ? "重试翻译"
                : "翻译成中文"
      }}
    </button>
    <p v-if="error" class="warn" role="alert">{{ error }}</p>
    <div v-if="expanded && result" class="translation-result" lang="zh-Hans">
      <small>AI 译文</small>
      <strong v-if="result.title">{{ result.title }}</strong>
      <p v-if="result.excerpt">{{ result.excerpt }}</p>
    </div>
  </div>
</template>

<style scoped>
.article-translation {
  margin: 10px 0 14px;
}
.translation-result {
  margin-top: 8px;
  border: 1px solid #dbe8e6;
  border-radius: 8px;
  background: #f3faf8;
  padding: 10px 12px;
  overflow-wrap: anywhere;
}
.translation-result strong {
  display: block;
  margin-top: 3px;
}
.translation-result p {
  margin: 6px 0 0;
  white-space: pre-wrap;
}
</style>
