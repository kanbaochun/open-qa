<template>
  <div class="app-layout" :class="{ 'standalone-layout': isStandaloneRoute }">
    <aside
      v-if="!isStandaloneRoute"
      class="sidebar"
      :class="{ collapsed: appStore.sidebarCollapsed }"
    >
      <Sidebar />
    </aside>
    <el-button
      v-if="!isStandaloneRoute && appStore.sidebarCollapsed"
      class="sidebar-expand-btn"
      :icon="Expand"
      circle
      @click="appStore.toggleSidebar"
    />
    <main class="main-area">
      <router-view />
    </main>
  </div>
</template>

<script setup lang="ts">
import Sidebar from "./components/Sidebar.vue";
import { useAppStore } from "@/stores/app";
import { computed } from "vue";
import { useRoute } from "vue-router";
import { Expand } from "@element-plus/icons-vue";

const appStore = useAppStore();
const route = useRoute();
const isLoginRoute = computed(() => route.path === "/login");
const isStandaloneRoute = computed(() =>
  isLoginRoute.value ||
  route.path.startsWith("/consult") ||
  route.path.startsWith("/source-preview")
);
</script>

<style>
html,
body,
#app {
  margin: 0;
  padding: 0;
  height: 100%;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto,
    "Helvetica Neue", Arial, sans-serif;
}

:root {
  --sidebar-width: 280px;
  --sidebar-bg: #ffffff;
  --sidebar-text: #111827;
  --sidebar-text-secondary: #64748b;
  --sidebar-hover: #f1f5f9;
  --sidebar-active: #eff6ff;
  --sidebar-border: #e5e7eb;
  --brand-cyan: #22d3ee;
  --brand-blue: #3b82f6;
  --brand-violet: #8b5cf6;
  --page-bg: #eef4fb;
  color: #172033;
}

* {
  box-sizing: border-box;
}
</style>

<style scoped>
.app-layout {
  display: flex;
  height: 100%;
  background: #ffffff;
  overflow: hidden;
}

.app-layout.standalone-layout {
  display: block;
}

.sidebar {
  width: var(--sidebar-width);
  min-width: var(--sidebar-width);
  height: 100%;
  background: var(--sidebar-bg);
  border-right: 1px solid var(--sidebar-border);
  overflow: hidden;
  transition: width 0.2s, min-width 0.2s;
  box-shadow: 12px 0 30px rgba(15, 23, 42, 0.06);
}

.sidebar.collapsed {
  width: 0;
  min-width: 0;
}

.sidebar-expand-btn {
  position: fixed;
  top: 14px;
  left: 14px;
  z-index: 20;
  box-shadow: 0 6px 16px rgba(15, 23, 42, 0.12);
}

.main-area {
  flex: 1;
  height: 100%;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  position: relative;
  background: #ffffff;
}

.main-area::before {
  display: none;
}

.main-area > :deep(*) {
  position: relative;
  z-index: 1;
}
</style>
