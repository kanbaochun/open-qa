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
const isStandaloneRoute = computed(() => isLoginRoute.value || route.path === "/consult");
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
  --sidebar-text: #303133;
  --sidebar-text-secondary: #909399;
  --sidebar-hover: #f0f1f3;
  --sidebar-active: #f0f1f3;
  --sidebar-border: #e8eaed;
}
</style>

<style scoped>
.app-layout {
  display: flex;
  height: 100%;
}

.app-layout.standalone-layout {
  display: block;
}

.sidebar {
  width: var(--sidebar-width);
  min-width: var(--sidebar-width);
  height: 100%;
  background-color: var(--sidebar-bg);
  border-right: 1px solid var(--sidebar-border);
  overflow: hidden;
  transition: width 0.2s, min-width 0.2s;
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
  background-color: #ffffff;
}
</style>
