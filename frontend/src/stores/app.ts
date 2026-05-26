import { defineStore } from "pinia";
import { ref } from "vue";

export interface Skill {
  id: string;
  name: string;
  icon: string;
}

export interface KnowledgeBase {
  id: string;
  name: string;
  docCount: number;
}

export const useAppStore = defineStore("app", () => {
  const sidebarCollapsed = ref(false);
  const currentMode = ref<"chat" | "rag">("chat");
  const skillsExpanded = ref(true);
  const knowledgeExpanded = ref(true);

  const skills = ref<Skill[]>([
    { id: "biz-query", name: "业务数据问询", icon: "DataAnalysis" },
    { id: "policy-qa", name: "规章制度问答", icon: "Document" },
  ]);

  const knowledgeBases = ref<KnowledgeBase[]>([
    { id: "finance-policy", name: "财务制度知识库", docCount: 20 },
  ]);

  function toggleSidebar() {
    sidebarCollapsed.value = !sidebarCollapsed.value;
  }

  function setMode(mode: "chat" | "rag") {
    currentMode.value = mode;
  }

  function toggleSkills() {
    skillsExpanded.value = !skillsExpanded.value;
  }

  function toggleKnowledge() {
    knowledgeExpanded.value = !knowledgeExpanded.value;
  }

  return {
    sidebarCollapsed,
    currentMode,
    skillsExpanded,
    knowledgeExpanded,
    skills,
    knowledgeBases,
    toggleSidebar,
    setMode,
    toggleSkills,
    toggleKnowledge,
  };
});