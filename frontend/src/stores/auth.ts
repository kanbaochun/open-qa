import { computed, ref } from "vue";
import { defineStore } from "pinia";
import * as authApi from "@/api/auth";
import type { AuthUser } from "@/api/auth";

const TOKEN_KEY = "token";
const USER_KEY = "openqa.auth.user";

export const useAuthStore = defineStore("auth", () => {
  const token = ref(localStorage.getItem(TOKEN_KEY) || "");
  const user = ref<AuthUser | null>(readStoredUser());
  const initialized = ref(false);

  const isAuthenticated = computed(() => Boolean(token.value && user.value));
  const isAdmin = computed(() => user.value?.role === "admin");

  function readStoredUser(): AuthUser | null {
    try {
      const raw = localStorage.getItem(USER_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  }

  function setSession(nextToken: string, nextUser: AuthUser) {
    token.value = nextToken;
    user.value = nextUser;
    localStorage.setItem(TOKEN_KEY, nextToken);
    localStorage.setItem(USER_KEY, JSON.stringify(nextUser));
  }

  function clearSession() {
    token.value = "";
    user.value = null;
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
  }

  async function login(username: string, password: string) {
    const res = await authApi.login(username, password);
    setSession(res.access_token, res.user);
  }

  async function initialize() {
    if (initialized.value) return;
    if (!token.value) {
      initialized.value = true;
      return;
    }
    try {
      user.value = await authApi.getMe();
      localStorage.setItem(USER_KEY, JSON.stringify(user.value));
    } catch {
      clearSession();
    } finally {
      initialized.value = true;
    }
  }

  function logout() {
    clearSession();
  }

  return {
    token,
    user,
    initialized,
    isAuthenticated,
    isAdmin,
    login,
    initialize,
    logout,
    clearSession,
  };
});
