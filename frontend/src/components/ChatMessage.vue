<template>
  <div class="message" :class="message.role">
    <div class="message-avatar">
      <el-avatar :size="32" :icon="message.role === 'user' ? UserFilled : Service" />
    </div>
    <div class="message-body">
      <div class="message-role">{{ message.role === "user" ? "You" : "Assistant" }}</div>

      <!-- Thinking & Tool Calls Panel (assistant only) -->
      <ThinkingPanel
        v-if="message.role === 'assistant' && (thinking || (toolCalls && toolCalls.length > 0))"
        :thinking="thinking"
        :tool-calls="toolCalls"
        :streaming="streaming"
        @open-result="$emit('openSource', $event)"
      />

      <div v-if="message.role === 'user'" class="message-content text-content">
        {{ message.content }}
      </div>
      <div v-else class="message-content markdown-content" v-preserve-images-html="renderedContent" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { UserFilled, Service } from "@element-plus/icons-vue";
import { Marked } from "marked";
import DOMPurify from "dompurify";
import ThinkingPanel from "./ThinkingPanel.vue";
import type { ToolCallEvent } from "@/api/chat";
import { preserveImagesHtml as vPreserveImagesHtml } from "@/directives/preserveImagesHtml";
import { normalizeMarkdownLinks } from "@/utils/markdownLinks";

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
  thinking?: string;
  toolCalls?: ToolCallEvent[];
}>();
defineEmits<{
  openSource: [source: { title: string; summary: string; content: string; sourceUrl?: string; confidenceText?: string }];
}>();

const renderedContent = computed(() => {
  const raw = marked.parse(normalizeMarkdownLinks(props.message.content)) as string;
  const wrapper = document.createElement("div");
  wrapper.innerHTML = DOMPurify.sanitize(raw);
  wrapper.querySelectorAll<HTMLAnchorElement>("a[href]").forEach((link) => normalizeRenderedLink(link));
  return wrapper.innerHTML;
});

function normalizeRenderedLink(link: HTMLAnchorElement) {
  const trailingPunctuation = "）)]}，。；、！？,.!?;:";
  let moved = "";
  while (link.textContent && trailingPunctuation.includes(link.textContent.slice(-1))) {
    moved = `${link.textContent.slice(-1)}${moved}`;
    link.textContent = link.textContent.slice(0, -1);
  }
  if (moved) {
    link.after(document.createTextNode(moved));
  }

  let href = link.getAttribute("href") || "";
  while (href) {
    let changed = false;
    for (const punctuation of trailingPunctuation) {
      const encoded = encodeURIComponent(punctuation);
      if (href.endsWith(encoded)) {
        href = href.slice(0, -encoded.length);
        changed = true;
        break;
      }
      if (href.endsWith(punctuation)) {
        href = href.slice(0, -punctuation.length);
        changed = true;
        break;
      }
    }
    if (!changed) break;
  }
  if (href) {
    link.setAttribute("href", href);
  }
}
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

.message.assistant .message-body {
  width: 80%;
  max-width: 80%;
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

.markdown-content :deep(table) {
  border-collapse: collapse;
  width: 100%;
  margin: 8px 0;
  font-size: 14px;
}

.markdown-content :deep(th),
.markdown-content :deep(td) {
  border: 1px solid #dcdfe6;
  padding: 8px 12px;
  text-align: left;
}

.markdown-content :deep(th) {
  background-color: #f5f7fa;
  font-weight: 600;
}

.markdown-content :deep(img) {
  display: block;
  max-width: 100%;
  min-height: 96px;
  height: auto;
  margin: 10px 0;
  border-radius: 6px;
  border: 1px solid #e4e7ed;
  background: #f3f4f6;
  object-fit: contain;
}

</style>
