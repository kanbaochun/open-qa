import { createRouter, createWebHistory, type RouteRecordRaw } from "vue-router";
import { useAuthStore } from "@/stores/auth";

const routes: RouteRecordRaw[] = [
  {
    path: "/",
    redirect: "/home",
  },
  {
    path: "/home",
    name: "home",
    component: () => import("@/views/AdminHomeView.vue"),
  },
  {
    path: "/login",
    name: "login",
    component: () => import("@/views/LoginView.vue"),
    meta: { public: true },
  },
  {
    path: "/chat",
    name: "chat",
    component: () => import("@/views/ChatView.vue"),
  },
  {
    path: "/consult/:robotId?",
    name: "consult",
    component: () => import("@/views/ConsultView.vue"),
    meta: { public: true },
  },
  {
    path: "/source-preview/:documentId?",
    name: "source-preview",
    component: () => import("@/views/SourcePreviewView.vue"),
    meta: { public: true },
  },
  {
    path: "/skills",
    name: "skills",
    component: () => import("@/views/SkillView.vue"),
    meta: { permission: "skill:list" },
  },
  {
    path: "/sensitive-words",
    name: "sensitive-words",
    component: () => import("@/views/SensitiveWordView.vue"),
    meta: { requiresAdmin: true, permission: "sensitive-word:list" },
  },
  {
    path: "/data",
    name: "data",
    component: () => import("@/views/DataView.vue"),
    meta: { requiresAdmin: true, permission: "data:view" },
  },
  {
    path: "/quality-data",
    redirect: { path: "/data", query: { tab: "quality-data" } },
  },
  {
    path: "/service-records",
    redirect: { path: "/data", query: { tab: "service-records" } },
  },
  {
    path: "/annotations/auto",
    name: "auto-annotations",
    component: () => import("@/views/AnnotationView.vue"),
    props: { mode: "auto" },
    meta: { requiresAdmin: true, permission: "annotation:auto" },
  },
  {
    path: "/annotations/manual",
    name: "manual-annotations",
    component: () => import("@/views/AnnotationView.vue"),
    props: { mode: "manual" },
    meta: { requiresAdmin: true, permission: "annotation:manual" },
  },
  {
    path: "/robots",
    name: "robot-manage",
    component: () => import("@/views/ConsultPageManageView.vue"),
    meta: { requiresAdmin: true, permission: "robot:config" },
  },
  {
    path: "/consult-page",
    redirect: "/robots",
  },
  {
    path: "/knowledge",
    name: "knowledge",
    component: () => import("@/views/KnowledgeView.vue"),
    meta: { requiresAdmin: true, permission: "knowledge:list" },
  },
  {
    path: "/knowledge/embedding-config",
    name: "knowledge-embedding-config",
    component: () => import("@/views/EmbeddingConfigView.vue"),
    meta: { requiresAdmin: true, permission: "knowledge:list" },
  },
  {
    path: "/knowledge/:id",
    name: "knowledge-detail",
    component: () => import("@/views/KnowledgeDetailView.vue"),
    meta: { requiresAdmin: true, permission: "knowledge:list" },
  },
  {
    path: "/accounts",
    name: "accounts",
    component: () => import("@/views/AccountManagementView.vue"),
    meta: { requiresAdmin: true, permission: "account:list" },
  },
  {
    path: "/permissions",
    name: "permissions",
    component: () => import("@/views/PermissionManagementView.vue"),
    meta: { requiresAdmin: true, requiresSuperAdmin: true },
  },
];

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
});

router.beforeEach(async (to) => {
  const authStore = useAuthStore();

  if (to.meta.public) {
    return true;
  }

  await authStore.initialize();

  if (!authStore.isAuthenticated) {
    return { path: "/login", query: { redirect: to.fullPath } };
  }

  if (to.meta.requiresAdmin && !authStore.isAdmin) {
    return "/home";
  }

  if (to.meta.requiresSuperAdmin && !authStore.user?.isSuperAdmin) {
    return "/home";
  }

  const permission = to.meta.permission;
  if (typeof permission === "string" && !authStore.hasPermission(permission)) {
    return "/home";
  }

  return true;
});

router.afterEach(() => {
  document.title = "智能问答后台管理";
  const favicon = document.querySelector<HTMLLinkElement>("link[rel~='icon']");
  if (favicon) {
    favicon.href = "/favicon.ico";
    favicon.type = "image/x-icon";
  }
});

export default router;
