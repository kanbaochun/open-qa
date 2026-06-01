<template>
  <div class="thinking-panel" v-if="hasThinking || hasToolCalls">
    <!-- 思考过程 -->
    <div class="panel-section" v-if="hasThinking">
      <div class="panel-header" @click="thinkingOpen = !thinkingOpen">
        <span class="panel-icon">💭</span>
        <span class="panel-title">
          思考过程
          <span v-if="streaming && !thinkingDone" class="panel-status streaming-dot">思考中...</span>
        </span>
        <span class="panel-arrow" :class="{ open: thinkingOpen }">▸</span>
      </div>
      <transition name="slide">
        <div v-show="thinkingOpen" class="panel-body thinking-body">
          <div class="thinking-text" v-html="renderedThinking" />
        </div>
      </transition>
    </div>

    <!-- 工具调用 -->
    <div class="panel-section" v-if="hasToolCalls">
      <div class="panel-header" @click="toolsOpen = !toolsOpen">
        <span class="panel-icon">🔍</span>
        <span class="panel-title">
          工具调用
          <span class="panel-count">({{ toolCalls?.length ?? 0 }}次)</span>
          <span v-if="streaming" class="panel-status streaming-dot">执行中...</span>
        </span>
        <span class="panel-arrow" :class="{ open: toolsOpen }">▸</span>
      </div>
      <transition name="slide">
        <div v-show="toolsOpen" class="panel-body tools-body">
          <div
            v-for="(tc, idx) in (toolCalls || [])"
            :key="idx"
            class="tool-call-item"
          >
            <div class="tool-call-header" @click="toggleToolDetail(idx)">
              <span class="tool-call-index">{{ idx + 1 }}.</span>
              <span class="tool-call-name">{{ tc.name }}</span>
              <span class="tool-call-arrow" :class="{ open: openToolDetails.has(idx) }">▸</span>
            </div>
            <transition name="slide">
              <div v-show="openToolDetails.has(idx)" class="tool-call-detail">
                <div class="tool-call-section">
                  <span class="tool-call-label">参数:</span>
                  <pre class="tool-call-args">{{ formatArgs(tc.args) }}</pre>
                </div>
                <div class="tool-call-section">
                  <span class="tool-call-label">结果:</span>
                  <div v-if="tc.content" class="tool-result-blocks">
                    <div
                      v-for="(block, blockIdx) in resultBlocks(tc.content)"
                      :key="blockIdx"
                      class="tool-result-block"
                    >
                      <div
                        class="tool-result-block-header"
                        @click="toggleResultBlock(idx, blockIdx)"
                      >
                        <div class="tool-result-title-meta">
                          <span
                            class="tool-result-arrow"
                            :class="{ open: isResultBlockOpen(idx, blockIdx) }"
                          >
                            ▸
                          </span>
                          <strong>#{{ blockIdx + 1 }}</strong>
                          <span>
                            {{ resultBlockDisplayTitle(block, idx, blockIdx) }}
                          </span>
                        </div>
                        <span class="tool-result-size">{{ block.content.length }} 字符</span>
                      </div>
                      <transition name="slide">
                        <div
                          v-show="isResultBlockOpen(idx, blockIdx)"
                          class="tool-result-markdown"
                          v-html="renderMarkdown(block.content)"
                        />
                      </transition>
                    </div>
                  </div>
                  <div v-else class="tool-result-empty">等待结果...</div>
                </div>
              </div>
            </transition>
          </div>
        </div>
      </transition>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from "vue";
import { Marked } from "marked";
import DOMPurify from "dompurify";
import type { ToolCallEvent } from "@/api/chat";

const marked = new Marked();

const props = defineProps<{
  thinking?: string;
  toolCalls?: ToolCallEvent[];
  streaming?: boolean;
}>();

const thinkingOpen = ref(false);
const toolsOpen = ref(false);
const openToolDetails = reactive(new Set<number>());
const openResultBlocks = reactive(new Set<string>());

const hasThinking = computed(() => !!props.thinking && props.thinking.trim().length > 0);
const hasToolCalls = computed(() => !!props.toolCalls && props.toolCalls.length > 0);
const thinkingDone = computed(() => !props.streaming);

// Auto-open during streaming, auto-close when done
watch(
  () => props.streaming,
  (streaming) => {
    if (streaming) {
      if (hasThinking.value) thinkingOpen.value = true;
      if (hasToolCalls.value) toolsOpen.value = true;
    } else {
      thinkingOpen.value = false;
      toolsOpen.value = false;
    }
  }
);

// Auto-open when new tool calls arrive during streaming
watch(
  () => props.toolCalls?.length,
  (len) => {
    if (props.streaming && len && len > 0) {
      toolsOpen.value = true;
    }
  }
);

const renderedThinking = computed(() => {
  if (!props.thinking) return "";
  return renderMarkdown(props.thinking);
});

interface ToolResultBlock {
  title: string;
  summary: string;
  content: string;
}

function formatArgs(args: Record<string, unknown>): string {
  try {
    return JSON.stringify(args, null, 2);
  } catch {
    return String(args);
  }
}

function renderMarkdown(content: string): string {
  const raw = marked.parse(stripMarkdownImages(content)) as string;
  return DOMPurify.sanitize(raw);
}

function stripMarkdownImages(content: string): string {
  return content.replace(/!\[[^\]]*]\([^)]+\)/g, "");
}

function normalizeResultItems(value: unknown): unknown[] | null {
  if (Array.isArray(value)) return value;
  if (value && typeof value === "object") {
    const obj = value as Record<string, unknown>;
    if (Array.isArray(obj.results)) return obj.results;
    if (Array.isArray(obj.data)) return obj.data;
  }
  return null;
}

function parseJsonResult(content: string): unknown[] | null {
  try {
    return normalizeResultItems(JSON.parse(content));
  } catch {
    return null;
  }
}

function extractChunkSummary(content: string): string {
  const match = content.match(/【切片摘要】\s*([\s\S]*?)(?=\n\s*【|$)/);
  return match?.[1]?.trim().replace(/\s+/g, " ") || "";
}

function resultBlocks(content: string): ToolResultBlock[] {
  const trimmed = content.trim();
  if (!trimmed) return [];

  const items = parseJsonResult(trimmed);
  if (items) {
    const blocks = items.map((item, index) => {
      if (item && typeof item === "object") {
        const obj = item as Record<string, unknown>;
        const chunk = obj.chunk ?? obj.content ?? obj.text;
        const fileName = typeof obj.fileName === "string" ? obj.fileName : "";
        const chunkId = obj.chunkId ?? obj.chunk_index ?? obj.id;
        const titleParts = [
          fileName,
          chunkId !== undefined && chunkId !== null ? `chunkId: ${String(chunkId)}` : "",
        ].filter(Boolean);
        return {
          title: titleParts.join(" · ") || `结果 ${index + 1}`,
          summary: typeof chunk === "string" ? extractChunkSummary(chunk) : "",
          content: typeof chunk === "string" ? chunk : JSON.stringify(obj, null, 2),
        };
      }
      const itemContent = typeof item === "string" ? item : JSON.stringify(item, null, 2);
      return {
        title: `结果 ${index + 1}`,
        summary: extractChunkSummary(itemContent),
        content: itemContent,
      };
    });
    return blocks.filter((block) => block.content.trim().length > 0);
  }

  return [{
    title: "工具返回结果",
    summary: extractChunkSummary(trimmed),
    content: trimmed,
  }];
}

function resultBlockKey(toolIdx: number, blockIdx: number): string {
  return `${toolIdx}:${blockIdx}`;
}

function isResultBlockOpen(toolIdx: number, blockIdx: number): boolean {
  return openResultBlocks.has(resultBlockKey(toolIdx, blockIdx));
}

function toggleResultBlock(toolIdx: number, blockIdx: number) {
  const key = resultBlockKey(toolIdx, blockIdx);
  if (openResultBlocks.has(key)) {
    openResultBlocks.delete(key);
    return;
  }
  openResultBlocks.add(key);
}

function resultBlockDisplayTitle(
  block: ToolResultBlock,
  toolIdx: number,
  blockIdx: number,
): string {
  if (!isResultBlockOpen(toolIdx, blockIdx) && block.summary) {
    return block.summary;
  }
  return block.title;
}

function toggleToolDetail(idx: number) {
  if (openToolDetails.has(idx)) {
    openToolDetails.delete(idx);
  } else {
    openToolDetails.add(idx);
  }
}
</script>

<style scoped>
.thinking-panel {
  margin-bottom: 8px;
  font-size: 13px;
}

.panel-section {
  margin-bottom: 4px;
  border: 1px solid #e8eaed;
  border-radius: 6px;
  overflow: hidden;
  background: #fafbfc;
}

.panel-header {
  display: flex;
  align-items: center;
  padding: 6px 12px;
  cursor: pointer;
  user-select: none;
  transition: background-color 0.15s;
}

.panel-header:hover {
  background-color: #f0f2f5;
}

.panel-icon {
  margin-right: 8px;
  font-size: 14px;
  flex-shrink: 0;
}

.panel-title {
  flex: 1;
  color: #606266;
  font-size: 13px;
  display: flex;
  align-items: center;
  gap: 6px;
}

.panel-count {
  color: #909399;
  font-size: 12px;
}

.panel-status {
  color: #409eff;
  font-size: 12px;
}

.streaming-dot::after {
  content: '';
  display: inline-block;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #409eff;
  margin-left: 4px;
  animation: pulse 1.2s ease-in-out infinite;
}

@keyframes pulse {
  0%, 100% { opacity: 0.3; }
  50% { opacity: 1; }
}

.panel-arrow {
  font-size: 12px;
  color: #909399;
  transition: transform 0.2s;
  flex-shrink: 0;
}

.panel-arrow.open {
  transform: rotate(90deg);
}

.panel-body {
  border-top: 1px solid #e8eaed;
  padding: 8px 12px;
}

/* Thinking body */
.thinking-body {
  background: #f9f9fb;
  max-height: 300px;
  overflow-y: auto;
}

.thinking-text {
  color: #606266;
  font-size: 13px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-word;
}

.thinking-text :deep(p) {
  margin: 0 0 6px;
}

.thinking-text :deep(code) {
  background: #e8eaed;
  padding: 1px 4px;
  border-radius: 2px;
  font-size: 12px;
}

.thinking-text :deep(pre) {
  background: #e8eaed;
  padding: 8px;
  border-radius: 4px;
  overflow-x: auto;
}

/* Tools body */
.tools-body {
  background: #f9f9fb;
  max-height: 400px;
  overflow-y: auto;
}

.tool-call-item {
  border-bottom: 1px solid #ebeef5;
}

.tool-call-item:last-child {
  border-bottom: none;
}

.tool-call-header {
  display: flex;
  align-items: center;
  padding: 6px 4px;
  cursor: pointer;
  border-radius: 4px;
  transition: background-color 0.15s;
}

.tool-call-header:hover {
  background-color: #eef1f6;
}

.tool-call-index {
  color: #909399;
  margin-right: 6px;
  font-size: 12px;
  flex-shrink: 0;
}

.tool-call-name {
  flex: 1;
  color: #303133;
  font-weight: 500;
  font-family: 'Menlo', 'Monaco', 'Courier New', monospace;
  font-size: 12px;
}

.tool-call-arrow {
  font-size: 10px;
  color: #909399;
  transition: transform 0.2s;
  flex-shrink: 0;
}

.tool-call-arrow.open {
  transform: rotate(90deg);
}

.tool-call-detail {
  padding: 4px 8px 8px 20px;
}

.tool-call-section {
  margin-bottom: 6px;
}

.tool-call-section:last-child {
  margin-bottom: 0;
}

.tool-call-label {
  display: block;
  font-size: 11px;
  color: #909399;
  margin-bottom: 2px;
  font-weight: 500;
}

.tool-call-args {
  margin: 0;
  padding: 6px 8px;
  background: #e8eaed;
  border-radius: 4px;
  font-size: 11px;
  line-height: 1.5;
  overflow-x: auto;
  white-space: pre-wrap;
  word-break: break-all;
  max-height: 150px;
  overflow-y: auto;
  color: #303133;
  font-family: 'Menlo', 'Monaco', 'Courier New', monospace;
}

.tool-result-empty {
  padding: 10px 12px;
  border: 1px dashed #dcdfe6;
  border-radius: 6px;
  background: #fff;
  color: #909399;
  font-size: 12px;
}

.tool-result-blocks {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.tool-result-block {
  overflow: hidden;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  background: #fff;
}

.tool-result-block-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-height: 42px;
  padding: 8px 12px;
  border-bottom: 1px solid #e5e7eb;
  background: #f9fafb;
  cursor: pointer;
  user-select: none;
  transition: background-color 0.15s;
}

.tool-result-block-header:hover {
  background: #f3f4f6;
}

.tool-result-title-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.tool-result-arrow {
  flex: 0 0 auto;
  color: #9ca3af;
  font-size: 10px;
  transition: transform 0.2s;
}

.tool-result-arrow.open {
  transform: rotate(90deg);
}

.tool-result-title-meta strong {
  flex: 0 0 auto;
  color: #1f2937;
  font-size: 13px;
  font-weight: 600;
}

.tool-result-title-meta span {
  overflow: hidden;
  color: #6b7280;
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tool-result-size {
  flex: 0 0 auto;
  color: #9ca3af;
  font-size: 12px;
}

.tool-result-markdown {
  max-height: 360px;
  padding: 14px;
  overflow: auto;
  background: #fcfcfd;
  color: #374151;
  font-size: 13px;
  line-height: 1.7;
  word-break: break-word;
}

.tool-result-markdown :deep(*) {
  max-width: 100%;
}

.tool-result-markdown :deep(p) {
  margin: 0 0 10px;
}

.tool-result-markdown :deep(p:last-child) {
  margin-bottom: 0;
}

.tool-result-markdown :deep(img) {
  display: block;
  max-width: 100%;
  height: auto;
  margin: 12px 0;
  border: 1px solid #e5e7eb;
  border-radius: 6px;
  background: #fff;
}

.tool-result-markdown :deep(table) {
  display: block;
  width: max-content;
  max-width: 100%;
  margin: 12px 0;
  overflow-x: auto;
  border-collapse: collapse;
  font-size: 13px;
}

.tool-result-markdown :deep(th),
.tool-result-markdown :deep(td) {
  border: 1px solid #dcdfe6;
  padding: 8px 10px;
  text-align: left;
  vertical-align: top;
}

.tool-result-markdown :deep(th) {
  background: #f5f7fa;
  color: #1f2937;
  font-weight: 600;
}

.tool-result-markdown :deep(pre) {
  margin: 12px 0;
  padding: 12px;
  overflow: auto;
  border-radius: 6px;
  background: #f3f4f6;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
  font-size: 13px;
  line-height: 1.6;
  white-space: pre-wrap;
}

.tool-result-markdown :deep(code) {
  border-radius: 3px;
  background: #eef0f3;
  padding: 2px 5px;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
  font-size: 13px;
}

.tool-result-markdown :deep(pre code) {
  padding: 0;
  background: transparent;
}

.tool-result-markdown :deep(ul),
.tool-result-markdown :deep(ol) {
  margin: 8px 0 10px;
  padding-left: 22px;
}

/* Slide transition */
.slide-enter-active,
.slide-leave-active {
  transition: all 0.2s ease;
  overflow: hidden;
}

.slide-enter-from,
.slide-leave-to {
  opacity: 0;
  max-height: 0;
  padding-top: 0;
  padding-bottom: 0;
}

.slide-enter-to,
.slide-leave-from {
  opacity: 1;
  max-height: 400px;
}
</style>
