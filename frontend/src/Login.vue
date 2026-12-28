<script setup lang="ts">
import { ref, reactive } from "vue";
import { User, Lock, Right } from "@element-plus/icons-vue";
import { api } from "./api";
import Mark from "./Mark.vue";
const emit = defineEmits(["logged"]);
const form = reactive({ account: "", password: "" }),
  busy = ref(false),
  error = ref("");
async function login() {
  busy.value = true;
  error.value = "";
  try {
    await api("login", form);
    form.password = "";
    emit("logged");
  } catch (e: any) {
    error.value = e.message;
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <div class="login">
    <section class="splash">
      <div class="brand"><Mark />ETL Agent</div>
      <div class="intro">
        <small>DATA INTEGRATION</small>
        <h1>数据集成平台</h1>
        <p>从自然语言需求到可追溯的数据发布</p>
      </div>
      <svg class="diagram" viewBox="0 0 680 310" fill="none">
        <defs>
          <linearGradient id="flow">
            <stop stop-color="#5685ff" />
            <stop offset="1" stop-color="#58edda" />
          </linearGradient>
          <pattern
            id="dots"
            width="20"
            height="20"
            patternUnits="userSpaceOnUse"
          >
            <circle cx="2" cy="2" r="1" fill="#7b9dff" opacity=".33" />
          </pattern>
        </defs>
        <rect width="680" height="310" fill="url(#dots)" />
        <g stroke="url(#flow)" stroke-width="2">
          <path
            d="M80 72H188Q210 72 210 94V128Q210 150 232 150H445Q467 150 467 128V94Q467 72 489 72H600M80 230H188Q210 230 210 208V172Q210 150 232 150H445Q467 150 467 172V208Q467 230 489 230H600M80 150H600"
          />
        </g>
        <g
          v-for="(v, i) in [
            'CSV',
            'JSON',
            'SQL',
            '有效数据',
            '审计记录',
            '错误分流',
          ]"
          :key="v"
          :transform="
            'translate(' + (i < 3 ? 28 : 550) + ' ' + (48 + (i % 3) * 79) + ')'
          "
        >
          <rect
            width="102"
            height="46"
            rx="9"
            fill="#122958"
            stroke="#43609c"
          />
          <text
            x="51"
            y="28"
            font-size="14"
            text-anchor="middle"
            fill="#dae6ff"
          >
            {{ v }}
          </text>
        </g>
        <g transform="translate(340 150)">
          <circle r="90" stroke="#335594" />
          <circle r="75" stroke="#5e84da" stroke-dasharray="3 6" />
          <rect
            x="-51"
            y="-51"
            width="102"
            height="102"
            rx="24"
            transform="rotate(45)"
            fill="#285ee8"
            stroke="#769dff"
          />
          <path
            d="M-26-20H3L23 0 3 20H-26M-26 0H23"
            stroke="white"
            stroke-width="7"
            stroke-linejoin="round"
            stroke-linecap="round"
          />
          <circle cx="-26" r="6" fill="#63ecd3" />
        </g>
      </svg>
      <p class="splash-foot">ETL AGENT &nbsp; / &nbsp; 数据工程工作台</p>
    </section>
    <section class="signin">
      <form @submit.prevent="login">
        <div class="brand"><Mark />ETL Agent</div>
        <h2>登录工作台</h2>
        <p>使用项目成员账号继续</p>
        <label>账号</label
        ><el-input
          :prefix-icon="User"
          v-model.trim="form.account"
          placeholder="请输入账号"
          autocomplete="username"
          size="large"
        />
        <label>密码</label
        ><el-input
          :prefix-icon="Lock"
          v-model="form.password"
          type="password"
          show-password
          placeholder="请输入密码"
          autocomplete="current-password"
          size="large"
        />
        <div class="error">{{ error }}</div>
        <el-button
          type="primary"
          native-type="submit"
          :loading="busy"
          :disabled="!form.account || !form.password"
          size="large"
          >登录 <el-icon><Right /></el-icon
        ></el-button>
        <p class="hint">数据权限由项目角色决定，审批操作将记录在审计账本中。</p>
      </form>
    </section>
  </div>
</template>
