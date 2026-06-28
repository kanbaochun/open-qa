<template>
  <div class="sidebar-container">
    <!-- Logo / Brand -->
    <div class="sidebar-brand">
      <div class="brand-icon">
        <svg width="28" height="28" viewBox="0 0 28 28" fill="none" aria-hidden="true">
          <rect width="28" height="28" rx="8" fill="url(#sidebarLogo)" />
          <path d="M8 10h12M8 15h8" stroke="#EFFFFB" stroke-width="2.4" stroke-linecap="round" />
          <circle cx="21" cy="8" r="3" fill="#10B981" />
          <defs>
            <linearGradient id="sidebarLogo" x1="3" y1="2" x2="25" y2="27" gradientUnits="userSpaceOnUse">
              <stop stop-color="#22D3EE" />
              <stop offset=".55" stop-color="#3B82F6" />
              <stop offset="1" stop-color="#8B5CF6" />
            </linearGradient>
          </defs>
        </svg>
      </div>
      <div class="brand-copy">
        <span class="brand-name">智能问答后台管理</span>
        <span class="brand-subtitle">Knowledge AI Console</span>
      </div>
      <el-button class="collapse-btn" :icon="Fold" text size="small" @click="appStore.toggleSidebar" />
    </div>

    <div class="sidebar-divider" />

    <div class="section">
      <div
        class="nav-item"
        :class="{ active: route.path === '/home' }"
        @click="router.push('/home')"
      >
        <el-icon class="item-icon"><House /></el-icon>
        <span>首页</span>
      </div>
    </div>

    <div v-if="can('robot:config')" class="sidebar-divider" />

    <!-- Robot Management Navigation -->
    <div v-if="can('robot:config')" class="section">
      <div
        class="nav-item"
        :class="{ active: route.path === '/robots' || route.path === '/consult-page' }"
        @click="router.push('/robots')"
      >
        <el-icon class="item-icon"><Management /></el-icon>
        <span>机器人管理</span>
      </div>
    </div>

    <div v-if="can('knowledge:list')" class="sidebar-divider" />

    <!-- Knowledge Base Navigation -->
    <div v-if="can('knowledge:list')" class="section">
      <div
        class="nav-item"
        :class="{ active: route.path.startsWith('/knowledge') }"
        @click="router.push('/knowledge')"
      >
        <el-icon class="item-icon"><FolderOpened /></el-icon>
        <span>知识库管理</span>
      </div>
    </div>

    <div v-if="can('data:view')" class="sidebar-divider" />

    <!-- Data Management Navigation -->
    <div v-if="can('data:view')" class="section">
      <div
        class="nav-item"
        :class="{ active: route.path === '/data' || route.path === '/service-records' || route.path === '/quality-data' }"
        @click="router.push('/data')"
      >
        <el-icon class="item-icon"><TrendCharts /></el-icon>
        <span>数据管理</span>
      </div>
    </div>

    <div v-if="can('skill:list')" class="sidebar-divider" />

    <!-- Skills Navigation -->
    <div v-if="can('skill:list')" class="section">
      <div
        class="nav-item"
        :class="{ active: route.path === '/skills' }"
        @click="handleSkillsClick"
      >
        <el-icon class="item-icon"><DataAnalysis /></el-icon>
        <span>技能管理</span>
      </div>
    </div>

    <div v-if="can('sensitive-word:list')" class="sidebar-divider" />

    <!-- Sensitive Words Navigation -->
    <div v-if="can('sensitive-word:list')" class="section">
      <div
        class="nav-item"
        :class="{ active: route.path === '/sensitive-words' }"
        @click="router.push('/sensitive-words')"
      >
        <el-icon class="item-icon"><Warning /></el-icon>
        <span>敏感词</span>
      </div>
    </div>

    <div v-if="canAny(['annotation:auto', 'annotation:manual'])" class="sidebar-divider" />

    <!-- Annotation Management Navigation -->
    <div v-if="canAny(['annotation:auto', 'annotation:manual'])" class="section">
      <div
        class="nav-item"
        :class="{ active: route.path === '/annotations/auto' || route.path === '/annotations/manual' }"
        @click="annotationMenuOpen = !annotationMenuOpen"
      >
        <el-icon class="item-icon"><CollectionTag /></el-icon>
        <span>标注管理</span>
        <el-icon class="expand-icon" :class="{ open: annotationMenuOpen }"><ArrowRight /></el-icon>
      </div>
      <div v-show="annotationMenuOpen" class="sub-nav-group">
      <div
        v-if="can('annotation:auto')"
        class="nav-item sub-item"
        :class="{ active: route.path === '/annotations/auto' }"
        @click="router.push('/annotations/auto')"
      >
        <el-icon class="item-icon"><CircleCheck /></el-icon>
        <span>自动标注</span>
      </div>
      <div
        v-if="can('annotation:manual')"
        class="nav-item sub-item"
        :class="{ active: route.path === '/annotations/manual' }"
        @click="router.push('/annotations/manual')"
      >
        <el-icon class="item-icon"><EditPen /></el-icon>
        <span>手工标注</span>
      </div>
      </div>
    </div>

    <div v-if="canAny(['annotation:auto', 'annotation:manual'])" class="sidebar-divider" />

    <div class="sidebar-spacer" />

    <div v-if="can('account:list') || authStore.user?.isSuperAdmin" class="section bottom-section">
      <div
        class="nav-item"
        :class="{ active: route.path === '/accounts' || route.path === '/permissions' }"
        @click="permissionMenuOpen = !permissionMenuOpen"
      >
        <el-icon class="item-icon"><Lock /></el-icon>
        <span>权限管理</span>
        <el-icon class="expand-icon" :class="{ open: permissionMenuOpen }"><ArrowRight /></el-icon>
      </div>
      <div v-show="permissionMenuOpen" class="sub-nav-group">
        <div
          v-if="can('account:list')"
          class="nav-item sub-item"
          :class="{ active: route.path === '/accounts' }"
          @click="router.push('/accounts')"
        >
          <el-icon class="item-icon"><User /></el-icon>
          <span>账号管理</span>
        </div>
        <div
          v-if="authStore.user?.isSuperAdmin"
          class="nav-item sub-item"
          :class="{ active: route.path === '/permissions' }"
          @click="router.push('/permissions')"
        >
          <el-icon class="item-icon"><Lock /></el-icon>
          <span>菜单权限</span>
        </div>
      </div>
    </div>

    <!-- User Profile Bottom -->
    <div class="sidebar-footer">
      <div class="user-info">
        <el-avatar :size="28" :icon="UserFilled" />
        <div class="user-meta">
          <span class="user-name">{{ authStore.user?.username || "用户" }}</span>
          <span class="user-role">{{ authStore.isAdmin ? "管理员" : "普通用户" }}</span>
        </div>
      </div>
      <el-tooltip content="退出登录" placement="top">
        <el-button class="settings-btn" :icon="SwitchButton" text size="small" @click="handleLogout" />
      </el-tooltip>
    </div>

  </div>
</template>

<script setup lang="ts">
import { ref, watch } from "vue";
import { useRouter, useRoute } from "vue-router";
import {
  ArrowRight,
  CircleCheck,
  CollectionTag,
  DataAnalysis,
  EditPen,
  Fold,
  FolderOpened,
  House,
  Lock,
  Management,
  SwitchButton,
  TrendCharts,
  User,
  UserFilled,
  Warning,
} from "@element-plus/icons-vue";

import { useAppStore } from "@/stores/app";
import { useAuthStore } from "@/stores/auth";

const router = useRouter();
const route = useRoute();
const appStore = useAppStore();
const authStore = useAuthStore();
const permissionMenuOpen = ref(false);
const annotationMenuOpen = ref(false);

watch(
  () => route.path,
  (path) => {
    if (path === "/accounts" || path === "/permissions") {
      permissionMenuOpen.value = true;
    }
    if (path === "/annotations/auto" || path === "/annotations/manual") {
      annotationMenuOpen.value = true;
    }
  },
  { immediate: true },
);

function can(permission: string) {
  return authStore.hasPermission(permission);
}

function canAny(permissions: string[]) {
  return permissions.some((permission) => can(permission));
}

function handleSkillsClick() {
  appStore.setMode("chat");
  if (route.path !== "/skills") {
    router.push("/skills");
  }
}

function handleLogout() {
  authStore.logout();
  router.replace("/login");
}

</script>

<style scoped>
.sidebar-container {
  position: relative;
  display: flex;
  flex-direction: column;
  height: 100%;
  color: var(--sidebar-text);
  user-select: none;
  background: #ffffff;
}

.sidebar-container::before {
  display: none;
}

/* Brand */
.sidebar-brand {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  padding: 18px 16px 14px;
  gap: 10px;
}
.brand-icon {
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  border: 1px solid #e5e7eb;
  border-radius: 12px;
  background: #f8fafc;
  box-shadow: 0 8px 20px rgba(15, 23, 42, 0.06);
}
.brand-copy {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
  gap: 2px;
}
.brand-name {
  overflow: hidden;
  color: #111827;
  font-size: 15px;
  font-weight: 760;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.brand-subtitle {
  color: #64748b;
  font-size: 11px;
  letter-spacing: 0.6px;
  text-transform: uppercase;
}
.collapse-btn {
  color: var(--sidebar-text-secondary);
}

/* New Chat */
.new-chat-section {
  position: relative;
  z-index: 1;
  padding: 4px 12px 8px;
}
.new-chat-btn {
  width: 100%;
  height: 42px;
  border-radius: 8px;
  background: linear-gradient(135deg, #10b981, #2563eb 54%, #7c3aed);
  border: 1px solid rgba(125, 211, 252, 0.28);
  color: #fff;
  font-size: 14px;
  font-weight: 650;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  box-shadow: 0 12px 28px rgba(37, 99, 235, 0.24);
}
.new-chat-btn:hover {
  background: linear-gradient(135deg, #14c994, #2f70f0 54%, #8b5cf6);
  color: #fff;
}

/* Divider */
.sidebar-divider {
  height: 1px;
  background: #eef2f7;
  margin: 4px 12px;
}

/* Sections */
.section {
  position: relative;
  z-index: 1;
  padding: 4px 0;
}

.sidebar-spacer {
  flex: 1 1 auto;
  min-height: 12px;
}

.bottom-section {
  flex-shrink: 0;
}
.section-header,
.nav-item {
  display: flex;
  align-items: center;
  cursor: pointer;
}

.section-header {
  justify-content: space-between;
  padding: 8px 16px;
  font-size: 12px;
  color: var(--sidebar-text-secondary);
  text-transform: uppercase;
  letter-spacing: 0.5px;
}
.section-header:hover {
  color: var(--sidebar-text);
}
.section-title {
  font-weight: 500;
}
.annotation-title {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 20px;
  color: #64748b;
  font-size: 13px;
}
.nav-item {
  margin: 0 8px;
  padding: 9px 12px;
  border-radius: 8px;
  font-size: 13px;
  gap: 8px;
  color: #334155;
  border: 1px solid transparent;
  transition: background 0.15s, border-color 0.15s, color 0.15s, transform 0.15s;
}
.nav-item.sub-item {
  margin-left: 18px;
  padding-left: 14px;
}

.sub-nav-group {
  margin-top: 2px;
}

.expand-icon {
  margin-left: auto;
  color: #94a3b8;
  font-size: 13px;
  transition: transform 0.16s ease;
}

.expand-icon.open {
  transform: rotate(90deg);
}
.nav-item:hover {
  background: var(--sidebar-hover);
  border-color: #dbeafe;
  color: #0f172a;
}
.nav-item.active {
  background: var(--sidebar-active);
  border-color: #bfdbfe;
  color: #1d4ed8;
  box-shadow: inset 3px 0 0 #3b82f6;
}
.item-icon {
  font-size: 16px;
  flex-shrink: 0;
}

/* History */
.history-section {
  position: relative;
  z-index: 1;
  flex: 0 0 auto;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  max-height: 220px;
}
.history-section .section-header {
  flex-shrink: 0;
}
.conversation-list {
  flex: 0 1 auto;
  overflow-y: auto;
  padding: 0 8px;
}
.conversation-list::-webkit-scrollbar {
  width: 6px;
}
.conversation-list::-webkit-scrollbar-thumb {
  border-radius: 999px;
  background: #cbd5e1;
}
.history-item {
  display: flex;
  align-items: center;
  padding: 6px 12px;
  border-radius: 8px;
  cursor: pointer;
  font-size: 13px;
  gap: 6px;
  color: #334155;
  transition: background 0.15s, color 0.15s;
}
.history-item:hover {
  background: var(--sidebar-hover);
}
.history-item.active {
  background: var(--sidebar-active);
  color: #1d4ed8;
}
.history-icon {
  font-size: 14px;
  flex-shrink: 0;
  color: var(--sidebar-text-secondary);
}
.history-title {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.history-time {
  font-size: 11px;
  color: var(--sidebar-text-secondary);
  flex-shrink: 0;
}
.history-delete {
  color: var(--sidebar-text-secondary);
  opacity: 0;
  flex-shrink: 0;
}
.history-item:hover .history-delete {
  opacity: 1;
}
.history-empty {
  text-align: center;
  color: var(--sidebar-text-secondary);
  font-size: 12px;
  padding: 16px;
}

/* Footer */
.sidebar-footer {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: auto;
  padding: 10px 16px;
  border-top: 1px solid #eef2f7;
  background: #ffffff;
  flex-shrink: 0;
}
.user-info {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  font-size: 13px;
  color: var(--sidebar-text);
}
.user-meta {
  display: flex;
  flex-direction: column;
  min-width: 0;
  line-height: 1.25;
}
.user-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-weight: 500;
}
.user-role {
  color: var(--sidebar-text-secondary);
  font-size: 12px;
}
.settings-btn {
  color: var(--sidebar-text-secondary);
}

.dialog-empty {
  margin-top: 8px;
  color: #909399;
  font-size: 12px;
  line-height: 1.5;
}
</style>
