import { defineStore } from "pinia";
import { ref } from "vue";

export const useAppStore = defineStore("app", () => {
  const sidebarCollapsed = ref(false);
  const currentMode = ref<"chat" | "rag">("chat");

  function toggleSidebar() {
    sidebarCollapsed.value = !sidebarCollapsed.value;
  }

  function setMode(mode: "chat" | "rag") {
    currentMode.value = mode;
  }

  return {
    sidebarCollapsed,
    currentMode,
    toggleSidebar,
    setMode,
  };
});
