import { createRouter, createWebHistory, type RouteRecordRaw } from "vue-router";
import { useAuthStore } from "@/stores/auth";

const routes: RouteRecordRaw[] = [
  {
    path: "/",
    redirect: "/chat",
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
    path: "/skills",
    name: "skills",
    component: () => import("@/views/SkillView.vue"),
    meta: { requiresAdmin: true },
  },
  {
    path: "/llm-wiki",
    name: "llm-wiki",
    component: () => import("@/views/LlmWikiView.vue"),
    meta: { requiresAdmin: true },
  },
  {
    path: "/sensitive-words",
    name: "sensitive-words",
    component: () => import("@/views/SensitiveWordView.vue"),
    meta: { requiresAdmin: true },
  },
  {
    path: "/data",
    name: "data",
    component: () => import("@/views/DataView.vue"),
    meta: { requiresAdmin: true },
  },
  {
    path: "/quality-data",
    name: "quality-data",
    component: () => import("@/views/QualityDataView.vue"),
    meta: { requiresAdmin: true },
  },
  {
    path: "/service-records",
    name: "service-records",
    component: () => import("@/views/ServiceRecordView.vue"),
    meta: { requiresAdmin: true },
  },
  {
    path: "/annotations/auto",
    name: "auto-annotations",
    component: () => import("@/views/AnnotationView.vue"),
    props: { mode: "auto" },
    meta: { requiresAdmin: true },
  },
  {
    path: "/annotations/manual",
    name: "manual-annotations",
    component: () => import("@/views/AnnotationView.vue"),
    props: { mode: "manual" },
    meta: { requiresAdmin: true },
  },
  {
    path: "/robots",
    name: "robot-manage",
    component: () => import("@/views/ConsultPageManageView.vue"),
    meta: { requiresAdmin: true },
  },
  {
    path: "/consult-page",
    redirect: "/robots",
  },
  {
    path: "/knowledge",
    name: "knowledge",
    component: () => import("@/views/KnowledgeView.vue"),
    meta: { requiresAdmin: true },
  },
  {
    path: "/knowledge/:id",
    name: "knowledge-detail",
    component: () => import("@/views/KnowledgeDetailView.vue"),
    meta: { requiresAdmin: true },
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
    return { path: "/login", query: { redirect: to.fullPath } };
  }

  return true;
});

router.afterEach(() => {
  document.title = "智能问答后台管理";
  const favicon = document.querySelector<HTMLLinkElement>("link[rel~='icon']");
  if (favicon) {
    favicon.href = "/favicon.svg";
    favicon.type = "image/svg+xml";
  }
});

export default router;
