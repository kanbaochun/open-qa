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
const isStandaloneRoute = computed(() => isLoginRoute.value || route.path.startsWith("/consult"));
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
  --sidebar-bg: #07111f;
  --sidebar-text: #e5eefb;
  --sidebar-text-secondary: #8da0ba;
  --sidebar-hover: rgba(45, 212, 191, 0.1);
  --sidebar-active: rgba(59, 130, 246, 0.18);
  --sidebar-border: rgba(148, 163, 184, 0.18);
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
  background:
    radial-gradient(circle at 18% 12%, rgba(34, 211, 238, 0.2), transparent 30%),
    radial-gradient(circle at 82% 8%, rgba(139, 92, 246, 0.16), transparent 26%),
    linear-gradient(135deg, #eaf2fb 0%, #f8fbff 48%, #edf7f5 100%);
  overflow: hidden;
}

.app-layout.standalone-layout {
  display: block;
}

.sidebar {
  width: var(--sidebar-width);
  min-width: var(--sidebar-width);
  height: 100%;
  background:
    linear-gradient(180deg, rgba(7, 17, 31, 0.98), rgba(11, 25, 44, 0.96)),
    radial-gradient(circle at top left, rgba(34, 211, 238, 0.2), transparent 28%);
  border-right: 1px solid var(--sidebar-border);
  overflow: hidden;
  transition: width 0.2s, min-width 0.2s;
  box-shadow: 18px 0 44px rgba(15, 23, 42, 0.18);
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
  background:
    linear-gradient(90deg, rgba(15, 23, 42, 0.04) 1px, transparent 1px),
    linear-gradient(180deg, rgba(15, 23, 42, 0.035) 1px, transparent 1px);
  background-size: 32px 32px;
}

.main-area::before {
  content: "";
  position: absolute;
  inset: 0;
  pointer-events: none;
  background:
    radial-gradient(circle at 68% 18%, rgba(59, 130, 246, 0.14), transparent 28%),
    linear-gradient(180deg, rgba(255, 255, 255, 0.74), rgba(255, 255, 255, 0.38));
}

.main-area > :deep(*) {
  position: relative;
  z-index: 1;
}
</style>
