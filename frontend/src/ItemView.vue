<script setup lang="ts">
import { Star, EyeOff, ExternalLink, ArrowUpRight } from "lucide-vue-next";
import { format, type Entry } from "./api";
import ArticleTranslation from "./ArticleTranslation.vue";
const props = defineProps<{
  detail: Entry;
  timezone: string;
  translationEnabled: boolean;
}>();
const date = (s: string) => format(s, props.timezone);
defineEmits(["feedback", "ask"]);
</script>
<template>
  <div v-if="detail" class="reading">
    <h2>{{ detail.title }}</h2>
    <p>
      发布 {{ date(detail.published_at) }} · 抓取 {{ date(detail.fetched_at) }}
    </p>
    <div class="row">
      <a :href="detail.canonical_url" target="_blank" rel="noreferrer"
        >查看原文 <ExternalLink /></a
      ><button @click="$emit('feedback', 'favorite')">
        <Star />{{ detail.action === "favorite" ? "取消收藏" : "收藏" }}</button
      ><button @click="$emit('feedback', 'ignore')">
        <EyeOff />{{ detail.action === "ignore" ? "恢复" : "忽略" }}</button
      ><button @click="$emit('ask')">追问</button>
    </div>
    <h3>来源陈述</h3>
    <template v-if="detail.translation_available">
      <small>{{
        translationEnabled
          ? "点击翻译会将标题或摘录发送给已配置的模型服务，可能产生 API 费用。"
          : "在系统设置中启用对话模型后可翻译。"
      }}</small>
      <ArticleTranslation
        :key="detail.versions[0].id"
        :path="`items/${detail.id}/versions/${detail.versions[0].id}/translation`"
        :enabled="translationEnabled"
      />
    </template>
    <p>{{ detail.versions[0].snapshot.content || "来源没有正文摘录" }}</p>
    <h3>排序分析</h3>
    <p>
      重要度 {{ detail.score }} ·
      <span v-for="(v, k) in detail.reasons"
        >{{ k }} {{ Array.isArray(v) ? v.join("、") || "无" : v }}　</span
      >
    </p>
    <h3>待验证内容</h3>
    <p>{{ detail.meta.trust }}。尚未确认独立性和实际影响。</p>
    <a
      v-for="r in detail.related"
      :href="r.url"
      target="_blank"
      rel="noreferrer"
      >{{ r.name }} <ArrowUpRight
    /></a>
    <h3>证据片段与版本</h3>
    <details v-for="c in detail.chunks">
      <summary>{{ c.id.slice(0, 10) }} · {{ c.embedding_version }}</summary>
      <p>{{ c.text }}</p>
    </details>
    <details v-for="v in detail.versions">
      <summary>{{ date(v.observed_at) }} 快照</summary>
      <p>{{ v.snapshot.content }}</p>
    </details>
  </div>
</template>
