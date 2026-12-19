<script setup lang="ts">
import { computed, ref, onMounted, onUnmounted } from "vue";
import {
  Radar,
  Flame,
  LayoutDashboard,
  Layers,
  Newspaper,
  Orbit,
  Files,
  Settings2,
  ArrowUpRight,
  ArrowRight,
  Star,
  Plus,
  RefreshCw,
  Play,
  FileText,
  ShieldCheck,
  ChevronRight,
  Search,
  LogOut,
  Trash2,
  Radio,
  Clock3,
  Menu,
  X,
  Check,
  SquarePen,
  Send,
} from "lucide-vue-next";
import { ElDialog, ElSwitch, ElMessage, ElMessageBox } from "element-plus";
import "element-plus/theme-chalk/base.css";
import "element-plus/theme-chalk/el-dialog.css";
import "element-plus/theme-chalk/el-overlay.css";
import "element-plus/theme-chalk/el-switch.css";
import "element-plus/theme-chalk/el-message.css";
import "element-plus/theme-chalk/el-message-box.css";
import "element-plus/theme-chalk/el-button.css";
import "./style.css";
import ReportView from "./ReportView.vue";
import ItemView from "./ItemView.vue";
import RadarArt from "./RadarArt.vue";
import { api, format, token, labels, split, active, type Entry } from "./api";
const menus = [
  "情报概览",
  "追踪主题",
  "情报库",
  "Agent 工作台",
  "报告中心",
  "系统设置",
];
const icons = [LayoutDashboard, Layers, Newspaper, Orbit, Files, Settings2];
const logged = ref(!!token()),
  key = ref(""),
  page = ref(0),
  drawer = ref(false),
  loading = ref(false),
  busy = ref(false),
  error = ref("");
const topics = ref<Entry[]>([]),
  sources = ref<Entry[]>([]),
  reports = ref<Entry[]>([]),
  runs = ref<Entry[]>([]),
  settings = ref<Entry>({});
const home = ref<Entry>({}),
  latest = ref<Entry>({}),
  items = ref<Entry>({}),
  detail = ref<Entry>(),
  report = ref<Entry>(),
  run = ref<Entry>();
const edit = ref<Entry>(),
  source = ref<Entry>(),
  query = ref(""),
  tid = ref("all"),
  days = ref(7),
  follow = ref(""),
  offset = ref(0),
  reportOffset = ref(0);
const filters = ref<Entry>({
  topic_id: "",
  source_id: "",
  days: 0,
  min_score: 0,
});
const show = ref("all");
const enabled = computed(() =>
  topics.value.filter((t) => t.enabled && t.frequency !== "manual"),
);
const ai = computed(() => settings.value.configured && settings.value.allow_ai);
const date = (v: string) => format(v, settings.value.timezone);
const topicName = (v: string) =>
  v === "all"
    ? "全部主题"
    : topics.value.find((t) => t.id === v)?.name || "未知主题";
const today = computed(() =>
  new Intl.DateTimeFormat("zh-CN", {
    timeZone: settings.value.timezone,
    month: "long",
    day: "numeric",
    weekday: "long",
  }).format(new Date()),
);
const info = computed(() =>
  home.value.total ? home.value.items : latest.value.items,
);
let timer: number;
function logout() {
  sessionStorage.removeItem("radar");
  logged.value = false;
  key.value = "";
  location.reload();
}
function fail(e: any) {
  error.value = e.message || "请求失败，请稍后重试";
  if (!token()) logged.value = false;
}
async function action(fn: () => Promise<any>) {
  if (busy.value) return;
  error.value = "";
  busy.value = true;
  try {
    await fn();
  } catch (e: any) {
    if (e !== "cancel" && e !== "close") {
      fail(e);
      ElMessage.error(error.value);
    }
  } finally {
    busy.value = false;
  }
}
async function loadItems() {
  const params = new URLSearchParams({
    ...filters.value,
    offset: String(offset.value),
    limit: "12",
    favorite: String(show.value === "favorite"),
    ignored: String(show.value === "ignored"),
  });
  items.value = await api("items?" + params);
}
async function refresh() {
  loading.value = true;
  error.value = "";
  try {
    const data = await Promise.all(
      [
        "topics",
        "sources",
        "settings",
        "reports?offset=" + reportOffset.value,
        "runs",
        "items?today=true&limit=5",
        "items?limit=5",
      ].map((p) => api(p)),
    );
    [
      topics.value,
      sources.value,
      settings.value,
      reports.value,
      runs.value,
      home.value,
      latest.value,
    ] = data;
    if (tid.value !== "all" && !topics.value.some((t) => t.id === tid.value))
      tid.value = "all";
    logged.value = true;
    key.value = "";
    if (page.value === 2) await loadItems();
    if (!run.value) run.value = runs.value.find(active);
  } catch (e) {
    fail(e);
  } finally {
    loading.value = false;
  }
}
function go(n: number) {
  page.value = n;
  drawer.value = false;
  offset.value = 0;
  reportOffset.value = 0;
  window.scrollTo(0, 0);
  refresh();
}
async function login() {
  if (!key.value.trim()) return;
  sessionStorage.setItem("radar", key.value.trim());
  await refresh();
}
function watchRun(r: Entry) {
  run.value = r;
  tid.value = r.topic_id || tid.value;
  go(3);
}
async function poll() {
  if (!logged.value) return;
  try {
    if (run.value && active(run.value)) {
      run.value = await api("runs/" + run.value.id);
      if (run.value && !active(run.value)) {
        await refresh();
        if (page.value === 3 && run.value.report_id)
          await openReport(run.value.report_id);
      }
    }
  } catch (e) {
    fail(e);
  }
}
onMounted(() => {
  if (logged.value) refresh();
  timer = window.setInterval(poll, 2200);
});
onUnmounted(() => clearInterval(timer));
function draft(t?: Entry) {
  edit.value = t
    ? {
        ...t,
        keywords: t.keywords.join("，"),
        exclude_words: t.exclude_words.join("，"),
        source_ids: [...t.source_ids],
      }
    : {
        name: "",
        goal: "",
        source_ids: [],
        schedule: "08:00",
        timezone: settings.value.timezone,
        keywords: "",
        exclude_words: "",
        frequency: "daily",
        enabled: true,
      };
}
function saveTopic() {
  action(async () => {
    const { id, ...d } = edit.value!;
    await api(
      id ? "topics/" + id : "topics",
      {
        ...d,
        keywords: split(d.keywords),
        exclude_words: split(d.exclude_words),
      },
      id ? "PATCH" : "POST",
    );
    edit.value = undefined;
    await refresh();
    ElMessage.success("主题已保存");
  });
}
function addSource() {
  source.value = { name: "", target: "", kind: "github" };
}
function saveSource() {
  action(async () => {
    const result = await api("sources", source.value);
    edit.value?.source_ids.push(result.id);
    source.value = undefined;
    await refresh();
    ElMessage.success("已添加来源");
  });
}
function toggle(t: Entry) {
  action(async () => {
    await api("topics/" + t.id, { enabled: !t.enabled }, "PATCH");
    await refresh();
  });
}
function remove(t: Entry) {
  action(async () => {
    await ElMessageBox.confirm(
      "共享来源与历史快照将保留。确定移除「" + t.name + "」？",
      "删除主题",
      { confirmButtonText: "删除", cancelButtonText: "取消" },
    );
    await api("topics/" + t.id, undefined, "DELETE");
    await refresh();
  });
}
function hotNews() {
  query.value = "最近有什么热门 AI 资讯？";
  tid.value = "all";
  follow.value = "";
  days.value = 7;
  start();
}
function start(id?: string) {
  action(async () => {
    if (id) tid.value = id;
    const result = await api(
      id ? "topics/" + id + "/runs" : "agent/runs",
      id
        ? {}
        : {
            topic_id: tid.value,
            query: query.value,
            days: days.value,
            report_id: follow.value || null,
          },
    );
    follow.value = "";
    const created = await api("runs/" + result.run_id);
    watchRun(created);
    if (created.report_id) await openReport(created.report_id);
  });
}
function feedback(i: Entry, v: string) {
  action(async () => {
    await api("items/" + i.id + "/feedback", {
      action: i.action === v ? "clear" : v,
    });
    await refresh();
    if (detail.value) detail.value = await api("items/" + i.id);
  });
}
async function openReport(id: string) {
  report.value = await api("reports/" + id);
}
function download() {
  action(async () => {
    const blob = await api("reports/" + report.value!.id + "/export");
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "AI-Radar-" + report.value!.id.slice(0, 8) + ".md";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 3000);
  });
}
function askAbout(rep?: Entry, item?: Entry) {
  follow.value = rep?.id || "";
  tid.value = rep?.topic_id || item?.topics[0] || tid.value;
  query.value = item
    ? "请核实「" + item.title + "」的来源和影响"
    : "这份报告中哪些结论还需要更多证据？";
  detail.value = undefined;
  report.value = undefined;
  go(3);
}
function turn(n = 0) {
  offset.value = Math.max(0, offset.value + n);
  if (!n) offset.value = 0;
  action(loadItems);
}
function changeRun(path: string) {
  action(async () => {
    const r = await api("runs/" + run.value!.id + "/" + path, {});
    run.value = r.run_id ? await api("runs/" + r.run_id) : r;
    await refresh();
  });
}
function check(src: Entry) {
  action(async () => {
    const r = await api("sources/" + src.id + "/check", {});
    await refresh();
    ElMessage.info(r.health);
  });
}
function setAI() {
  action(async () => {
    settings.value = await api(
      "settings",
      { allow_ai: !settings.value.allow_ai },
      "PATCH",
    );
  });
}
</script>
<template>
  <div v-if="!logged" class="login">
    <form @submit.prevent="login">
      <RadarArt />
      <div class="brand"><Radar />AI Radar</div>
      <h1>打开你的情报工作台</h1>
      <p>追踪公开动态，回到原文核对每一条证据。</p>
      <label
        >个人访问令牌<input
          v-model="key"
          type="password"
          required
          placeholder="输入 .env 中的 APP_SECRET"
          autocomplete="current-password" /></label
      ><button class="primary" :disabled="loading">
        {{ loading ? "正在验证…" : "进入工作台" }}<ArrowRight /></button
      ><small v-if="error" class="warn">{{ error }}</small
      ><small v-else>令牌只在当前标签页会话中保存</small>
    </form>
  </div>
  <div v-else class="shell">
    <div v-if="drawer" class="shade" @click="drawer = false"></div>
    <aside :class="{ open: drawer }">
      <div class="brand">
        <Radar />AI Radar
        <button class="mobile ghost" @click="drawer = false"><X /></button>
      </div>
      <small>工作空间</small>
      <nav>
        <button
          v-for="(m, i) in menus"
          :key="m"
          :class="{ selected: i === page }"
          @click="go(i)"
        >
          <component :is="icons[i]" />{{ m }}
        </button>
      </nav>
      <div class="bottom">
        <span><i></i> 个人工作区</span
        ><button class="ghost" @click="logout"><LogOut />退出登录</button>
      </div>
    </aside>
    <main>
      <header>
        <button class="mobile" @click="drawer = true" aria-label="打开导航">
          <Menu />
        </button>
        <h2>{{ menus[page] }}</h2>
        <span class="spacer"></span><small class="desktop">{{ today }}</small
        ><button class="icon" aria-label="刷新" @click="refresh">
          <RefreshCw :class="{ spin: loading }" /></button
        ><button class="primary" @click="draft()"><Plus />新建主题</button>
      </header>
      <div class="content">
        <div v-if="error" class="panel warn">
          {{ error }} <button @click="refresh">重试</button>
        </div>
        <div v-if="loading && !topics.length" class="empty">
          正在读取工作区…
        </div>
        <template v-else>
          <template v-if="page === 0">
            <section class="hero">
              <RadarArt />
              <div>
                <span class="overline"><Radio /> RADAR / {{ today }}</span>
                <h1>今天有哪些新动态？</h1>
                <p>
                  {{ home.total || 0 }} 条今日情报 ·
                  {{ enabled.length }} 个主题自动追踪中
                </p>
                <form
                  class="ask"
                  @submit.prevent="
                    tid = 'all';
                    follow = '';
                    query.trim() ? start() : go(3);
                  "
                >
                  <Search /><input
                    v-model="query"
                    placeholder="最近有什么热门 AI 资讯？"
                  /><button aria-label="前往提问"><ArrowRight /></button>
                </form>
                <button class="hotQuick" :disabled="busy" @click="hotNews">
                  <Flame />查看近 7 天 AI 热点 <ArrowRight />
                </button>
              </div>
            </section>
            <div class="metrics">
              <button
                v-for="(m, i) in [
                  '已归档情报',
                  '追踪主题',
                  '已连接来源',
                  '近期报告',
                ]"
                :key="m"
                @click="go([2, 1, 5, 4][i])"
              >
                <span
                  ><component :is="[Newspaper, Layers, Radio, Files][i]"
                /></span>
                <div>
                  <small>{{ m }}</small
                  ><strong>{{
                    [
                      latest.total || 0,
                      topics.length,
                      sources.filter((s) => s.health === "正常").length,
                      reports.length,
                    ][i]
                  }}</strong>
                </div>
                <ChevronRight />
              </button>
            </div>
          </template>
          <div v-if="page === 0 || page === 2" :class="{ columns: page === 0 }">
            <section class="panel">
              <div class="heading">
                <h3>
                  {{
                    page === 2
                      ? "全部情报"
                      : home.total
                        ? "今日重要情报"
                        : "最近归档"
                  }}
                </h3>
                <button v-if="page === 0" class="link" @click="go(2)">
                  查看全部 <ArrowRight /></button
                ><small v-else>{{ items.total || 0 }} 条</small>
              </div>
              <div v-if="page === 2" class="filters" @change="turn()">
                <select v-model="filters.topic_id">
                  <option value="">全部主题</option>
                  <option v-for="t in topics" :value="t.id">
                    {{ t.name }}
                  </option>
                </select>
                <select v-model="filters.source_id">
                  <option value="">全部来源</option>
                  <option v-for="s in sources" :value="s.id">
                    {{ s.name }}
                  </option>
                </select>
                <select v-model="filters.days">
                  <option :value="0">全部时间</option>
                  <option v-for="d in [1, 7, 30, 90]" :value="d">
                    近 {{ d }} 天
                  </option>
                </select>
                <select v-model="filters.min_score">
                  <option :value="0">全部重要度</option>
                  <option :value="70">70 分以上</option>
                  <option :value="80">80 分以上</option>
                </select>
                <select v-model="show">
                  <option value="all">未忽略</option>
                  <option value="favorite">我的收藏</option>
                  <option value="ignored">已忽略</option>
                </select>
              </div>
              <article v-for="i in page === 2 ? items.items : info" :key="i.id">
                <div class="meta">
                  <span class="tag" :class="i.kind">{{ labels[i.kind] }}</span
                  ><small>{{ date(i.published_at) }}</small
                  ><span class="spacer"></span
                  ><small>重要度 {{ i.score }}</small>
                </div>
                <button
                  class="title"
                  @click="
                    action(async () => {
                      detail = await api('items/' + i.id);
                    })
                  "
                >
                  {{ i.title }}
                </button>
                <p class="clamp">{{ i.summary || "原始来源未提供摘要" }}</p>
                <div class="meta">
                  <small class="cut">{{ i.source }}</small
                  ><span v-if="i.related.length" class="tag"
                    >关联 {{ i.related.length }}</span
                  ><span class="spacer"></span
                  ><button
                    class="ghost"
                    aria-label="收藏"
                    @click="feedback(i, 'favorite')"
                  >
                    <Star :class="{ gold: i.action === 'favorite' }" /></button
                  ><a :href="i.canonical_url" target="_blank" rel="noreferrer"
                    >原文 <ArrowUpRight
                  /></a>
                </div>
              </article>
              <div
                v-if="!(page === 2 ? items.items : info)?.length"
                class="empty"
              >
                <Newspaper />暂无符合条件的情报<button @click="go(1)">
                  前往运行主题
                </button>
              </div>
              <div v-if="page === 2" class="row">
                <button :disabled="!offset" @click="turn(-12)">上一页</button
                ><small>第 {{ offset / 12 + 1 }} 页</small
                ><button
                  :disabled="offset + 12 >= items.total"
                  @click="turn(12)"
                >
                  下一页
                </button>
              </div>
            </section>
            <div v-if="page === 0" class="stack">
              <section class="panel">
                <div class="heading">
                  <h3>主题运行状态</h3>
                  <button class="link" @click="go(1)">
                    管理 <ArrowRight />
                  </button>
                </div>
                <div v-for="t in topics.slice(0, 5)" class="line">
                  <div class="grow">
                    <b>{{ t.name }}</b
                    ><small
                      >{{
                        t.enabled
                          ? t.frequency === "manual"
                            ? "仅手动"
                            : t.frequency === "hourly"
                              ? "每小时"
                              : "每天 " + t.schedule
                          : "已暂停"
                      }}
                      · {{ t.source_ids.length }} 个来源</small
                    >
                  </div>
                  <button
                    class="icon"
                    @click="start(t.id)"
                    aria-label="立即运行"
                  >
                    <Play />
                  </button>
                </div>
                <div v-if="!topics.length" class="empty">暂无追踪主题</div>
              </section>
              <section class="panel">
                <div class="heading">
                  <h3>最近报告</h3>
                  <button class="link" @click="go(4)">
                    更多 <ArrowRight />
                  </button>
                </div>
                <button
                  class="line ghost"
                  v-for="r in reports.slice(0, 4)"
                  @click="action(() => openReport(r.id))"
                >
                  <FileText />
                  <div class="grow">
                    <b>{{ r.title }}</b
                    ><small>{{ date(r.created_at) }} · {{ r.mode }}</small>
                  </div>
                </button>
                <div v-if="!reports.length" class="empty">
                  首次运行后将在这里展示报告
                </div>
              </section>
              <section class="panel accent">
                <ShieldCheck /><b>{{
                  ai ? "模型已启用" : "当前为来源摘录模式"
                }}</b>
                <p>
                  {{
                    ai
                      ? "分析结果需结合原始证据核验。"
                      : "未启用大模型。可检索情报、查看证据并导出摘录。"
                  }}
                </p>
              </section>
            </div>
          </div>
          <section v-if="page === 1" class="grid">
            <div v-for="t in topics" class="panel">
              <div class="heading">
                <h3>{{ t.name }}</h3>
                <el-switch :model-value="t.enabled" @change="toggle(t)" />
              </div>
              <p>{{ t.goal || "暂未设置目标" }}</p>
              <div class="tags">
                <span class="tag" v-for="word in t.keywords">{{ word }}</span>
              </div>
              <small
                ><Clock3 />
                {{
                  t.enabled
                    ? t.frequency === "daily"
                      ? "每天 " + t.schedule
                      : t.frequency === "manual"
                        ? "仅手动"
                        : "每小时 " + t.schedule.slice(-2) + " 分"
                    : "自动采集已暂停"
                }}
                · {{ t.timezone }}</small
              >
              <p class="cut">
                {{
                  sources
                    .filter((s) => t.source_ids.includes(s.id))
                    .map((s) => s.name)
                    .join("、") || "尚未关联来源"
                }}
              </p>
              <div class="row">
                <button @click="start(t.id)" :disabled="busy">
                  <Play />立即运行</button
                ><button @click="draft(t)"><SquarePen />编辑</button
                ><button aria-label="删除主题" class="ghost" @click="remove(t)">
                  <Trash2 />
                </button>
              </div>
            </div>
            <button class="new" @click="draft()"><Plus />添加追踪主题</button>
          </section>
          <template v-if="page === 3"
            ><section class="panel">
              <div class="heading">
                <h3>向情报 Agent 提问</h3>
                <span class="tag">{{ ai ? "AI 分析" : "非 AI 摘录" }}</span>
              </div>
              <div class="questionTools">
                <button @click="hotNews" :disabled="busy">
                  <Flame />近 7 天 AI 热点
                </button>
                <small v-if="tid === 'all'"
                  >跨主题检索已归档情报，询问 AI
                  热点时自动刷新公开新闻和讨论。</small
                >
                <small v-else
                  >仅在当前主题内检索。想了解行业热点，可切换到全部主题。</small
                >
              </div>
              <p v-if="!ai">未启用大模型。可查看有来源的热点速览和情报摘录。</p>
              <button v-if="follow" @click="follow = ''">
                关联上份报告 <X />
              </button>
              <textarea
                v-model="query"
                placeholder="过去七天有哪些值得关注的 Agent 框架更新？"
                rows="4"
                maxlength="1500"
              ></textarea>
              <div class="row">
                <select
                  v-model="tid"
                  aria-label="检索主题"
                  @change="follow = ''"
                >
                  <option value="all">全部主题</option>
                  <option v-for="t in topics" :value="t.id">
                    {{ t.name }}
                  </option></select
                ><select v-model="days">
                  <option v-for="d in [1, 3, 7, 14, 30, 90, 365]" :value="d">
                    近 {{ d }} 天
                  </option></select
                ><span class="spacer"></span
                ><button
                  class="primary"
                  :disabled="!tid || !query.trim() || busy"
                  @click="start()"
                >
                  <Send />开始检索
                </button>
              </div>
            </section>
            <section class="panel" v-if="run">
              <div class="heading">
                <h3>
                  {{ topicName(run.topic_id) }} · {{ labels[run.status] }}
                </h3>
                <button v-if="active(run)" @click="changeRun('cancel')">
                  取消任务</button
                ><button
                  v-else-if="run.status !== 'succeeded'"
                  @click="changeRun('retry')"
                >
                  重试
                </button>
              </div>
              <div class="line" v-for="e in run.progress">
                <Check /><b>{{ e.stage }}</b
                ><small>{{ e.detail }}</small>
              </div>
              <p class="warn">{{ run.error }}</p>
              <button
                v-if="run.report_id"
                class="primary"
                @click="action(() => openReport(run!.report_id))"
              >
                查看报告 <ArrowRight />
              </button>
            </section>
          </template>
          <section v-if="page === 4" class="panel">
            <div class="heading">
              <h3>历史报告</h3>
              <button @click="go(3)"><Plus />按需生成</button>
            </div>
            <button
              v-for="r in reports"
              class="line ghost"
              @click="action(() => openReport(r.id))"
            >
              <FileText />
              <div class="grow">
                <b>{{ r.title }}</b
                ><small
                  >{{ date(r.created_at) }} · {{ r.count }} 个证据片段</small
                >
              </div>
              <span class="tag">{{ r.mode }}</span
              ><ChevronRight />
            </button>
            <div class="empty" v-if="!reports.length">暂无报告</div>
            <div class="row" v-if="reportOffset || reports.length === 50">
              <button
                :disabled="!reportOffset"
                @click="
                  reportOffset -= 50;
                  refresh();
                "
              >
                上一页</button
              ><button
                :disabled="reports.length < 50"
                @click="
                  reportOffset += 50;
                  refresh();
                "
              >
                下一页
              </button>
            </div>
          </section>
          <template v-if="page === 5">
            <section class="panel">
              <div class="heading">
                <h3>模型与隐私</h3>
                <el-switch
                  :disabled="!settings.configured"
                  :model-value="ai"
                  @change="setAI"
                />
              </div>
              <p>
                对话模型 · {{ settings.model || "未配置或已禁用" }}　向量索引 ·
                {{ settings.embedding }}　任务队列 · {{ settings.queue }}
              </p>
              <small
                >启用对话模型后，问题、主题及证据将发送到配置的模型服务。{{
                  settings.remote_embedding
                    ? "已启用外部向量服务，文档和问题会发送到该服务。"
                    : "外部向量服务已关闭。"
                }}密钥仅在服务端配置。</small
              >
              <p>
                DeepSeek 中文资讯摘要 ·
                {{
                  settings.news_summary_active
                    ? "已开启"
                    : settings.deepseek_configured
                      ? "密钥已配置，摘要开关关闭"
                      : "等待配置密钥"
                }}
              </p>
              <small>
                开启方式：在本机 .env 设置 NEWS_SUMMARY_ENABLED=true 并重启服务。开启后，每份热点报告会向 DeepSeek 发送公开来源的标题和短摘录，可能产生 API 费用；此摘要请求不包含你的提问或私有情报。可将开关恢复为 false 停用。
              </small>
              <p>外部搜索与通知 · 未授权，已关闭</p>
            </section>
            <section class="panel">
              <div class="heading">
                <h3>数据源健康状态</h3>
                <button @click="addSource"><Plus />添加来源</button>
              </div>
              <div v-for="s in sources" class="line">
                <span class="tag">{{ labels[s.kind] }}</span>
                <div class="grow">
                  <b>{{ s.name }}</b
                  ><small>{{ s.health }} · {{ date(s.checked_at) }}</small>
                </div>
                <button @click="check(s)" :disabled="busy">检查</button>
              </div>
            </section>
          </template>
          <section class="panel" v-if="page === 3 || page === 5">
            <h3>任务日志</h3>
            <button class="line ghost" v-for="r in runs" @click="watchRun(r)">
              <div class="grow">
                <b>{{ topicName(r.topic_id) }} · {{ labels[r.trigger] }}</b
                ><small>{{ date(r.created_at) }} {{ r.error }}</small>
              </div>
              {{ labels[r.status] }}<ChevronRight />
            </button>
            <div v-if="!runs.length" class="empty">暂无运行记录</div>
          </section>
        </template>
      </div>
    </main>
  </div>
  <el-dialog
    :model-value="!!edit"
    @close="edit = undefined"
    :title="edit?.id ? '编辑追踪主题' : '新建追踪主题'"
    width="560px"
    align-center
  >
    <form v-if="edit" @submit.prevent="saveTopic" class="form">
      <label
        >主题名称<input
          v-model="edit.name"
          required
          maxlength="100"
          placeholder="例如，开源推理框架"
      /></label>
      <label>追踪目标<textarea v-model="edit.goal" rows="2" /></label>
      <div class="row">
        <label>关键词（逗号分隔）<input v-model="edit.keywords" /></label
        ><label>排除词<input v-model="edit.exclude_words" /></label>
      </div>
      <div class="heading">
        <b>关联来源</b
        ><button type="button" class="link" @click="addSource">
          添加来源 / URL
        </button>
      </div>
      <div class="checks">
        <label v-for="s in sources"
          ><input type="checkbox" :value="s.id" v-model="edit.source_ids" />{{
            s.name
          }}</label
        >
      </div>
      <div class="row">
        <label
          >频率<select v-model="edit.frequency">
            <option value="daily">每天</option>
            <option value="hourly">每小时</option>
            <option value="manual">仅手动</option>
          </select></label
        ><label
          >时间<input type="time" required v-model="edit.schedule" /></label
        ><label>时区<input required v-model="edit.timezone" /></label>
      </div>
      <div class="heading">
        <span>启用调度 <el-switch v-model="edit.enabled" /></span
        ><button class="primary" :disabled="busy">保存主题</button>
      </div>
    </form></el-dialog
  >
  <el-dialog
    :model-value="!!source"
    @close="source = undefined"
    title="添加公开来源"
    width="460px"
    align-center
    append-to-body
  >
    <form v-if="source" class="form" @submit.prevent="saveSource">
      <label
        >类型<select v-model="source.kind">
          <option value="github">GitHub Releases</option>
          <option value="arxiv">arXiv</option>
          <option value="rss">RSS / Atom</option>
          <option value="url">手动导入公开网页</option>
        </select></label
      ><label>来源名称<input required v-model="source.name" /></label
      ><label
        >{{
          source.kind === "github"
            ? "仓库 owner/repo"
            : source.kind === "arxiv"
              ? "检索式，例如 cat:cs.AI"
              : "公开 URL"
        }}<input required v-model="source.target" /></label
      ><small
        >请勿填写含令牌或个人信息的地址。保存后运行关联主题即可采集。</small
      ><button class="primary" :disabled="busy">保存来源</button>
    </form></el-dialog
  >
  <el-dialog
    :model-value="!!detail"
    @close="detail = undefined"
    title="情报详情"
    width="730px"
    align-center
    ><ItemView
      v-if="detail"
      :key="detail.id"
      :detail="detail"
      :timezone="settings.timezone"
      :translation-enabled="!!ai"
      @feedback="feedback(detail!, $event)"
      @ask="askAbout(undefined, detail)"
  /></el-dialog>
  <el-dialog
    :model-value="!!report"
    @close="report = undefined"
    width="780px"
    title="情报报告"
    align-center
  >
    <ReportView
      v-if="report"
      :key="report.id"
      :report="report"
      :translation-enabled="!!ai"
      @download="download"
      @ask="askAbout(report)"
  /></el-dialog>
</template>
