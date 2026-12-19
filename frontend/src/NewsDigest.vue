<script setup lang="ts">
import { computed } from "vue";
import { ArrowUpRight, Flame, Newspaper } from "lucide-vue-next";
import { format, type Entry } from "./api";
import ArticleTranslation from "./ArticleTranslation.vue";
const props = defineProps<{
  data: Entry;
  reportId: string;
  translationEnabled: boolean;
}>();
const evidence = computed(() => props.data.evidence as Record<string, Entry>);
const collection = computed(() => props.data.collection);
const zone = computed(() => props.data.period.split(" · ")[1]);
const answers = computed(() =>
  (props.data.summary as string[]).map((line) => {
    const match = line.match(/ \[(E\d+)\]$/);
    return match && evidence.value[match[1]]
      ? {
          text: line.slice(0, match.index),
          id: match[1],
          url: evidence.value[match[1]].url,
        }
      : { text: line };
  }),
);
const events = computed<Entry[]>(() => {
  if (Array.isArray(props.data.events)) return props.data.events as Entry[];
  return Object.entries(evidence.value).map(([key, doc]) => ({
    id: key,
    title: doc.title,
    summary: doc.excerpt || "",
    summary_facts: [],
    summary_kind: doc.excerpt ? "来源摘要摘录" : "标题摘录",
    evidence_ids: [key],
    sources: [doc.source],
    source_count: 1,
    publisher_count: doc.community ? 0 : 1,
    heat_score: 0,
    has_community: !!doc.community,
  }));
});
const groups = computed(() => [
  {
    label: "近期资讯与热点聚合",
    icon: Newspaper,
    items: events.value.filter((event) =>
      event.evidence_ids?.some(
        (key: string) => !evidence.value[key]?.community,
      ),
    ),
  },
  {
    label: "社区热议",
    icon: Flame,
    items: events.value.filter(
      (event) =>
        event.has_community &&
        !event.evidence_ids?.some(
          (key: string) => !evidence.value[key]?.community,
        ),
    ),
  },
]);
</script>
<template>
  <div class="digest">
    <h2>{{ data.title }}</h2>
    <small>{{ data.period }}</small>
    <div v-if="collection" class="collection">
      <div class="band">
        <small
          >最近成功采集
          {{
            collection.last_success_at
              ? format(collection.last_success_at, zone)
              : "暂无记录"
          }}</small
        >
        <small
          >本次成功 {{ collection.successful_sources }}/{{
            collection.source_count
          }}
          个来源</small
        >
        <small>新入库 {{ collection.new_items }} 条</small>
      </div>
      <p v-if="!collection.source_count" class="warn">
        热点主题未关联可采集来源。
      </p>
      <p v-else-if="!collection.successful_sources" class="warn">
        本次来源均刷新失败。{{
          events.length ? "以下为历史归档结果。" : "当前无法判断是否有新资讯。"
        }}
      </p>
      <p
        v-else-if="collection.successful_sources < collection.source_count"
        class="warn"
      >
        部分来源刷新失败，结果可能包含归档记录。
      </p>
      <details v-if="collection.sources.length">
        <summary>查看采集明细</summary>
        <ul>
          <li v-for="source in collection.sources" :key="source.name">
            {{ source.name }} ·
            {{
              source.status === "ok"
                ? `窗口内 ${source.matched} 条，新入库 ${source.new_items} 条`
                : "刷新失败"
            }}
            <template
              v-if="source.status === 'failed' && source.last_success_at"
            >
              · 上次成功 {{ format(source.last_success_at, zone) }}
            </template>
          </li>
        </ul>
      </details>
    </div>
    <div class="answer">
      <p v-for="answer in answers" :key="answer.text">
        {{ answer.text }}
        <a v-if="answer.url" :href="answer.url" target="_blank" rel="noreferrer"
          >[{{ answer.id }}]</a
        >
      </p>
    </div>
    <template v-for="group in groups" :key="group.label">
      <h3 v-if="group.items.length">
        <component :is="group.icon" /> {{ group.label }}
      </h3>
      <section v-for="(event, i) in group.items" :key="event.id" class="event">
        <div class="band">
          <span>{{ i + 1 }}</span>
          <small>
            {{ event.source_count }} 个总来源 ·
            {{ event.publisher_count }} 个资讯来源
            <template v-if="event.heat_score"
              >· 参考热度 {{ event.heat_score }}/100</template
            >
          </small>
        </div>
        <details v-if="event.heat_signals?.weights" class="heat-details">
          <summary>热度分构成</summary>
          <p
            v-if="
              event.heat_signals.weights.hacker_news_engagement !== undefined
            "
          >
            Hacker News 互动
            {{ event.heat_signals.hacker_news_engagement_score }}/100 ×
            {{ event.heat_signals.weights.hacker_news_engagement }}% + 来源覆盖
            {{ event.heat_signals.publisher_coverage_score }}/100 ×
            {{ event.heat_signals.weights.publisher_coverage }}% + 新鲜度
            {{ event.heat_signals.freshness_score }}/100 ×
            {{ event.heat_signals.weights.freshness }}%
          </p>
          <p v-else>
            来源覆盖 {{ event.heat_signals.publisher_coverage_score }}/100 ×
            {{ event.heat_signals.weights.publisher_coverage }}% + 新鲜度
            {{ event.heat_signals.freshness_score }}/100 ×
            {{ event.heat_signals.weights.freshness }}%
          </p>
        </details>
        <small v-if="event.merge_reasons?.length" class="merge-reasons">
          聚合依据：{{ event.merge_reasons.join("、") }}
        </small>
        <h4>{{ event.title }}</h4>
        <template v-if="event.summary_facts?.length">
          <div
            v-for="fact in event.summary_facts"
            :key="fact.text"
            class="summary"
          >
            <p>{{ fact.text }}</p>
            <details v-if="evidence[fact.evidence_id]" class="fact-evidence">
              <summary>
                依据 [{{ fact.evidence_id }}] ·
                {{ evidence[fact.evidence_id].source }}
              </summary>
              <blockquote>{{ fact.quote }}</blockquote>
              <a
                :href="evidence[fact.evidence_id].url"
                target="_blank"
                rel="noreferrer"
                >打开原文 <ArrowUpRight
              /></a>
            </details>
          </div>
        </template>
        <p v-else-if="event.summary" class="summary">{{ event.summary }}</p>
        <small v-if="event.summary_kind" class="summary-kind">{{
          event.summary_kind
        }}</small>
        <div v-for="key in event.evidence_ids" :key="key" class="source">
          <template v-if="evidence[key]">
            <a :href="evidence[key].url" target="_blank" rel="noreferrer">
              [{{ key }}] {{ evidence[key].source }} ·
              {{
                evidence[key].display_date ||
                format(evidence[key].date, data.period.split(" · ")[1])
              }}
              <ArrowUpRight />
            </a>
            <div v-if="evidence[key].community" class="band metrics">
              <b>{{ evidence[key].community.points }} 分</b>
              <b>{{ evidence[key].community.comments }} 条评论</b>
              <small
                >采样于
                {{
                  format(
                    evidence[key].community.observed,
                    data.period.split(" · ")[1],
                  )
                }}</small
              >
            </div>
            <p v-else-if="evidence[key].excerpt" class="excerpt">
              {{ evidence[key].excerpt }}
            </p>
            <ArticleTranslation
              v-if="evidence[key].translation_available"
              :path="`reports/${reportId}/evidence/${key}/translation`"
              :enabled="translationEnabled"
            />
          </template>
        </div>
      </section>
    </template>
    <h3>统计范围</h3>
    <p>{{ data.method }}</p>
    <p class="warn" v-for="g in data.gaps" :key="g">{{ g }}</p>
  </div>
</template>
<style scoped>
.digest {
  margin-top: 20px;
}
.answer {
  background: #ebf8f5;
  border-left: 3px solid #13877e;
  padding: 12px 16px;
  margin: 16px 0;
  border-radius: 7px;
}
.answer p {
  color: #124643;
  margin: 4px 0;
}
.answer a {
  display: inline;
}
.collection {
  margin-top: 12px;
  padding: 10px 12px;
  border: 1px solid #e4ebef;
  border-radius: 7px;
}
.collection details {
  margin-top: 6px;
  font-size: 13px;
}
.collection summary {
  cursor: pointer;
}
.heat-details,
.merge-reasons {
  color: #61717d;
  font-size: 12px;
}
.heat-details {
  margin-top: 6px;
}
.heat-details summary {
  cursor: pointer;
}
.heat-details p {
  margin: 5px 0;
  line-height: 1.6;
}
.merge-reasons {
  display: block;
  margin-top: 5px;
}
h3,
.band {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
h3 svg {
  color: var(--primary);
}
.event {
  padding: 16px 0;
  border-bottom: 1px solid #e4ebef;
}
h4 {
  font-size: 16px;
  margin: 10px 0 5px;
}
.summary {
  color: #293f4c;
  line-height: 1.7;
  margin: 8px 0 2px;
}
.summary-kind {
  color: #718592;
}
.fact-evidence {
  font-size: 13px;
  margin-bottom: 8px;
}
.fact-evidence summary {
  cursor: pointer;
}
.fact-evidence blockquote {
  margin: 6px 0;
  padding-left: 10px;
  border-left: 2px solid #e4ebef;
  overflow-wrap: anywhere;
}
.source {
  border-top: 1px dashed #e4ebef;
  margin-top: 10px;
  padding-top: 8px;
}
a {
  font-size: 14px;
  display: block;
  margin: 6px 0;
}
svg {
  vertical-align: middle;
}
.band span {
  padding: 0 6px;
  background: #ecf1f5;
  border-radius: 4px;
  color: #53718b;
  font-size: 12px;
}
.band b {
  font-size: 13px;
  color: #9d5818;
}
.excerpt {
  color: #61717d;
  font-size: 13px;
  margin: 5px 0;
}
</style>
