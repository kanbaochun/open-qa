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
    path: "/consult",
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
    path: "/data",
    name: "data",
    component: () => import("@/views/DataView.vue"),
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
    path: "/consult-page",
    name: "consult-page-manage",
    component: () => import("@/views/ConsultPageManageView.vue"),
    meta: { requiresAdmin: true },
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

export default router;
