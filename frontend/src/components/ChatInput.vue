<template>
  <div class="chat-input-wrapper">
    <div class="chat-input-container">
      <textarea
        ref="textareaRef"
        v-model="inputText"
        class="input-textarea"
        :disabled="disabled"
        :placeholder="isChatting ? '继续输入智能问答需求' : '输入问题，开始智能问答'"
        rows="1"
        @keydown.enter.exact="handleEnter"
        @input="autoResize"
      />
      <div class="input-toolbar">
        <div class="toolbar-left">
          <el-button class="tool-btn" :icon="Plus" text size="small" />
        </div>
        <el-button
          class="send-btn"
          :class="{ active: inputText.trim() && !disabled }"
          :disabled="!inputText.trim() || disabled"
          @click="handleSend"
        >
          <svg
            v-if="inputText.trim() && !disabled"
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="none"
          >
            <path
              d="M7 17L17 7M17 7H7m10 0v10"
              stroke="#fff"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
          </svg>
          <el-icon v-else><Promotion /></el-icon>
        </el-button>
      </div>
      <div class="input-disclaimer">
        {{ footerText }}
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, ref } from "vue";
import { Plus, Promotion } from "@element-plus/icons-vue";

const props = withDefaults(defineProps<{
  disabled?: boolean;
  knowledgeBaseNames?: string[];
}>(), {
  disabled: false,
  knowledgeBaseNames: () => [],
});

const emit = defineEmits<{
  send: [content: string];
}>();

const inputText = ref("");
const textareaRef = ref<HTMLTextAreaElement | null>(null);
const isChatting = ref(false);
const footerText = computed(() => {
  if (props.knowledgeBaseNames.length === 0) {
    return "未选择知识库，将直接与大模型对话";
  }
  return `当前知识库：${props.knowledgeBaseNames.join("、")}`;
});

function autoResize() {
  nextTick(() => {
    const el = textareaRef.value;
    if (el) {
      el.style.height = "auto";
      el.style.height = Math.min(el.scrollHeight, 160) + "px";
    }
  });
}

function handleEnter(event: KeyboardEvent) {
  // Enter confirms the current candidate while a Chinese IME is composing.
  if (event.isComposing || event.keyCode === 229) return;
  event.preventDefault();
  handleSend();
}

function handleSend() {
  const content = inputText.value.trim();
  if (!content) return;
  isChatting.value = true;
  emit("send", content);
  inputText.value = "";
  nextTick(() => autoResize());
}
</script>

<style scoped>
.chat-input-wrapper {
  flex-shrink: 0;
  padding: 0 20px 16px;
  background: transparent;
}

.chat-input-container {
  background: rgba(255, 255, 255, 0.82);
  border-radius: 16px;
  border: 1px solid rgba(59, 130, 246, 0.16);
  padding: 8px 12px 4px;
  transition: border-color 0.2s, background 0.2s;
  max-width: 800px;
  margin: 0 auto;
  box-shadow: 0 18px 48px rgba(15, 23, 42, 0.08);
  backdrop-filter: blur(12px);
}

.chat-input-container:focus-within {
  border-color: #22d3ee;
  background: #fff;
  box-shadow: 0 0 0 3px rgba(34, 211, 238, 0.12), 0 20px 56px rgba(37, 99, 235, 0.12);
}

.input-textarea {
  width: 100%;
  border: none;
  outline: none;
  resize: none;
  font-size: 15px;
  line-height: 1.5;
  font-family: inherit;
  color: #1a1a1a;
  background: transparent;
  padding: 4px 0;
  min-height: 28px;
  max-height: 160px;
}

.input-textarea::placeholder {
  color: #9ca3af;
}

.input-textarea:disabled {
  color: #909399;
}

.input-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-top: 4px;
}

.toolbar-left {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.tool-btn {
  color: #9ca3af;
  font-size: 16px;
  padding: 4px 6px;
}

.tool-btn:hover {
  color: #2563eb;
  background: rgba(34, 211, 238, 0.1);
}

.send-btn {
  flex-shrink: 0;
  width: 32px;
  height: 32px;
  min-width: 32px;
  padding: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 8px;
  border: none;
  background: #e0e1e5;
  color: #b0b3bd;
  transition: all 0.2s;
}

.send-btn.active {
  background: linear-gradient(135deg, #10b981, #2563eb 58%, #7c3aed);
  color: #fff;
}

.send-btn.active:hover {
  filter: brightness(1.06);
}

.send-btn:not(.active):hover {
  background: #d4d5d9;
}

.input-disclaimer {
  text-align: left;
  font-size: 11px;
  color: #c0c4cc;
  margin-top: 4px;
  padding-left: 2px;
  padding-bottom: 2px;
  pointer-events: none;
}
</style>
