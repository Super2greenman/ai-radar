<script setup lang="ts">
import { ref, computed } from "vue";
import { Download, ExternalLink } from "lucide-vue-next";
import type { Entry } from "./api";
import ArticleTranslation from "./ArticleTranslation.vue";
import NewsDigest from "./NewsDigest.vue";
const props = defineProps<{ report: Entry; translationEnabled: boolean }>();
defineEmits(["download", "ask"]);
const data = computed(() => props.report.structured_content);
const evidence = computed(() => data.value.evidence as Record<string, Entry>);
const canTranslate = computed(() =>
  Object.values(evidence.value).some((doc) => doc.translation_available),
);
const raw = ref(false);
const pageCount = computed(
  () => new Set(Object.values(evidence.value).map((e) => e.url)).size,
);
function cite(id: string) {
  const target = document.getElementById(
    "source-" + id,
  ) as HTMLDetailsElement | null;
  if (target) {
    target.open = true;
    target.scrollIntoView({ behavior: "smooth", block: "center" });
  }
}
</script>
<template>
  <div class="reading">
    <div class="row">
      <button class="primary" @click="$emit('download')">
        <Download />导出 Markdown</button
      ><button @click="$emit('ask')">继续追问</button
      ><button @click="raw = !raw">
        {{ raw ? "阅读模式" : "查看 Markdown" }}
      </button>
    </div>
    <pre v-show="raw">{{ report.markdown }}</pre>
    <p v-if="!raw && canTranslate">
      <small>{{
        translationEnabled
          ? "点击翻译会将所选来源的标题或摘录发送给已配置的模型服务，可能产生 API 费用。"
          : "在系统设置中启用对话模型后可翻译。"
      }}</small>
    </p>
    <NewsDigest
      v-if="data.summary"
      v-show="!raw"
      :data="data"
      :report-id="report.id"
      :translation-enabled="translationEnabled"
    />
    <div v-else v-show="!raw">
      <h2>{{ data.title }}</h2>
      <p>
        {{ data.mode }} ·
        {{ report.status === "partial" ? "部分完成" : "已完成" }}
      </p>
      <small
        >覆盖时间（UTC） {{ report.coverage_range.join(" 至 ") }}<br />生成于
        {{ data.generated }}</small
      >
      <h3>摘要</h3>
      <p v-if="Object.keys(data.evidence).length">
        引用 {{ Object.keys(data.evidence).length }} 个证据片段，来自
        {{ pageCount }} 个页面。来源独立性未经确认。
      </p>
      <p v-else>暂无符合条件的新情报。仅限已检索范围。</p>
      <template
        v-for="kind in ['事实', '影响分析', '历史变化', '建议关注', '冲突']"
      >
        <h3 v-if="data.claims.some((c: Entry) => c.kind === kind)">
          {{ kind }}
        </h3>
        <div
          v-for="c in data.claims.filter((c: Entry) => c.kind === kind)"
          class="claim"
        >
          {{ c.text }}
          <button v-for="k in c.citations" class="tag" @click="cite(k)">
            [{{ k }}]
          </button>
          <blockquote>{{ c.quote }}</blockquote>
        </div>
      </template>
      <h3>证据不足与冲突</h3>
      <ul>
        <li v-for="gap in data.gaps">{{ gap }}</li>
        <li>
          {{
            data.conflicts
              ? "发现疑似冲突，需进一步核实。"
              : "尚未独立核验，不排除来源间存在冲突。"
          }}
        </li>
      </ul>
      <h3>来源清单</h3>
      <div v-for="(d, k) in evidence" class="source">
        <a :href="d.url" target="_blank" rel="noreferrer"
          >[{{ k }}] {{ d.title }} <ExternalLink
        /></a>
        <small
          >{{ d.date }} · {{ d.trust }}
          {{ d.scope === "baseline" ? "· 历史基线" : "" }}</small
        >
        <p>{{ d.text.slice(0, 240) }}</p>
        <details :id="'source-' + k">
          <summary>查看完整证据片段</summary>
          <p>{{ d.text }}</p>
        </details>
        <ArticleTranslation
          v-if="d.translation_available"
          :path="`reports/${report.id}/evidence/${k}/translation`"
          :enabled="translationEnabled"
        />
      </div>
    </div>
  </div>
</template>
<style scoped>
h2 {
  margin-top: 24px;
}
.source {
  border-top: 1px solid #dee8ee;
  padding: 15px 0;
}
.source a {
  display: inline;
  font-size: 15px;
}
.source small {
  margin-top: 5px;
}
.claim,
li,
.source p {
  line-height: 1.9;
}
blockquote {
  border-left: 3px solid #28a697;
  margin: 8px 0 20px;
  background: #f5f8fa;
  padding: 10px 14px;
  color: #596b81;
}
</style>
