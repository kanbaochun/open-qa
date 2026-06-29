<template>
  <div class="home-page">
    <section class="home-hero">
      <div class="hero-copy">
        <span class="eyebrow">Robot Service Console</span>
        <h1>{{ greeting }}，{{ userNickname }}</h1>
        <p>机器人服务后台已就绪。</p>
      </div>
      <div class="hero-status">
        <span>当前身份</span>
        <strong>{{ authStore.user?.isSuperAdmin ? "超级管理员" : authStore.isAdmin ? "管理员" : "普通用户" }}</strong>
      </div>
    </section>

    <section class="quick-grid">
      <article
        v-for="item in visibleEntries"
        :key="item.path"
        class="quick-card"
        tabindex="0"
        role="button"
        @click="router.push(item.path)"
        @keydown.enter="router.push(item.path)"
        @keydown.space.prevent="router.push(item.path)"
      >
        <div class="quick-icon">
          <el-icon><component :is="item.icon" /></el-icon>
        </div>
        <div>
          <h2>{{ item.title }}</h2>
          <p>{{ item.subtitle }}</p>
        </div>
        <el-icon class="quick-arrow"><ArrowRight /></el-icon>
      </article>
    </section>

    <section class="workbench-band">
      <div class="band-title">
        <h2>今日工作台</h2>
        <p>{{ todayText }}</p>
      </div>
      <div class="status-strip">
        <div>
          <span>菜单权限</span>
          <strong>{{ authStore.permissions.includes("*") ? "全部" : `${authStore.permissions.length} 项` }}</strong>
        </div>
        <div>
          <span>数据范围</span>
          <strong>{{ dataScopeText }}</strong>
        </div>
        <div>
          <span>可用模块</span>
          <strong>{{ visibleEntries.length }} 个</strong>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { useRouter } from "vue-router";
import {
  ArrowRight,
  CollectionTag,
  DataAnalysis,
  FolderOpened,
  Lock,
  Management,
  TrendCharts,
  Warning,
} from "@element-plus/icons-vue";
import { useAuthStore } from "@/stores/auth";

const router = useRouter();
const authStore = useAuthStore();

const entries = [
  {
    title: "机器人管理",
    subtitle: "配置机器人、测试问答与查看会话",
    path: "/robots",
    permission: "robot:config",
    icon: Management,
  },
  {
    title: "数据管理",
    subtitle: "查看咨询数据、服务记录和质量反馈",
    path: "/data",
    permission: "data:view",
    icon: TrendCharts,
  },
  {
    title: "知识库管理",
    subtitle: "维护机器人检索知识内容",
    path: "/knowledge",
    permission: "knowledge:list",
    icon: FolderOpened,
  },
  {
    title: "技能管理",
    subtitle: "维护智能体可调用的业务技能",
    path: "/skills",
    permission: "skill:list",
    icon: DataAnalysis,
  },
  {
    title: "敏感词",
    subtitle: "配置咨询拦截词库",
    path: "/sensitive-words",
    permission: "sensitive-word:list",
    icon: Warning,
  },
  {
    title: "标注管理",
    subtitle: "处理自动标注与人工标注任务",
    path: "/annotations/auto",
    permission: "annotation:auto",
    icon: CollectionTag,
  },
  {
    title: "权限管理",
    subtitle: "维护账号、角色和菜单授权",
    path: "/permissions",
    superAdminOnly: true,
    icon: Lock,
  },
];

const visibleEntries = computed(() =>
  entries.filter((item) =>
    item.superAdminOnly ? authStore.user?.isSuperAdmin : item.permission && authStore.hasPermission(item.permission)
  )
);
const userNickname = computed(() => {
  const nickname = authStore.user?.displayName?.trim();
  return nickname || authStore.user?.username || "用户";
});
const greeting = computed(() => {
  const hour = new Date().getHours();
  if (hour < 6) return "夜深了";
  if (hour < 12) return "上午好";
  if (hour < 18) return "下午好";
  return "晚上好";
});
const todayText = computed(() =>
  new Date().toLocaleDateString("zh-CN", {
    timeZone: "Asia/Shanghai",
    year: "numeric",
    month: "long",
    day: "numeric",
    weekday: "long",
  }),
);
const dataScopeText = computed(() => {
  const scope = authStore.dataScope.scopeType;
  if (scope === "ALL") return "全部数据";
  if (scope === "CUSTOM") return "指定范围";
  return "仅本人数据";
});
</script>

<style scoped>
.home-page {
  width: 100%;
  height: 100%;
  padding: 32px;
  overflow-y: auto;
  box-sizing: border-box;
  background:
    linear-gradient(90deg, rgba(186, 230, 253, 0.26) 1px, transparent 1px),
    linear-gradient(180deg, rgba(186, 230, 253, 0.22) 1px, transparent 1px),
    #f4f9ff;
  background-size: 28px 28px;
}

.home-hero {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
  min-height: 176px;
  padding: 32px;
  border: 1px solid #d9eafe;
  border-radius: 8px;
  background: #ffffff;
  box-shadow: 0 18px 42px rgba(59, 130, 246, 0.08);
}

.eyebrow {
  display: block;
  margin-bottom: 10px;
  color: #2563eb;
  font-size: 12px;
  font-weight: 760;
  text-transform: uppercase;
}

.hero-copy h1 {
  margin: 0;
  color: #0f172a;
  font-size: 32px;
  font-weight: 780;
}

.hero-copy p {
  margin: 10px 0 0;
  color: #64748b;
  font-size: 15px;
}

.hero-status {
  min-width: 160px;
  padding: 18px;
  border: 1px solid #dbeafe;
  border-radius: 8px;
  background: #eff6ff;
}

.hero-status span,
.status-strip span {
  display: block;
  color: #64748b;
  font-size: 12px;
}

.hero-status strong,
.status-strip strong {
  display: block;
  margin-top: 6px;
  color: #0f172a;
  font-size: 18px;
}

.quick-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 16px;
  margin-top: 18px;
}

.quick-card {
  display: grid;
  grid-template-columns: 44px minmax(0, 1fr) 20px;
  align-items: center;
  gap: 14px;
  min-height: 104px;
  padding: 18px;
  border: 1px solid #dbeafe;
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.94);
  cursor: pointer;
  transition: border-color 0.16s, box-shadow 0.16s, transform 0.16s;
}

.quick-card:hover,
.quick-card:focus {
  border-color: #93c5fd;
  box-shadow: 0 14px 32px rgba(37, 99, 235, 0.10);
  outline: none;
  transform: translateY(-1px);
}

.quick-icon {
  display: grid;
  place-items: center;
  width: 44px;
  height: 44px;
  border-radius: 8px;
  background: #e0f2fe;
  color: #2563eb;
  font-size: 22px;
}

.quick-card h2 {
  margin: 0;
  color: #0f172a;
  font-size: 16px;
}

.quick-card p {
  margin: 6px 0 0;
  color: #64748b;
  font-size: 13px;
  line-height: 1.5;
}

.quick-arrow {
  color: #94a3b8;
}

.workbench-band {
  margin-top: 18px;
  padding: 24px;
  border: 1px solid #d9eafe;
  border-radius: 8px;
  background: #ffffff;
}

.band-title {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 18px;
}

.band-title h2 {
  margin: 0;
  color: #0f172a;
  font-size: 18px;
}

.band-title p {
  margin: 0;
  color: #64748b;
  font-size: 13px;
}

.status-strip {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}

.status-strip > div {
  padding: 16px;
  border: 1px solid #e0f2fe;
  border-radius: 8px;
  background: #f8fbff;
}

@media (max-width: 760px) {
  .home-page {
    padding: 18px;
  }

  .home-hero,
  .band-title {
    align-items: flex-start;
    flex-direction: column;
  }

  .hero-copy h1 {
    font-size: 26px;
  }

  .status-strip {
    grid-template-columns: 1fr;
  }
}
</style>
