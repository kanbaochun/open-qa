import { computed, ref } from "vue";
import { defineStore } from "pinia";
import * as authApi from "@/api/auth";
import type { AuthProfile, AuthUser, DataScope, MenuNode } from "@/api/auth";

const TOKEN_KEY = "token";
const USER_KEY = "openqa.auth.user";
const MENUS_KEY = "openqa.auth.menus";
const PERMISSIONS_KEY = "openqa.auth.permissions";
const DATA_SCOPE_KEY = "openqa.auth.dataScope";

export const useAuthStore = defineStore("auth", () => {
  const token = ref(localStorage.getItem(TOKEN_KEY) || "");
  const user = ref<AuthUser | null>(readStoredUser());
  const menus = ref<MenuNode[]>(readStored<MenuNode[]>(MENUS_KEY, []));
  const permissions = ref<string[]>(readStored<string[]>(PERMISSIONS_KEY, []));
  const dataScope = ref<DataScope>(readStored<DataScope>(DATA_SCOPE_KEY, { scopeType: "SELF", scopeConfig: {} }));
  const initialized = ref(false);

  const isAuthenticated = computed(() => Boolean(token.value && user.value));
  const isAdmin = computed(() => user.value?.role === "admin" || user.value?.isSuperAdmin);

  function readStoredUser(): AuthUser | null {
    return readStored<AuthUser | null>(USER_KEY, null);
  }

  function readStored<T>(key: string, fallback: T): T {
    try {
      const raw = localStorage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch {
      return fallback;
    }
  }

  function setSession(nextToken: string, profile: AuthProfile) {
    token.value = nextToken;
    user.value = profile.user;
    menus.value = profile.menus || [];
    permissions.value = profile.permissions || [];
    dataScope.value = profile.dataScope || { scopeType: "SELF", scopeConfig: {} };
    localStorage.setItem(TOKEN_KEY, nextToken);
    persistProfile();
  }

  function persistProfile() {
    localStorage.setItem(USER_KEY, JSON.stringify(user.value));
    localStorage.setItem(MENUS_KEY, JSON.stringify(menus.value));
    localStorage.setItem(PERMISSIONS_KEY, JSON.stringify(permissions.value));
    localStorage.setItem(DATA_SCOPE_KEY, JSON.stringify(dataScope.value));
  }

  function clearSession() {
    token.value = "";
    user.value = null;
    menus.value = [];
    permissions.value = [];
    dataScope.value = { scopeType: "SELF", scopeConfig: {} };
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
    localStorage.removeItem(MENUS_KEY);
    localStorage.removeItem(PERMISSIONS_KEY);
    localStorage.removeItem(DATA_SCOPE_KEY);
  }

  async function login(username: string, password: string) {
    const res = await authApi.login(username, password);
    setSession(res.access_token, res);
  }

  async function initialize() {
    if (initialized.value) return;
    if (!token.value) {
      initialized.value = true;
      return;
    }
    try {
      const profile = await authApi.getProfile();
      user.value = profile.user;
      menus.value = profile.menus || [];
      permissions.value = profile.permissions || [];
      dataScope.value = profile.dataScope || { scopeType: "SELF", scopeConfig: {} };
      persistProfile();
    } catch {
      clearSession();
    } finally {
      initialized.value = true;
    }
  }

  function logout() {
    clearSession();
  }

  function hasPermission(code: string) {
    return permissions.value.includes("*") || permissions.value.includes(code);
  }

  function hasRoute(path: string) {
    if (isAdmin.value) return true;
    const walk = (items: MenuNode[]): boolean =>
      items.some((item) => item.routePath === path || walk(item.children || []));
    return walk(menus.value);
  }

  return {
    token,
    user,
    menus,
    permissions,
    dataScope,
    initialized,
    isAuthenticated,
    isAdmin,
    hasPermission,
    hasRoute,
    login,
    initialize,
    logout,
    clearSession,
  };
});
