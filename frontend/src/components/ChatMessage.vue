<template>
  <div class="message" :class="message.role">
    <div class="message-avatar">
      <el-avatar :size="32" :icon="message.role === 'user' ? UserFilled : Service" />
    </div>
    <div class="message-body">
      <div class="message-role">{{ message.role === "user" ? "You" : "Assistant" }}</div>
      <div v-if="message.role === 'user'" class="message-content text-content">
        {{ message.content }}
      </div>
      <div v-else class="message-content markdown-content" v-html="renderedContent" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { UserFilled, Service } from "@element-plus/icons-vue";
import { Marked } from "marked";
import DOMPurify from "dompurify";

const marked = new Marked();

const props = defineProps<{
  message: {
    id: number;
    conversation_id: number;
    role: string;
    content: string;
    created_at: string;
  };
  streaming?: boolean;
}>();

const renderedContent = computed(() => {
  const raw = marked.parse(props.message.content) as string;
  return DOMPurify.sanitize(raw);
});
</script>

<style scoped>
.message {
  display: flex;
  margin-bottom: 20px;
}

.message.user {
  flex-direction: row-reverse;
}

.message-avatar {
  flex-shrink: 0;
  margin: 0 12px;
}

.message-body {
  max-width: 70%;
}

.message.user .message-body {
  text-align: right;
}

.message-role {
  font-size: 12px;
  color: #909399;
  margin-bottom: 4px;
}

.message-content {
  padding: 10px 16px;
  border-radius: 8px;
  line-height: 1.6;
  word-break: break-word;
}

.message.assistant .message-content {
  background-color: #f5f7fa;
  text-align: left;
}

.message.user .message-content {
  background-color: #409eff;
  color: #ffffff;
}

.text-content {
  white-space: pre-wrap;
}

.markdown-content {
  font-size: 14px;
}

.markdown-content :deep(p) {
  margin: 0 0 8px;
}

.markdown-content :deep(pre) {
  background-color: #e8eaed;
  padding: 12px;
  border-radius: 4px;
  overflow-x: auto;
}

.markdown-content :deep(code) {
  background-color: #e8eaed;
  padding: 2px 6px;
  border-radius: 2px;
  font-size: 13px;
}
</style>