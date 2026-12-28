<script setup lang="ts">
import {
  computed,
  ref,
  reactive,
  onMounted,
  onUnmounted,
  shallowRef,
} from "vue";
import { ElMessage, ElMessageBox } from "element-plus";
import {
  DataBoard,
  Coin,
  Connection,
  Checked,
  Monitor,
  Lock,
  UserFilled,
  SwitchButton,
  Refresh,
  Plus,
  Right,
  ArrowRight,
  Files,
  Upload,
  Download,
  OfficeBuilding,
  Clock,
  CircleCheckFilled,
  WarningFilled,
  TrendCharts,
} from "@element-plus/icons-vue";
import {
  api,
  roles,
  labels,
  short,
  date,
  num,
  rate,
  pretty,
  download,
  type Row,
} from "./api";
import Login from "./Login.vue";
import Trend from "./Trend.vue";
import Mark from "./Mark.vue";
const nav = [
  ["总览工作台", DataBoard],
  ["数据源与资产", Coin],
  ["管道设计", Connection],
  ["审批中心", Checked],
  ["运行中心", Monitor],
  ["安全治理", Lock],
  ["项目成员", UserFilled],
] as const;
const info = [
  "查看项目资源、审批进度和最近一次运行结果",
  "接入文件或数据库，核对字段和脱敏样本",
  "描述数据任务，生成并核对执行方案",
  "核对冻结事实与风险范围，分别完成数据和安全审批",
  "跟踪 SeaTunnel 运行指标、质量分流与受管回滚",
  "查看基准评测、安全策略和签名证据",
  "查看项目内各职责的独立账号",
];
const page = ref(0),
  me = ref<Row>(),
  data = shallowRef<Row>(),
  busy = ref(false),
  starting = ref(true),
  loadError = ref(""),
  operation = ref(""),
  health = ref<Row>({}),
  events = ref<Row[]>([]);
const asset = ref<Row>(),
  active = ref<Row>(),
  detail = ref<Row>(),
  currentPrep = ref<Row>(),
  source = ref("A"),
  question = ref(
    "将今天的访问日志导入分析库，延迟字段异常的记录单独保存，错误超过 20% 就停止。",
  ),
  threshold = ref(20),
  tab = ref("plan");
const connect = ref(false),
  add = ref(false),
  member = reactive({ account: "", password: "", role: "maker" }),
  connection = reactive({
    kind: "demo_pg",
    name: "分析库 · logs_day",
    host: "127.0.0.1",
    port: 3306,
    user: "",
    password: "",
    database: "",
    table: "",
    path: "",
  });
const slots = reactive({ checker: "checker", security: "security" }),
  cap = ref(20),
  filter = ref(""),
  compare = ref("");
const can = (...rs: string[]) => rs.includes(me.value?.role);
const getSource = (id: string) =>
  data.value?.assets.find((s: Row) => s.id === id)?.name || id;
const artifact = computed(() => active.value?.artifact);
const version = computed(() =>
  data.value?.versions.find((v: Row) => v.id === currentPrep.value?.version),
);
const previous = computed(() =>
  data.value?.versions.find((v: Row) => v.id === compare.value),
);
const stats = computed(() => {
  const { assets, versions, preparations, runs } = data.value!;
  return [
    {
      name: "数据资产",
      n: assets.length,
      desc: "已完成结构探查",
      icon: Coin,
      color: "blue",
      go: 1,
    },
    {
      name: "管道版本",
      n: versions.length,
      desc: "已冻结的执行方案",
      icon: Connection,
      color: "purple",
      go: 2,
    },
    {
      name: "待审批",
      n: preparations.filter((p: Row) => p.state === "pending").length,
      desc: "等待独立审批",
      icon: Clock,
      color: "orange",
      go: 3,
    },
    {
      name: "发布成功率",
      n: runs.length
        ? rate(
            runs.filter((r: Row) => r.state === "succeeded").length /
              runs.length,
          )
        : "—",
      desc: "最近 " + runs.length + " 次运行",
      icon: TrendCharts,
      color: "green",
      go: 4,
    },
  ];
});
const visibleRuns = computed(() =>
  data.value?.runs
    .filter((r: Row) => !filter.value || r.state === filter.value)
    .slice(0, page.value === 0 ? 5 : 100),
);
const report = computed(() => data.value?.benchmarks[0]?.report);
const slotsFor = (role: string) =>
  data.value?.members.filter((m: Row) => m.enabled && m.role === role);
let timer: number | undefined;
async function task(fn: () => Promise<unknown>, message = "", pending = "") {
  if (busy.value) return;
  busy.value = true;
  const indicator = pending
    ? window.setTimeout(() => (operation.value = pending), 160)
    : undefined;
  try {
    await fn();
    await refresh();
    if (message) ElMessage.success(message);
  } catch (e: any) {
    if (e?.message) ElMessage.error(e.message);
  } finally {
    window.clearTimeout(indicator);
    operation.value = "";
    busy.value = false;
  }
}
async function refresh() {
  if (!me.value) return;
  const d = await api("dashboard");
  if (!me.value) return;
  data.value = d;
  if (currentPrep.value)
    currentPrep.value = d.preparations.find(
      (x: Row) => x.id === currentPrep.value?.id,
    );
  if (detail.value) {
    const id = detail.value.id;
    const r = await api("runs/" + id);
    if (id === detail.value?.id) detail.value = r;
  }
  if (page.value === 5 && can("security", "auditor"))
    events.value = await api("events");
}
function reset() {
  me.value = undefined;
  data.value = undefined;
  asset.value = active.value = detail.value = currentPrep.value = undefined;
  events.value = [];
  health.value = {};
  loadError.value = "";
  page.value = 0;
  connect.value = add.value = false;
  connection.password = member.password = "";
}
async function start() {
  starting.value = true;
  loadError.value = "";
  try {
    me.value = await api("me");
    await refresh();
    cap.value = data.value?.policy.cap;
    threshold.value = cap.value;
    health.value = await api("health/ready");
  } catch (e: any) {
    if (me.value && !data.value) {
      loadError.value = e.message || "暂时无法加载项目数据";
    } else if (me.value) {
      health.value = { API: false };
      ElMessage.error(e.message);
    }
  } finally {
    starting.value = false;
  }
}
async function go(i: number) {
  if (page.value === i) return;
  page.value = i;
  filter.value = "";
  window.scrollTo(0, 0);
  if (i === 5) await refresh();
}
function selectDraft(d: Row) {
  const ans = d.messages.at(-1);
  active.value = { id: d.id, ...ans };
  source.value = d.messages[0].source;
  question.value = d.messages[0].question;
  tab.value = "plan";
}
function generate(resume = false) {
  task(
    async () => {
      active.value = resume
        ? await api("workflows/" + active.value!.id + "/resume", {
            maxRejectRate: threshold.value / 100,
          })
        : await api("workflows", {
            source: source.value,
            question: question.value,
          });
      tab.value = "plan";
    },
    "",
    resume ? "正在校验并生成方案…" : "正在解析需求…",
  );
}
function schedule(id: string) {
  task(async () => {
    const { value } = await ElMessageBox.prompt(
      "首次立即生成准备单，后续每个周期仍需单独审批。",
      "调度间隔（分钟）",
      {
        inputValue: "1440",
        inputPattern: /^[1-9]\d{0,4}$/,
        inputErrorMessage: "请填 5 到 43200 的整数",
        confirmButtonText: "启用",
        cancelButtonText: "取消",
      },
    );
    await api("schedules", { version: id, minutes: Number(value), ...slots });
  }, "已启用调度");
}
function prepare(id: string) {
  task(async () => {
    await api("preparations", { version: id, ...slots });
    go(3);
  }, "准备单已提交");
}
function review(approved: boolean) {
  task(async () => {
    const p = currentPrep.value!;
    const { value } = await ElMessageBox.prompt(
      "请填写本次审批理由",
      approved ? "批准执行方案" : "驳回执行方案",
      {
        inputPattern: /^.{2,300}$/,
        inputErrorMessage: "填写 2 至 300 字",
        confirmButtonText: "确认",
        cancelButtonText: "取消",
      },
    );
    await api("preparations/" + p.id + "/decisions", {
      fingerprint: p.fingerprint,
      approved,
      reason: value,
    });
  }, "审批决定已记录");
}
function commit() {
  task(async () => {
    const p = currentPrep.value!;
    await ElMessageBox.confirm(
      p.facts.restore
        ? "即将把最新正式表归档并恢复上一版备份。"
        : "即将向 SeaTunnel 提交作业，质量达标后会替换演示库正式表。",
      "确认执行",
      { confirmButtonText: "执行", cancelButtonText: "取消" },
    );
    const r = await api("preparations/" + p.id + "/commit", {}, p.id);
    currentPrep.value = undefined;
    go(4);
    detail.value = await api("runs/" + r.id);
  }, "已进入执行队列");
}
function uploadFile(e: Event) {
  const input = e.target as HTMLInputElement,
    file = input.files?.[0];
  if (!file) return;
  const body = new FormData();
  body.append("file", file);
  input.value = "";
  task(async () => {
    asset.value = {
      profile: await api("assets/upload", body),
      name: file.name,
    };
  }, "已上传并完成探查", "正在上传并探查文件…");
}
async function inspect(r: Row) {
  await task(async () => {
    detail.value = await api("runs/" + r.id);
  }, "", "正在加载运行详情…");
}
function action(a: string, title: string) {
  task(async () => {
    await ElMessageBox.confirm("确认" + title + "当前作业？", title, {
      confirmButtonText: "确认",
      cancelButtonText: "取消",
    });
    await api("runs/" + detail.value!.id + "/" + a, {});
  }, "操作请求已提交");
}
onMounted(() => {
  window.addEventListener("unauthorized", reset);
  start();
  let ticks = 0;
  timer = window.setInterval(async () => {
    if (busy.value || !me.value || !data.value || document.hidden) return;
    try {
      if (++ticks % 6 === 0) health.value = await api("health/ready");
      if ([0, 3, 4].includes(page.value) || detail.value) await refresh();
    } catch {
      health.value = { API: false };
    }
  }, 2200);
});
onUnmounted(() => {
  window.clearInterval(timer);
  window.removeEventListener("unauthorized", reset);
});
</script>
<template>
  <div v-if="starting && !data" class="startup">
    <div class="startup-status" role="status">
      <Mark />
      <strong>{{ me ? "正在加载项目资产…" : "正在检查登录状态…" }}</strong>
      <span class="wait-track" aria-hidden="true"></span>
    </div>
  </div>
  <Login v-else-if="!me" @logged="start" />
  <div v-else-if="data" class="shell">
    <aside>
      <div class="brand"><Mark />ETL Agent</div>
      <small>项目空间</small>
      <div class="project">
        <el-icon><OfficeBuilding /></el-icon>{{ me.title }}
      </div>
      <small>工作区</small>
      <button
        v-for="(item, i) in nav"
        :key="i"
        :class="{ selected: page === i }"
        :aria-current="page === i ? 'page' : undefined"
        @click="go(i)"
      >
        <el-icon><component :is="item[1]" /></el-icon>{{ item[0]
        }}<b v-if="i === 3 && stats[2].n">{{ stats[2].n }}</b>
      </button>
      <div class="user">
        <div class="avatar">{{ me.id[0].toUpperCase() }}</div>
        <div>
          <strong>{{ me.id }}</strong><span>{{ me.roleName }}</span>
        </div>
        <el-button
          text
          circle
          :icon="SwitchButton"
          aria-label="退出登录"
          title="退出登录"
          @click="
            task(async () => {
              await api('logout', {});
              reset();
            })
          "
        />
      </div>
    </aside>
    <main>
      <header>
        <span>数据集成平台</span><el-icon><ArrowRight /></el-icon
        ><strong>{{ nav[page][0] }}</strong>
        <div class="spacer"></div>
        <el-popover width="230" trigger="click"
          ><template #reference
            ><button class="health">
              <i :class="{ down: !Object.values(health).every(Boolean) }"></i
              >{{ !Object.keys(health).length ? "检查中" :
                Object.values(health).every(Boolean) ? "服务正常" : "服务异常" }}
            </button></template
          >
          <div v-for="(ok, k) in health" :key="k" class="line">
            <span>{{ k }}</span><el-tag :type="ok ? 'success' : 'danger'">{{
              ok ? "在线" : "离线"
            }}</el-tag>
          </div></el-popover
        >
        <el-button
          :icon="Refresh"
          text
          circle
          title="刷新"
          aria-label="刷新"
          @click="task(refresh)"
        />
      </header>
      <Transition name="view">
      <div :key="page" class="content">
        <div class="title">
          <div>
            <h1>{{ nav[page][0] }}</h1>
            <p>{{ info[page] }}</p>
          </div>
          <el-button
            v-if="page === 0 && can('maker')"
            type="primary"
            :icon="Plus"
            @click="go(2)"
            >新建管道</el-button
          >
          <div v-if="page === 1 && can('maker')" class="actions">
            <label class="upload"
              ><el-icon><Upload /></el-icon>上传文件<input
                type="file"
                hidden
                accept=".csv,.json,.xlsx,.parquet"
                @change="uploadFile" /></label
            ><el-button :icon="Plus" type="primary" @click="connect = true"
              >连接数据源</el-button
            >
          </div>
          <el-button
            v-if="page === 5 && can('security')"
            type="primary"
            @click="task(() => api('benchmarks', {}), '评测完成', '正在运行基准评测…')"
            :loading="busy"
            >运行 Benchmark</el-button
          >
          <el-button
            v-if="page === 6 && can('security')"
            type="primary"
            @click="add = true"
            :icon="Plus"
            >新增项目成员</el-button
          >
        </div>
        <template v-if="page === 0">
          <div class="cards">
            <button
              class="panel stat"
              v-for="s in stats"
              :key="s.name"
              @click="go(s.go)"
            >
              <div>
                <span>{{ s.name }}</span><strong>{{ s.n }}</strong>
                <p>{{ s.desc }}</p>
              </div>
              <el-icon :class="s.color"><component :is="s.icon" /></el-icon>
            </button>
          </div>
          <section class="panel">
            <div class="line">
              <h3>数据发布流程</h3>
              <span class="muted"
                >当前策略 · 拒绝率 &gt; {{ data.policy.cap }}% 自动中断</span
              >
            </div>
            <div class="steps">
              <template
                v-for="(s, i) in [
                  '接入数据',
                  '生成方案',
                  '双人审批',
                  '受管执行',
                  '质量发布',
                ]"
                :key="s"
                ><div @click="go([1, 2, 3, 4, 4][i])">
                  <el-icon
                    ><component
                      :is="
                        [Coin, Connection, Checked, Monitor, CircleCheckFilled][
                          i
                        ]
                      "
                  /></el-icon>
                  <div>
                    <strong>{{ s }}</strong>
                    <p>
                      {{
                        [
                          "元数据探查",
                          "LangGraph",
                          "数据与安全",
                          "SeaTunnel",
                          "原子换表",
                        ][i]
                      }}
                    </p>
                  </div>
                </div>
                <el-icon v-if="i < 4"><Right /></el-icon
              ></template>
            </div>
          </section>
        </template>
        <section v-if="page === 0 || page === 4" class="panel">
          <div class="line">
            <h3>{{ page === 0 ? "最近运行" : "运行记录" }}</h3>
            <el-button v-if="page === 0" link type="primary" @click="go(4)"
              >查看全部 <el-icon><ArrowRight /></el-icon
            ></el-button>
            <el-select
              v-else
              style="width: 150px"
              clearable
              v-model="filter"
              placeholder="全部状态"
              ><el-option
                v-for="s in [
                  ...new Set<string>(data.runs.map((r: Row) => r.state)),
                ]"
                :key="s"
                :label="labels[s]"
                :value="s"
            /></el-select>
          </div>
          <el-table
            :data="visibleRuns"
            @row-click="inspect"
            row-class-name="selectable"
            empty-text="暂无记录，完成审批后由操作员执行"
            ><el-table-column label="输入资产 / 运行编号" min-width="176"
              ><template #default="{ row: r }"
                ><strong>{{ getSource(r.plan.source) }}</strong
                ><code>{{ short(r.id) }}</code></template
              ></el-table-column
            >
            <el-table-column label="状态" min-width="98"
              ><template #default="{ row: r }"
                ><span class="badge" :class="r.state">{{
                  labels[r.state]
                }}</span></template
              ></el-table-column
            >
            <el-table-column
              v-for="[key, title] in [
                ['read', '读取行数'],
                ['good', '有效行数'],
                ['bad', '错误行数'],
              ]"
              :key="key"
              :label="title"
              min-width="90"
              align="right"
              ><template #default="{ row: r }">{{
                num(r.metrics[key])
              }}</template></el-table-column
            >
            <el-table-column label="拒绝率" min-width="96" align="right"
              ><template #default="{ row: r }"
                ><span
                  :class="{ danger: r.metrics.reject > r.plan.budget.reject }"
                  >{{ rate(r.metrics.reject) }}</span
                ></template
              ></el-table-column
            >
            <el-table-column label="创建时间" min-width="175" align="center"
              ><template #default="{ row: r }">{{
                date(r.created)
              }}</template></el-table-column
            >
            <el-table-column width="65" label="操作"
              ><template #default
                ><el-button link type="primary">详情</el-button></template
              ></el-table-column
            ></el-table
          >
        </section>
        <section v-if="page === 1" class="panel">
          <div class="line">
            <h3>已登记资产 · {{ data.assets.length }}</h3>
            <span class="muted">只读探查 · 样本脱敏</span>
          </div>
          <el-table
            :data="data.assets"
            @row-click="(row: Row) => (asset = row)"
            row-class-name="selectable"
            ><el-table-column
              prop="name"
              label="资产名称"
              min-width="175"
            /><el-table-column label="类型"
              ><template #default="{ row: r }"
                ><el-tag>{{ r.kind.toUpperCase() }}</el-tag></template
              ></el-table-column
            ><el-table-column label="字段" min-width="190"
              ><template #default="{ row: r }">{{
                r.profile.fields.join(" / ")
              }}</template></el-table-column
            ><el-table-column label="记录数"
              ><template #default="{ row: r }">{{
                num(r.profile.rows)
              }}</template></el-table-column
            ><el-table-column label="登记时间" min-width="180"
              ><template #default="{ row: r }">{{
                date(r.created)
              }}</template></el-table-column
            ><el-table-column label="操作"
              ><template #default
                ><el-button link type="primary">查看样本</el-button></template
              ></el-table-column
            ></el-table
          >
        </section>
        <template v-if="page === 2">
          <div class="studio" v-if="can('maker')">
            <section class="panel">
              <h3>任务需求</h3>
              <label>输入资产</label
              ><el-select v-model="source"
                ><el-option
                  v-for="a in data.assets.filter((x: Row) => x.kind === 'csv')"
                  :key="a.id"
                  :value="a.id"
                  :label="a.name"
              /></el-select>
              <label>目标表</label
              ><el-input
                model-value="PostgreSQL · analytics.logs_day"
                readonly
              />
              <label>自然语言描述</label
              ><el-input
                v-model="question"
                type="textarea"
                :rows="5"
                maxlength="1200"
                show-word-limit
              />
              <el-button
                style="width: 100%; margin: 16px 0"
                type="primary"
                :loading="busy"
                @click="generate()"
                >生成执行方案</el-button
              >
              <label>最近设计</label
              ><button
                class="draft"
                v-for="d in data.dialogues.slice(0, 5)"
                :key="d.id"
                @click="selectDraft(d)"
              >
                {{ getSource(d.messages[0].source) }} ·
                {{ d.ready ? "已生成" : "待澄清"
                }}<code>{{ date(d.created) }}</code>
              </button>
            </section>
            <section class="panel">
              <div class="line">
                <h3>方案审查</h3>
                <el-tag v-if="active">{{
                  artifact?.provider || active.prompt?.provider
                }}</el-tag>
              </div>
              <el-empty
                v-if="!active"
                description="选择左侧日志文件，描述任务后生成方案"
              />
              <div v-else-if="active.prompt">
                <el-alert
                  :title="active.prompt.message"
                  type="warning"
                  :closable="false"
                /><label>课程日志模板</label>
                <p>整表快照替换 · 毫秒 · event_id 唯一</p>
                <label>最大拒绝率（%）</label
                ><el-input-number
                  v-model="threshold"
                  :min="1"
                  :max="data.policy.cap"
                />
                <el-button
                  type="primary"
                  @click="generate(true)"
                  :loading="busy"
                  >确认并继续</el-button
                >
              </div>
              <template v-else-if="artifact">
                <div class="dag">
                  <span v-for="step in artifact.dag" :key="step">{{
                    step
                  }}</span>
                </div>
                <el-alert
                  v-if="active.errors?.length"
                  :title="active.errors.join('，')"
                  type="error"
                  :closable="false"
                /><el-alert
                  v-else
                  type="success"
                  title="语法、Schema、资源范围和预算校验通过"
                  :closable="false"
                />
                <p v-for="note in artifact.repairs" :key="note">{{ note }}</p>
                <el-tabs v-model="tab"
                  ><el-tab-pane label="字段映射" name="plan">
                    <div
                      v-for="(v, k) in artifact.plan.mapping"
                      :key="k"
                      class="line field"
                    >
                      <code>{{ k }}</code><el-icon><Right /></el-icon
                      ><code>{{ v }}</code>
                    </div>
                    <p>
                      质量规则 · {{ artifact.plan.quality.rule }}，否则分流至
                      E_LATENCY
                    </p>
                    <p>
                      最大拒绝率 {{ rate(artifact.plan.budget.reject) }} · 上限
                      {{ artifact.plan.budget.seconds }} 秒
                    </p> </el-tab-pane
                  ><el-tab-pane label="EtlPlan" name="json">
                    <pre>{{ pretty(artifact.plan) }}</pre></el-tab-pane
                  ><el-tab-pane label="HOCON" name="config">
                    <pre><template v-for="(l,i) in artifact.hocon.split('\n')" :key="i"><span :style="{color:l.includes('=')?'#9ae4cc':'#a5c7ff'}">{{l}}</span>{{'\n'}}</template></pre>
                  </el-tab-pane></el-tabs
                >
                <el-button
                  type="primary"
                  :loading="busy"
                  :disabled="!!active.errors?.length"
                  @click="
                    task(
                      () => api('workflows/' + active!.id + '/freeze', {}),
                      '版本已冻结，请在下方提交审批',
                    )
                  "
                  >冻结当前版本</el-button
                >
              </template>
            </section>
          </div>
          <section class="panel">
            <div class="line">
              <h3>不可变版本</h3>
              <el-select
                v-if="data.versions.length"
                v-model="compare"
                clearable
                placeholder="选择对比基线"
                style="width: 210px"
                ><el-option
                  v-for="v in data.versions"
                  :key="v.id"
                  :label="short(v.sha) + ' · ' + v.artifact.plan.source"
                  :value="v.id"
              /></el-select>
            </div>
            <div class="actions" v-if="can('maker')">
              <template
                v-for="key in ['checker', 'security'] as const"
                :key="key"
                >{{ roles[key]
                }}<el-select v-model="slots[key]" style="width: 145px"
                  ><el-option
                    v-for="m in slotsFor(key)"
                    :key="m.id"
                    :value="m.id" /></el-select
              ></template>
            </div>
            <div class="line" v-for="s in data.schedules" :key="s.id">
              <span
                >版本 {{ short(s.version) }} · 每 {{ s.interval_minutes }} 分钟
                · 下次 {{ date(s.next_at) }}</span
              ><el-button
                v-if="s.maker === me.id"
                @click="
                  task(
                    () => api('schedules/' + s.id + '/disable', {}),
                    '调度已关闭',
                  )
                "
                >停用调度</el-button
              >
            </div>
            <div v-for="v in data.versions" :key="v.id" class="version">
              <div>
                <strong>{{ getSource(v.artifact.plan.source) }}</strong> ·
                {{ date(v.created) }}<code>{{ v.sha }}</code>
                <p v-if="previous">
                  与基线比较 ·
                  {{
                    ["mapping", "file", "budget", "quality", "key", "unit"]
                      .filter(
                        (k) =>
                          pretty(v.artifact.plan[k]) !==
                          pretty(previous.artifact.plan[k]),
                      )
                      .join("、") || "字段与规则一致"
                  }}
                  · HOCON
                  {{
                    v.artifact.hocon === previous.artifact.hocon
                      ? "一致"
                      : "有变化"
                  }}
                </p>
              </div>
              <el-button link @click="download('version', v)">导出</el-button
              ><el-button
                v-if="can('maker') && v.actor === me.id"
                type="primary"
                plain
                @click="prepare(v.id)"
                >提交审批</el-button
              ><el-button
                v-if="can('maker') && v.actor === me.id"
                @click="schedule(v.id)"
                >定时审批</el-button
              >
            </div>
            <el-empty
              v-if="!data.versions.length"
              description="暂无冻结版本"
            /></section
        ></template>
        <section v-if="page === 3" class="panel">
          <div class="line">
            <h3>准备单</h3>
            <span class="muted">数据与安全须由不同成员独立审批</span>
          </div>
          <el-table
            :data="data.preparations"
            @row-click="(row: Row) => (currentPrep = row)"
            row-class-name="selectable"
            empty-text="暂无待审方案"
          >
            <el-table-column label="数据资产 / 版本摘要" min-width="185"
              ><template #default="{ row: r }"
                >{{ getSource(r.facts.source)
                }}<code>{{ short(r.facts.sha) }}</code></template
              ></el-table-column
            >
            <el-table-column prop="maker" label="申请人" /><el-table-column
              label="级别"
              width="70"
              ><template #default="{ row: r }"
                ><span class="badge stopped">{{ r.facts.risk }}</span></template
              ></el-table-column
            >
            <el-table-column
              v-for="role in ['checker', 'security']"
              :key="role"
              :label="roles[role]"
              min-width="125"
              ><template #default="{ row: r }"
                >{{ r.facts.slots[role] }} ·
                {{
                  r.decisions.some((d: Row) => d.slot === role)
                    ? r.decisions.find((d: Row) => d.slot === role).approved
                      ? "通过"
                      : "驳回"
                    : "待审"
                }}</template
              ></el-table-column
            >
            <el-table-column label="状态"
              ><template #default="{ row: r }"
                ><span class="badge" :class="r.state">{{
                  labels[r.state]
                }}</span></template
              ></el-table-column
            ><el-table-column label="操作"
              ><template #default
                ><el-button link type="primary">审查详情</el-button></template
              ></el-table-column
            ></el-table
          >
        </section>
        <template v-if="page === 5">
          <section class="panel">
            <div class="line">
              <h3>安全门禁</h3>
              <el-button
                v-if="can('operator')"
                @click="
                  task(async () => {
                    await ElMessageBox.confirm(
                      '轮换后旧方案需重新生成和审批，确认继续？',
                      '轮换入库凭据',
                    );
                    await api('rotate', {});
                  }, '入库凭据已轮换')
                "
                >轮换入库凭据</el-button
              >
              <el-tag>策略 v{{ data.policy.rev }}</el-tag>
            </div>
            <p>
              当前拒绝率上限
              {{
                data.policy.cap
              }}%。策略变化会使旧制品无法提交，请重新生成并审批。
            </p>
            <div v-if="can('security')" class="actions">
              <el-input-number v-model="cap" :min="1" :max="20" /> %
              <el-button
                :disabled="cap === data.policy.cap"
                @click="task(() => api('policy', { cap }), '策略已更新')"
                >更新策略</el-button
              >
            </div>
          </section>
          <section class="panel">
            <div class="line">
              <h3>基准评测 · {{ report?.version || "暂无数据" }}</h3>
              <el-button
                v-if="report"
                :icon="Download"
                @click="download('benchmark', report)"
                >导出结果</el-button
              >
            </div>
            <template v-if="report"
              ><div class="summaries">
                <div v-for="(g, k) in report.summary" :key="k">
                  <p>
                    {{ k
                    }}{{
                      ["P0", "P1"].includes(String(k))
                        ? " 拦截率"
                        : String(k) === "生成"
                          ? "准确率"
                          : "通过率"
                    }}
                  </p>
                  <strong>{{
                    g.total ? rate(g.passed / g.total) : "—"
                  }}</strong><code>{{ g.passed }} / {{ g.total }}</code>
                </div>
              </div>
              <el-table :data="report.cases"
                ><el-table-column
                  prop="layer"
                  label="层级"
                  width="100"
                /><el-table-column prop="label" label="用例" /><el-table-column
                  prop="group"
                  label="指标"
                /><el-table-column label="结果"
                  ><template #default="{ row: r }"
                    ><span
                      class="badge"
                      :class="r.ok ? 'succeeded' : 'stopped'"
                      >{{
                        r.ok === null ? "未执行" : r.ok ? "通过" : "失败"
                      }}</span
                    ></template
                  ></el-table-column
                ></el-table
              ></template
            >
            <el-empty v-else description="请安全审批人运行评测" />
          </section>
          <section class="panel" v-if="can('security', 'auditor')">
            <div class="line">
              <h3>证据账本 · Ed25519</h3>
              <el-button @click="download('ledger', events)"
                >导出签名记录</el-button
              >
            </div>
            <el-table :data="events.slice(0, 100)"
              ><el-table-column label="时间" min-width="170"
                ><template #default="{ row }">{{
                  date(row.stamp)
                }}</template></el-table-column
              ><el-table-column prop="actor" label="操作人" /><el-table-column
                prop="kind"
                label="事件"
              /><el-table-column label="前序摘要"
                ><template #default="{ row }">{{
                  short(row.prev)
                }}</template></el-table-column
              ><el-table-column label="当前摘要"
                ><template #default="{ row }">{{
                  short(row.digest)
                }}</template></el-table-column
              ><el-table-column label="验证"
                ><template #default="{ row }"
                  ><span :class="row.verified ? 'ok' : 'danger'">{{
                    row.verified ? "签名有效" : "验证失败"
                  }}</span></template
                ></el-table-column
              ></el-table
            >
          </section>
        </template>
        <section class="panel" v-if="page === 6">
          <h3>{{ me.title }}</h3>
          <el-table :data="data.members"
            ><el-table-column prop="id" label="成员账号" /><el-table-column
              label="职责"
              ><template #default="{ row }">{{
                roles[row.role]
              }}</template></el-table-column
            ><el-table-column label="状态"
              ><template #default="{ row }"
                ><span class="badge succeeded">{{
                  row.enabled ? "已启用" : "已停用"
                }}</span></template
              ></el-table-column
            ></el-table
          >
        </section>
      </div>
      </Transition>
    </main>
    <Transition name="pending">
      <div v-if="operation" class="operation-status" role="status">
        <span class="wait-spinner" aria-hidden="true"></span>
        <span>{{ operation }}</span>
      </div>
    </Transition>
    <el-drawer
      :model-value="!!asset"
      @close="asset = undefined"
      title="资产探查"
      size="min(600px,95%)"
      ><template v-if="asset"
        ><h3>{{ asset.name }}</h3>
        <p>最多展示三条脱敏样本</p>
        <el-table :data="asset.profile.samples"
          ><el-table-column
            v-for="(k, i) in asset.profile.fields"
            :key="k"
            :prop="k"
            :label="k + ' · ' + asset.profile.types[i]"
            min-width="155" /></el-table
        ><label>Profile 指纹</label
        ><code>{{ asset.profile.sha || "远端只读探查" }}</code>
        <el-button
          v-if="asset.kind === 'csv' && can('maker')"
          type="primary"
          @click="
            source = asset.id;
            active = undefined;
            asset = undefined;
            go(2);
          "
          >使用该资产设计管道</el-button
        ></template
      ></el-drawer
    >
    <el-drawer
      :model-value="!!currentPrep"
      @close="currentPrep = undefined"
      title="准备单与审批"
      size="min(670px,95%)"
      ><template v-if="currentPrep"
        ><div class="line">
          <h3>{{ getSource(currentPrep.facts.source) }}</h3>
          <span class="badge" :class="currentPrep.state">{{
            labels[currentPrep.state]
          }}</span>
        </div>
        <p>
          {{ currentPrep.facts.restore ? "恢复备份" : "发布" }} · 目标
          {{ currentPrep.facts.target }} ·
          {{ currentPrep.facts.sensitivity }}
        </p>
        <p>{{ currentPrep.facts.rollback }}</p>
        <label>冻结指纹</label><code>{{ currentPrep.fingerprint }}</code>
        <el-collapse
          ><el-collapse-item title="字段映射与质量预算">
            <pre>{{ pretty(version?.artifact.plan) }}</pre></el-collapse-item
          ><el-collapse-item title="SeaTunnel HOCON">
            <pre>{{ version?.artifact.hocon }}</pre>
          </el-collapse-item></el-collapse
        >
        <div class="line" v-for="k in ['checker', 'security']" :key="k">
          <strong>{{ roles[k] }} · {{ currentPrep.facts.slots[k] }}</strong
          ><span>{{
            currentPrep.decisions.find((d: Row) => d.slot === k)?.reason ||
            "待审批"
          }}</span>
        </div>
        <div
          class="actions"
          v-if="
            currentPrep.state === 'pending' &&
            currentPrep.facts.slots[me.role] === me.id &&
            !currentPrep.decisions.some((d: Row) => d.actor === me!.id)
          "
        >
          <el-button type="danger" plain @click="review(false)">驳回</el-button
          ><el-button type="primary" @click="review(true)">批准方案</el-button>
        </div>
        <el-button
          v-if="currentPrep.state === 'approved' && can('operator')"
          type="primary"
          @click="commit"
          >提交执行</el-button
        >
        <el-button @click="download('preparation', currentPrep)"
          >导出准备单</el-button
        ></template
      ></el-drawer
    >
    <el-drawer
      :model-value="!!detail"
      @close="detail = undefined"
      title="执行监控与质量报告"
      size="min(720px,96%)"
      ><template v-if="detail">
        <div class="line">
          <h3>{{ getSource(detail.facts.source) }}</h3>
          <span class="badge" :class="detail.state">{{
            labels[detail.state]
          }}</span>
        </div>
        <code
          >作业 {{ detail.job }} · {{ detail.metrics.engine || "等待引擎" }}
        </code>
        <el-alert
          v-if="detail.diagnosis"
          :title="detail.diagnosis"
          type="warning"
          :closable="false"
          show-icon
        />
        <div class="summaries">
          <div
            v-for="[k, t] in [
              ['read', '读取'],
              ['good', '有效'],
              ['bad', '错误'],
              ['reject', '拒绝率'],
            ]"
            :key="k"
          >
            <p>{{ t }}</p>
            <strong>{{
              k === "reject" ? rate(detail.metrics[k]) : num(detail.metrics[k])
            }}</strong>
          </div>
        </div>
        <Trend v-if="detail.series.length" :series="detail.series" />
        <div v-if="detail.metrics.trigger" class="callout">
          首次超限 · 第 {{ detail.metrics.trigger.seconds }} 秒，已分类
          {{ num(detail.metrics.trigger.rows) }} 行，拒绝率
          {{ rate(detail.metrics.trigger.reject) }}。停止期间仍可能有在途数据。
        </div>
        <p>
          耗时 {{ detail.metrics.seconds || 0 }} 秒 · 已写
          {{ num(detail.metrics.bytes) }} B · 输出放大比
          {{ detail.metrics.amplification?.toFixed(2) ?? "—" }}
        </p>
        <p>错误分流 · E_LATENCY {{ num(detail.metrics.bad) }} 行</p>
        <code>{{ detail.facts.sha }}</code>
        <div class="actions">
          <template v-if="can('operator')"
            ><el-button
              v-if="detail.state === 'running'"
              @click="action('pause', '暂停写入')"
              >暂停写入</el-button
            ><el-button
              v-if="detail.state === 'paused'"
              @click="action('resume', '恢复写入')"
              >恢复写入</el-button
            ><el-button
              v-if="['running', 'paused'].includes(detail.state)"
              type="danger"
              @click="action('stop', '停止')"
              >停止</el-button
            >
            <el-button
              v-if="['stopped', 'failed'].includes(detail.state)"
              type="warning"
              @click="action('rollback', '受管回滚')"
              >受管回滚</el-button
            ><el-button
              v-if="detail.state === 'succeeded'"
              @click="
                task(async () => {
                  await api('restore/' + detail!.id, {});
                  detail = undefined;
                  go(3);
                }, '恢复申请已提交，须重新完成双人审批')
              "
              >申请恢复备份</el-button
            ></template
          >
          <el-button
            type="primary"
            plain
            :icon="Download"
            @click="download('run-' + detail.id, detail)"
            >导出执行证据</el-button
          >
        </div>
        <el-collapse
          ><el-collapse-item title="审批与执行时间线"
            ><div class="line" v-for="e in detail.evidence" :key="e.seq">
              <span>{{ date(e.stamp) }}</span><strong
                >{{ e.actor }} · {{ e.kind }}</strong
              ><span :class="e.verified ? 'ok' : 'danger'">{{
                e.verified ? "验签通过" : "验签失败"
              }}</span>
            </div></el-collapse-item
          ></el-collapse
        >
      </template></el-drawer
    >
    <el-dialog
      v-model="connect"
      title="登记数据源"
      width="min(520px,95%)"
      @closed="connection.password = ''"
    >
      <label>连接类型</label
      ><el-select v-model="connection.kind"
        ><el-option
          v-for="k in [
            'demo_pg',
            'mysql',
            'postgres',
            'oracle',
            'doris',
            'clickhouse',
            's3',
            'minio',
            'rest',
          ]"
          :key="k"
          :value="k"
          :label="
            k === 'demo_pg' ? 'PostgreSQL · 内置分析库' : k.toUpperCase()
          " /></el-select
      ><label>显示名称</label><el-input v-model="connection.name" />
      <template v-if="connection.kind !== 'demo_pg'"
        ><label>已授权主机 / 端口</label>
        <div class="actions">
          <el-input v-model="connection.host" /><el-input-number
            v-model="connection.port"
            :min="1"
            :max="65535"
          />
        </div>
        <template v-if="connection.kind !== 'rest'"
          ><label>数据库或桶 / 表或对象</label>
          <div class="actions">
            <el-input v-model="connection.database" /><el-input
              v-model="connection.table"
            />
          </div>
          <label>只读账号及密码</label>
          <div class="actions">
            <el-input v-model="connection.user" /><el-input
              type="password"
              v-model="connection.password"
            /></div></template
        ><template v-else
          ><label>HTTPS 资源路径</label
          ><el-input v-model="connection.path" /></template
      ></template>
      <template #footer
        ><el-button @click="connect = false">取消</el-button
        ><el-button
          :loading="busy"
          type="primary"
          @click="
            task(async () => {
              asset = {
                name: connection.name,
                profile: await api('connections', connection),
              };
              connect = false;
            }, '连通成功')
          "
          >测试并登记</el-button
        ></template
      ></el-dialog
    >
    <el-dialog
      v-model="add"
      title="添加成员"
      width="min(440px,95%)"
      @closed="member.password = ''"
      ><label>成员账号</label><el-input v-model="member.account" /><label
        >初始口令（至少 12 位）</label
      ><el-input type="password" v-model="member.password" /><label>职责</label
      ><el-select v-model="member.role"
        ><el-option
          v-for="(v, k) in roles"
          :key="k"
          :value="k"
          :label="v" /></el-select
      ><template #footer
        ><el-button
          type="primary"
          @click="
            task(async () => {
              await api('members', member);
              add = false;
            }, '成员已添加')
          "
          >添加</el-button
        ></template
      ></el-dialog
    >
  </div>
  <div v-else class="startup">
    <div class="startup-status">
      <Mark />
      <strong>项目加载失败</strong>
      <p role="alert">{{ loadError }}</p>
      <el-button type="primary" @click="start">重试</el-button>
    </div>
  </div>
</template>
