<template>
  <div
    class="robot-consult-page"
    :class="{ 'sidebar-collapsed': sidebarCollapsed, 'robot-unavailable': robotUnavailable }"
  >
    <section v-if="robotUnavailable" class="consult-unavailable">
      <div class="unavailable-panel">
        <strong>{{ robotUnavailableTitle }}</strong>
        <p>{{ robotUnavailableText }}</p>
      </div>
    </section>
    <aside class="consult-sidebar">
      <div class="robot-brand">
        <div class="robot-logo">
          <img v-if="pageConfig.brand.logoUrl" :src="pageConfig.brand.logoUrl" alt="品牌 Logo" />
          <div v-else-if="!pageConfig.brand.logoText" class="robot-face"><span /></div>
          <span v-else class="logo-text">{{ pageConfig.brand.logoText }}</span>
        </div>
        <div class="robot-title">
          <strong>{{ pageConfig.brand.name }}</strong>
          <span>{{ pageConfig.brand.subtitle }}</span>
        </div>
        <button
          class="side-fold"
          type="button"
          :title="sidebarCollapsed ? '展开侧边栏' : '收起侧边栏'"
          @click="sidebarCollapsed = !sidebarCollapsed"
        >
          <el-icon><Fold /></el-icon>
        </button>
      </div>

      <button class="new-chat" type="button" @click="startNewConversation">
        <el-icon><ChatDotRound /></el-icon>
        <span>开启新对话</span>
      </button>

      <section v-if="hotQuestionsEnabled && sidebarHotQuestions.length" class="side-section hot-section">
        <div class="side-section-title">
          <span><el-icon><Search /></el-icon>热门问题</span>
          <button type="button" @click="rotateHotQuestions">换一批</button>
        </div>
        <button
          v-for="(question, index) in sidebarHotQuestions"
          :key="`${question.text}-${index}`"
          class="hot-question"
          type="button"
          :title="question.text"
          @click="sendQuestion(question.text)"
        >
          <span class="hot-index" :class="{ muted: index > 2 }">{{ index + 1 }}</span>
          <span class="hot-text">{{ question.text }}</span>
          <span v-if="question.recommended" class="recommend">荐</span>
        </button>
      </section>

      <section class="side-section history-section">
        <button class="history-title" type="button" @click="historyOpen = !historyOpen">
          <span><el-icon><Clock /></el-icon>历史对话</span>
          <el-icon :class="{ rotate: historyOpen }"><ArrowDown /></el-icon>
        </button>
        <div v-if="historyOpen" class="history-list">
          <div
            v-for="item in conversations"
            :key="item.id"
            class="history-item"
            :class="{ active: item.id === activeConversationId }"
          >
            <button class="history-item-title" type="button" @click="selectConversation(item.id)">
              {{ item.title }}
            </button>
            <button
              class="history-delete"
              type="button"
              title="删除对话"
              @click.stop="deleteConversation(item.id)"
            >
              <el-icon><Delete /></el-icon>
            </button>
          </div>
          <div v-if="!conversations.length" class="history-empty">暂无历史对话</div>
        </div>
      </section>
    </aside>

    <main class="consult-main">
      <header class="top-user">
        <div class="visitor-avatar">游</div>
        <span>游客</span>
      </header>

      <div ref="scrollRef" class="consult-scroll" @scroll="handleScroll">
        <section v-if="!messages.length && !streaming" class="home-view">
          <div class="welcome-panel">
            <div class="hero-row">
              <div class="hero-robot">
                <img v-if="pageConfig.welcome.imageUrl" :src="pageConfig.welcome.imageUrl" alt="欢迎语形象" />
                <template v-else>
                  <div class="robot-head"><span class="eye left" /><span class="eye right" /></div>
                  <div class="robot-body" />
                </template>
              </div>
              <div class="hero-copy">
                <span class="hero-kicker">{{ assistantDisplayName }}</span>
                <h1>{{ pageConfig.welcome.titlePrefix }}<span>{{ pageConfig.welcome.highlight }}</span></h1>
                <p>{{ pageConfig.welcome.description }}</p>
              </div>
            </div>

            <div class="home-cards">
              <section v-if="questionsEnabled && mainQuestions.length" class="content-card question-card">
                <div class="card-title">
                  <strong>常见问题</strong>
                  <button type="button" @click="rotateQuestions">换一批</button>
                </div>
                <button
                  v-for="(question, index) in mainQuestions"
                  :key="`${question}-${index}`"
                  class="main-question"
                  type="button"
                  @click="sendQuestion(question)"
                >
                  <span :class="{ muted: index > 2 }">{{ index + 1 }}</span>
                  <b>{{ question }}</b>
                </button>
              </section>

              <section v-if="toolsEnabled && visibleTools.length" class="content-card tools-card">
                <div class="card-title"><strong>快捷入口</strong></div>
                <div class="tool-grid">
                  <button
                    v-for="tool in visibleTools"
                    :key="tool.title"
                    class="tool-card"
                    :class="tool.tone"
                    type="button"
                    @click="handleToolClick(tool)"
                  >
                    <span class="tool-icon">
                      <img v-if="tool.iconUrl" :src="tool.iconUrl" :alt="tool.title" />
                      <svg v-else viewBox="0 0 24 24" aria-hidden="true">
                        <path :d="getToolIconPath(tool.iconName)" />
                      </svg>
                    </span>
                    <span>{{ tool.title }}</span>
                  </button>
                </div>
              </section>
            </div>
          </div>
        </section>

        <section v-else class="chat-view">
          <article
            v-for="message in messages"
            :key="message.id"
            class="message-row"
            :class="message.role"
          >
            <div class="message-wrap">
              <template v-if="message.role === 'assistant'">
                <div class="message-bubble markdown-body assistant-card">
                  <div class="assistant-status" :class="`stage-${getAssistantStage(message)}`">
                    <span class="status-orb" aria-hidden="true">
                      {{ getAssistantStage(message) === "completed" ? "✓" : "" }}
                    </span>
                    <span class="status-label">
                      {{ getAssistantStageLabel(message) }}
                    </span>
                  </div>
                  <div v-if="message.sources?.length" class="message-sources">
                    <button
                      class="message-sources-toggle"
                      type="button"
                      @click="toggleSources(message)"
                    >
                      <span>
                        检索资料
                        <em>{{ message.sources.length }} 条</em>
                      </span>
                      <el-icon :class="{ open: isSourcesOpen(message) }"><ArrowDown /></el-icon>
                    </button>
                    <div v-show="isSourcesOpen(message)" class="message-sources-list">
                      <article
                        v-for="(source, index) in message.sources"
                        :key="source.key"
                        class="source-reference"
                        :class="{ open: isSourceOpen(message, source, index) }"
                      >
                        <button
                          class="source-name"
                          type="button"
                          @click="toggleSource(message, source, index)"
                        >
                          <span>{{ index + 1 }}. {{ source.title }}</span>
                          <el-icon :class="{ open: isSourceOpen(message, source, index) }"><ArrowDown /></el-icon>
                        </button>
                        <div
                          v-if="isSourceOpen(message, source, index)"
                          class="source-markdown markdown-body"
                          v-html="renderMarkdown(source.content)"
                          @click="handleMarkdownClick"
                        />
                      </article>
                    </div>
                  </div>
                  <div
                    v-if="message.content"
                    class="assistant-answer"
                    v-preserve-images-html="renderMarkdown(message.content)"
                    @click="handleMarkdownClick"
                  >
                  </div>
                  <div v-if="!isStreamingAssistant(message)" class="assistant-actions">
                    <button
                      type="button"
                      class="assistant-action-btn"
                      :class="{ active: message.feedbackType === 'like' }"
                      @click="submitFeedback(message, 'like')"
                    >
                      <svg class="thumb-icon" viewBox="0 0 24 24" aria-hidden="true">
                        <path d="M7.4 10.2v9.1H4.7c-.9 0-1.6-.7-1.6-1.6v-5.9c0-.9.7-1.6 1.6-1.6h2.7Z" />
                        <path d="M9.2 19.3h7.2c1 0 1.8-.6 2.1-1.6l1.5-5.1c.4-1.3-.6-2.6-2-2.6h-4.3l.7-3.2c.2-.8-.2-1.6-.9-2l-.4-.2-4.7 5.5v8.2c.2.6.3 1 .8 1Z" />
                      </svg>
                      <span>点赞</span>
                    </button>
                    <button
                      type="button"
                      class="assistant-action-btn"
                      :class="{ active: message.feedbackType === 'dislike' }"
                      @click="submitFeedback(message, 'dislike')"
                    >
                      <svg class="thumb-icon thumb-down" viewBox="0 0 24 24" aria-hidden="true">
                        <path d="M7.4 10.2v9.1H4.7c-.9 0-1.6-.7-1.6-1.6v-5.9c0-.9.7-1.6 1.6-1.6h2.7Z" />
                        <path d="M9.2 19.3h7.2c1 0 1.8-.6 2.1-1.6l1.5-5.1c.4-1.3-.6-2.6-2-2.6h-4.3l.7-3.2c.2-.8-.2-1.6-.9-2l-.4-.2-4.7 5.5v8.2c.2.6.3 1 .8 1Z" />
                      </svg>
                      <span>点踩</span>
                    </button>
                    <button type="button" class="assistant-action-btn" @click="copyAnswer(message)">
                      <el-icon><CopyDocument /></el-icon>
                      <span>复制</span>
                    </button>
                  </div>
                </div>
              </template>
              <div v-else class="message-bubble user-bubble">
                <div v-if="message.images?.length" class="user-message-images">
                  <img
                    v-for="(image, index) in message.images"
                    :key="`${message.messageId}-image-${index}`"
                    :src="image.data_url"
                    :alt="image.name || `图片 ${index + 1}`"
                  />
                </div>
                <div v-if="message.content" class="user-message-text">{{ message.content }}</div>
              </div>
            </div>
          </article>
        </section>
      </div>

      <footer class="consult-composer">
        <div
          class="input-box"
          :class="{
            'with-images': pendingImages.length > 0,
            'image-enabled': supportsImageInput,
            'voice-enabled': voiceInputVisible,
          }"
        >
          <div v-if="pendingImages.length" class="composer-image-list">
            <div v-for="(image, index) in pendingImages" :key="image.id" class="composer-image-item">
              <img :src="image.data_url" :alt="image.name || `图片 ${index + 1}`" />
              <button type="button" title="移除图片" @click="removePendingImage(image.id)">
                <el-icon><Close /></el-icon>
              </button>
            </div>
          </div>
          <textarea
            ref="composerInputRef"
            v-model="inputValue"
            :placeholder="activePlaceholder"
            @keydown.enter.exact="handleComposerEnter"
            @paste="handleInputPaste"
          />
          <input
            ref="imageInputRef"
            type="file"
            accept="image/png,image/jpeg,image/jpg,image/webp,image/gif"
            multiple
            hidden
            @change="handleImageFileChange"
          />
          <button
            v-if="supportsImageInput"
            class="image-button"
            type="button"
            title="添加图片"
            :disabled="pendingImages.length >= MAX_IMAGE_COUNT"
            @click="imageInputRef?.click()"
          >
            <el-icon><Picture /></el-icon>
          </button>
          <button
            v-if="voiceInputVisible"
            class="voice-button"
            :class="{ listening: voiceListening }"
            type="button"
            :title="voiceListening ? '停止语音输入' : '语音输入'"
            @click="toggleVoiceInput"
          >
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path d="M12 14.7c1.9 0 3.4-1.5 3.4-3.4V6.4C15.4 4.5 13.9 3 12 3S8.6 4.5 8.6 6.4v4.9c0 1.9 1.5 3.4 3.4 3.4Z" />
              <path d="M6.2 10.8c0 3.2 2.6 5.8 5.8 5.8s5.8-2.6 5.8-5.8" />
              <path d="M12 16.6V21" />
              <path d="M8.8 21h6.4" />
            </svg>
          </button>
          <button
            v-if="streaming"
            class="send-button stop-button"
            type="button"
            @click="stopGenerating"
          >
            <span class="stop-icon" />
          </button>
          <button v-else class="send-button" type="button" :disabled="!canSendMessage" @click="handleSend">
            <el-icon><Promotion /></el-icon>
          </button>
        </div>
        <div v-if="errorText" class="error-text">{{ errorText }}</div>
        <div class="ai-footer">{{ pageConfig.footerText }}</div>
      </footer>
    </main>

    <el-dialog
      v-model="imagePreviewVisible"
      :title="imagePreviewAlt || '图片预览'"
      class="consult-image-preview-dialog"
      append-to-body
      width="min(92vw, 1040px)"
    >
      <div class="consult-image-preview-stage">
        <img v-if="imagePreviewUrl" :src="imagePreviewUrl" :alt="imagePreviewAlt || '图片预览'" />
      </div>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { Marked } from "marked";
import DOMPurify from "dompurify";
import {
  ArrowDown,
  ChatDotRound,
  Clock,
  Close,
  CopyDocument,
  Delete,
  Fold,
  Picture,
  Promotion,
  Search,
} from "@element-plus/icons-vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { streamPublicChat, type ChatHistoryMessage, type ChatImageInput } from "@/api/chat";
import {
  ApiRequestError,
  defaultConsultPageConfig,
  defaultToolIconName,
  defaultToolIconOptions,
  getConsultHotQuestions,
  getConsultPageConfig,
  type ConsultPageConfig,
  type ConsultHotQuestionConfig,
  type ConsultToolConfig,
} from "@/api/consultPage";
import { getKnowledgeImagePreviewUrl } from "@/api/knowledge";
import { submitQualityFeedback, type QualityFeedbackType } from "@/api/quality";
import { copyText } from "@/utils/clipboard";
import { normalizeMarkdownLinks } from "@/utils/markdownLinks";
import { preserveImagesHtml as vPreserveImagesHtml } from "@/directives/preserveImagesHtml";
import "@/styles/consult.css";

type ConsultMessage = {
  id: number;
  messageId: string;
  role: "user" | "assistant";
  content: string;
  images?: ChatImageInput[];
  sources?: SourceLink[];
  feedbackType?: QualityFeedbackType;
};

type PendingImage = ChatImageInput & {
  id: string;
  size: number;
};

type SourceLink = {
  key: string;
  title: string;
  content: string;
};

type Conversation = {
  id: number;
  serviceId: string;
  title: string;
  messages: ConsultMessage[];
  updatedAt: string;
};

const STORAGE_KEY = "openqa.consult.conversations";
const GUEST_ID_KEY = "openqa.consult.guestId";
const DEFAULT_DOCUMENT_TITLE = "智能问答后台管理";
const DEFAULT_FAVICON_HREF = "/favicon.svg";
const MAX_STORED_CONVERSATIONS = 20;
const MAX_STORED_MESSAGES_PER_CONVERSATION = 40;
const MAX_STORED_MESSAGE_CONTENT_LENGTH = 20000;
const MAX_STORED_SOURCE_CONTENT_LENGTH = 2000;
const MAX_IMAGE_COUNT = 5;
const MAX_IMAGE_SIZE = 8 * 1024 * 1024;
const SUPPORTED_IMAGE_TYPES = new Set(["image/png", "image/jpeg", "image/jpg", "image/webp", "image/gif"]);
const marked = new Marked();
marked.setOptions({
  gfm: true,
  breaks: true,
});
const route = useRoute();

const scrollRef = ref<HTMLElement | null>(null);
const imageInputRef = ref<HTMLInputElement | null>(null);
const composerInputRef = ref<HTMLTextAreaElement | null>(null);
const inputValue = ref("");
const pendingImages = ref<PendingImage[]>([]);
const streaming = ref(false);
const streamingContent = ref("");
const streamingThinking = ref("");
const streamingSources = ref<SourceLink[]>([]);
const voiceListening = ref(false);
const voiceSupported = ref(false);
const voiceBaseText = ref("");
const voiceRecognition = ref<SpeechRecognitionLike | null>(null);
const activeAbortController = ref<AbortController | null>(null);
const activeAssistantMessageId = ref("");
const stopRequested = ref(false);
const openedSourceMessages = ref(new Set<string>());
const openedSourceKeys = ref<Record<string, string>>({});
const errorText = ref("");
const imagePreviewVisible = ref(false);
const imagePreviewUrl = ref("");
const imagePreviewAlt = ref("");
const questionPage = ref(0);
const hotQuestionPage = ref(0);
const heatQuestions = ref<ConsultHotQuestionConfig[]>([]);
const robotUnavailable = ref(false);
const robotUnavailableTitle = ref("机器人暂不可用");
const robotUnavailableText = ref("当前机器人已停用或不存在，请联系管理员处理。");
const historyOpen = ref(true);
const sidebarCollapsed = ref(false);
const activeMode = ref("platform");
const activeConversationId = ref<number | null>(null);
const shouldStickToBottom = ref(true);
const conversations = ref<Conversation[]>([]);
const messages = ref<ConsultMessage[]>([]);
const pageConfig = ref<ConsultPageConfig>(cloneConfig(defaultConsultPageConfig));
const currentUser = getCurrentUserContext();
let mermaidRenderTimer: number | null = null;
type MermaidRuntime = {
  initialize: (options: Record<string, unknown>) => void;
  run: (options: { nodes: HTMLElement[] }) => Promise<void>;
};
let mermaidRuntime: MermaidRuntime | null = null;
type AnswerStage = "retrieving" | "thinking" | "generating" | "completed";
type SpeechRecognitionResultLike = {
  isFinal: boolean;
  0?: { transcript?: string };
};

type SpeechRecognitionEventLike = {
  resultIndex: number;
  results: {
    length: number;
    [index: number]: SpeechRecognitionResultLike;
  };
};

type SpeechRecognitionLike = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: { error?: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
};

type SpeechRecognitionConstructor = new () => SpeechRecognitionLike;

const modes = computed(() => {
  return Array.isArray(pageConfig.value.modes) ? pageConfig.value.modes : defaultConsultPageConfig.modes;
});

const questions = computed(() => {
  return Array.isArray(pageConfig.value.questions) ? pageConfig.value.questions : defaultConsultPageConfig.questions;
});

const hotQuestions = computed(() => {
  const items = Array.isArray(pageConfig.value.hotQuestions)
    ? pageConfig.value.hotQuestions
    : questions.value;
  const configuredItems = normalizeHotQuestions(items);
  if (pageConfig.value.hotQuestionsAutoRecommend === true) {
    return mergeHeatRecommendedQuestions(configuredItems, heatQuestions.value);
  }
  return configuredItems;
});

const hotQuestionsEnabled = computed(() => pageConfig.value.hotQuestionsEnabled !== false);

const questionsEnabled = computed(() => pageConfig.value.questionsEnabled !== false);

const visibleTools = computed(() => {
  return Array.isArray(pageConfig.value.tools) ? pageConfig.value.tools : defaultConsultPageConfig.tools;
});

const toolsEnabled = computed(() => pageConfig.value.toolsEnabled !== false);

const supportsImageInput = computed(() => Boolean(pageConfig.value.modelConfig?.multimodal?.model?.trim()));

const voiceInputVisible = computed(() => pageConfig.value.voiceInputEnabled !== false);

const canSendMessage = computed(() => {
  return !robotUnavailable.value && !streaming.value && Boolean(inputValue.value.trim() || pendingImages.value.length);
});

const assistantDisplayName = computed(() => {
  return pageConfig.value.brand.assistantName || pageConfig.value.brand.name || defaultConsultPageConfig.brand.assistantName;
});

const activePlaceholder = computed(() => {
  const robotPlaceholder = pageConfig.value.inputPlaceholder?.trim();
  if (robotPlaceholder) return robotPlaceholder;
  return modes.value.find((mode) => mode.value === activeMode.value)?.placeholder || modes.value[0]?.placeholder || "";
});

const sidebarHotQuestions = computed(() => {
  const items = hotQuestions.value;
  if (!items.length) return [];
  const start = (hotQuestionPage.value * 5) % items.length;
  return [...items, ...items].slice(start, start + Math.min(8, items.length));
});

const mainQuestions = computed(() => {
  const items = questions.value;
  if (!items.length) return [];
  const start = (questionPage.value * 5) % items.length;
  return [...items, ...items].slice(start, start + Math.min(5, items.length));
});

function normalizeHotQuestions(items: Array<ConsultHotQuestionConfig | string>) {
  return items
    .map((item) => {
      if (typeof item === "string") {
        return { text: item.trim(), recommended: false };
      }
      return {
        text: String(item?.text || "").trim(),
        recommended: item?.recommended === true,
      };
    })
    .filter((item) => item.text)
    .slice(0, 48);
}

function mergeHeatRecommendedQuestions(
  configuredItems: ConsultHotQuestionConfig[],
  metricItems: ConsultHotQuestionConfig[],
) {
  const seen = new Set<string>();
  const result: ConsultHotQuestionConfig[] = [];

  [...configuredItems.filter((item) => item.recommended), ...metricItems].forEach((item) => {
    const text = item.text.trim();
    if (!text || seen.has(text)) return;
    seen.add(text);
    result.push(item);
  });

  return result.slice(0, 48);
}

onMounted(() => {
  voiceSupported.value = Boolean(getSpeechRecognitionConstructor());
  loadConversations();
  loadPageConfig();
  scheduleMermaidRender();
});

function cloneConfig<T>(config: T): T {
  return JSON.parse(JSON.stringify(config));
}

onUnmounted(() => {
  stopVoiceInput();
  activeAbortController.value?.abort();
  if (mermaidRenderTimer) {
    window.clearTimeout(mermaidRenderTimer);
    mermaidRenderTimer = null;
  }
  setBrowserBrand(DEFAULT_DOCUMENT_TITLE, DEFAULT_FAVICON_HREF);
});

watch(
  () => route.fullPath,
  () => {
    loadPageConfig();
  },
);

function getRouteRobotId() {
  const paramRobotId = route.params.robotId;
  const pathRobotId = Array.isArray(paramRobotId) ? paramRobotId[0] : paramRobotId;
  const queryRobotId = route.query.robotId;
  const searchRobotId = Array.isArray(queryRobotId) ? queryRobotId[0] : queryRobotId;
  return (pathRobotId || searchRobotId || "").trim();
}

async function loadPageConfig() {
  const robotId = getRouteRobotId();
  robotUnavailable.value = false;
  try {
    pageConfig.value = await getConsultPageConfig(robotId);
    if (!pageConfig.value.modes.some((mode) => mode.value === activeMode.value)) {
      activeMode.value = pageConfig.value.modes[0]?.value || "platform";
    }
  } catch (error) {
    pageConfig.value = cloneConfig(defaultConsultPageConfig);
    robotUnavailable.value = true;
    if (error instanceof ApiRequestError && error.status === 404) {
      robotUnavailableTitle.value = "机器人不存在";
      robotUnavailableText.value = error.message || "访问的机器人不存在，请确认链接是否正确。";
    } else if (error instanceof ApiRequestError && error.status === 403) {
      robotUnavailableTitle.value = "机器人已停用";
      robotUnavailableText.value = error.message || "当前机器人已停用，请联系管理员启用后再访问。";
    } else {
      robotUnavailableTitle.value = "机器人暂不可用";
      robotUnavailableText.value = "机器人配置加载失败，请稍后重试或联系管理员。";
    }
    messages.value = [];
    inputValue.value = "";
    pendingImages.value = [];
    streaming.value = false;
    activeAbortController.value?.abort();
    activeAbortController.value = null;
  }
  if (robotUnavailable.value) {
    stopVoiceInput();
    setBrowserBrand(robotUnavailableTitle.value, DEFAULT_FAVICON_HREF);
    return;
  }
  if (!supportsImageInput.value) {
    pendingImages.value = [];
  }
  if (pageConfig.value.voiceInputEnabled === false) {
    stopVoiceInput();
  }
  await loadHeatQuestions(robotId || pageConfig.value.id);
  applyRobotBrowserBrand(pageConfig.value);
}

async function loadHeatQuestions(robotId: string) {
  if (pageConfig.value.hotQuestionsAutoRecommend !== true) {
    heatQuestions.value = [];
    return;
  }
  try {
    const items = await getConsultHotQuestions(robotId, 48);
    heatQuestions.value = items
      .map((item) => ({ text: item.question.trim(), recommended: false }))
      .filter((item) => item.text);
  } catch {
    heatQuestions.value = [];
  }
}

function applyRobotBrowserBrand(config: ConsultPageConfig) {
  const title =
    config.name?.trim() ||
    config.brand.name?.trim() ||
    config.brand.assistantName?.trim() ||
    defaultConsultPageConfig.name;
  setBrowserBrand(title, config.brand.logoUrl?.trim() || DEFAULT_FAVICON_HREF);
}

function setBrowserBrand(title: string, faviconHref: string) {
  document.title = title || DEFAULT_DOCUMENT_TITLE;
  let favicon = document.querySelector<HTMLLinkElement>("link[rel~='icon']");
  if (!favicon) {
    favicon = document.createElement("link");
    favicon.rel = "icon";
    document.head.appendChild(favicon);
  }
  favicon.href = faviconHref || DEFAULT_FAVICON_HREF;
  if (favicon.href.endsWith(".svg")) {
    favicon.type = "image/svg+xml";
  } else {
    favicon.removeAttribute("type");
  }
}

function loadConversations() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    const items = raw ? JSON.parse(raw) : [];
    conversations.value = Array.isArray(items)
      ? items.map((item) => ({
        ...item,
        serviceId: item.serviceId || createServiceId(),
        messages: Array.isArray(item.messages)
          ? item.messages.map((message: ConsultMessage) => ({
            ...message,
            messageId: message.messageId || createMessageId(message.role),
            images: Array.isArray(message.images) ? message.images.slice(0, MAX_IMAGE_COUNT) : [],
            sources: Array.isArray(message.sources) ? message.sources : [],
            feedbackType: message.feedbackType,
          }))
          : [],
      }))
      : [];
  } catch {
    conversations.value = [];
  }
}

function saveConversations() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(toStoredConversations(conversations.value)));
  } catch (error) {
    console.warn("Failed to save consult conversations", error);
    try {
      const compact = toStoredConversations(conversations.value, true);
      localStorage.setItem(STORAGE_KEY, JSON.stringify(compact));
    } catch (retryError) {
      console.warn("Failed to save compact consult conversations", retryError);
    }
  }
}

function toStoredConversations(items: Conversation[], compact = false): Conversation[] {
  const maxConversations = compact ? 5 : MAX_STORED_CONVERSATIONS;
  const maxMessages = compact ? 12 : MAX_STORED_MESSAGES_PER_CONVERSATION;
  const maxContentLength = compact ? 4000 : MAX_STORED_MESSAGE_CONTENT_LENGTH;
  const maxSourceContentLength = compact ? 500 : MAX_STORED_SOURCE_CONTENT_LENGTH;

  return items.slice(0, maxConversations).map((item) => ({
    ...item,
    messages: item.messages.slice(-maxMessages).map((message) => ({
      ...message,
      content: truncateText(message.content, maxContentLength),
      images: [],
      sources: Array.isArray(message.sources)
        ? message.sources.slice(0, 10).map((source) => ({
          ...source,
          content: truncateText(source.content, maxSourceContentLength),
        }))
        : [],
    })),
  }));
}

function truncateText(text: string, maxLength: number) {
  if (!text || text.length <= maxLength) return text || "";
  return `${text.slice(0, maxLength)}\n\n...`;
}

function syncConversation() {
  if (activeConversationId.value === null) return;
  const target = conversations.value.find((item) => item.id === activeConversationId.value);
  if (!target) return;
  target.messages = [...messages.value];
  target.updatedAt = new Date().toISOString();
  saveConversations();
}

function ensureConversation(title: string) {
  if (activeConversationId.value !== null) return;
  const now = new Date().toISOString();
  const next: Conversation = {
    id: Date.now(),
    serviceId: createServiceId(),
    title: title.length > 18 ? `${title.slice(0, 18)}...` : title,
    messages: [],
    updatedAt: now,
  };
  conversations.value.unshift(next);
  activeConversationId.value = next.id;
  saveConversations();
}

function startNewConversation() {
  activeConversationId.value = null;
  messages.value = [];
  streamingContent.value = "";
  streamingThinking.value = "";
  streamingSources.value = [];
  activeAbortController.value?.abort();
  activeAbortController.value = null;
  activeAssistantMessageId.value = "";
  stopRequested.value = false;
  resetSourceOpenState();
  errorText.value = "";
  inputValue.value = "";
  pendingImages.value = [];
  if (imageInputRef.value) imageInputRef.value.value = "";
  focusComposerInput();
}

async function focusComposerInput() {
  await nextTick();
  composerInputRef.value?.focus();
}

function selectConversation(id: number) {
  const target = conversations.value.find((item) => item.id === id);
  if (!target) return;
  activeConversationId.value = id;
  messages.value = [...target.messages];
  errorText.value = "";
  streamingContent.value = "";
  streamingThinking.value = "";
  streamingSources.value = [];
  activeAbortController.value?.abort();
  activeAbortController.value = null;
  activeAssistantMessageId.value = "";
  stopRequested.value = false;
  resetSourceOpenState();
  shouldStickToBottom.value = false;
  scheduleMermaidRender();
}

async function deleteConversation(id: number) {
  const target = conversations.value.find((item) => item.id === id);
  if (!target) return;

  try {
    await ElMessageBox.confirm(`确定删除“${target.title || "未命名对话"}”吗？`, "删除历史对话", {
      type: "warning",
      confirmButtonText: "删除",
      cancelButtonText: "取消",
    });
  } catch {
    return;
  }

  const deletingActive = activeConversationId.value === id;
  conversations.value = conversations.value.filter((item) => item.id !== id);
  saveConversations();

  if (!deletingActive) {
    ElMessage.success("已删除历史对话");
    return;
  }

  activeAbortController.value?.abort();
  const nextConversation = conversations.value[0];
  if (nextConversation) {
    selectConversation(nextConversation.id);
  } else {
    startNewConversation();
  }
  ElMessage.success("已删除历史对话");
}

function rotateQuestions() {
  questionPage.value += 1;
}

function rotateHotQuestions() {
  hotQuestionPage.value += 1;
}

function getSpeechRecognitionConstructor(): SpeechRecognitionConstructor | null {
  const speechWindow = window as Window & {
    SpeechRecognition?: SpeechRecognitionConstructor;
    webkitSpeechRecognition?: SpeechRecognitionConstructor;
  };
  return speechWindow.SpeechRecognition || speechWindow.webkitSpeechRecognition || null;
}

function toggleVoiceInput() {
  if (voiceListening.value) {
    stopVoiceInput();
  } else {
    startVoiceInput();
  }
}

function startVoiceInput() {
  const Recognition = getSpeechRecognitionConstructor();
  if (!Recognition) {
    ElMessage.warning("当前浏览器暂不支持语音输入");
    return;
  }

  stopVoiceInput();
  const recognition = new Recognition();
  voiceBaseText.value = inputValue.value.trim();
  recognition.lang = "zh-CN";
  recognition.continuous = true;
  recognition.interimResults = true;
  recognition.onresult = (event) => {
    if (voiceRecognition.value !== recognition) return;

    let finalText = "";
    let interimText = "";
    for (let i = 0; i < event.results.length; i += 1) {
      const result = event.results[i];
      const transcript = result?.[0]?.transcript || "";
      if (result?.isFinal) {
        finalText += transcript;
      } else if (i >= event.resultIndex) {
        interimText += transcript;
      }
    }
    inputValue.value = [voiceBaseText.value, finalText, interimText]
      .filter((item) => item.trim())
      .join(voiceBaseText.value ? "\n" : "");
  };
  recognition.onerror = (event) => {
    if (voiceRecognition.value !== recognition) return;

    voiceListening.value = false;
    voiceRecognition.value = null;
    voiceBaseText.value = "";
    if (event.error === "not-allowed" || event.error === "service-not-allowed") {
      ElMessage.warning("请允许浏览器使用麦克风后再试");
    } else if (event.error !== "aborted" && event.error !== "no-speech") {
      ElMessage.warning("语音输入暂时不可用");
    }
  };
  recognition.onend = () => {
    if (voiceRecognition.value !== recognition) return;

    voiceListening.value = false;
    voiceRecognition.value = null;
    voiceBaseText.value = "";
  };

  try {
    voiceRecognition.value = recognition;
    recognition.start();
    voiceListening.value = true;
  } catch {
    voiceRecognition.value = null;
    voiceListening.value = false;
    ElMessage.warning("语音输入启动失败");
  }
}

function stopVoiceInput() {
  if (!voiceRecognition.value) {
    voiceListening.value = false;
    return;
  }
  const recognition = voiceRecognition.value;
  voiceRecognition.value = null;
  voiceListening.value = false;
  voiceBaseText.value = "";
  try {
    recognition.stop();
  } catch {
    // ignore browser recognition state races
  }
}

async function sendQuestion(question: string) {
  if (robotUnavailable.value) return;
  inputValue.value = question;
  await handleSend();
}

async function handleInputPaste(event: ClipboardEvent) {
  const files = Array.from(event.clipboardData?.files || []).filter((file) => file.type.startsWith("image/"));
  if (!files.length) return;
  if (!supportsImageInput.value) {
    event.preventDefault();
    ElMessage.warning("当前机器人未配置多模态模型，不能发送图片");
    return;
  }
  event.preventDefault();
  await addImageFiles(files);
}

async function handleImageFileChange(event: Event) {
  const input = event.target as HTMLInputElement;
  const files = Array.from(input.files || []);
  input.value = "";
  await addImageFiles(files);
}

async function addImageFiles(files: File[]) {
  if (!supportsImageInput.value) {
    ElMessage.warning("当前机器人未配置多模态模型，不能发送图片");
    return;
  }

  const remain = MAX_IMAGE_COUNT - pendingImages.value.length;
  if (remain <= 0) {
    ElMessage.warning(`最多只能添加 ${MAX_IMAGE_COUNT} 张图片`);
    return;
  }

  const accepted: File[] = [];
  for (const file of files) {
    if (!SUPPORTED_IMAGE_TYPES.has(file.type)) {
      ElMessage.warning("仅支持 png、jpg、jpeg、webp、gif 图片");
      continue;
    }
    if (file.size > MAX_IMAGE_SIZE) {
      ElMessage.warning("单张图片不能超过 8MB");
      continue;
    }
    accepted.push(file);
  }

  const selected = accepted.slice(0, remain);
  if (accepted.length > remain) {
    ElMessage.warning(`最多只能添加 ${MAX_IMAGE_COUNT} 张图片`);
  }
  const images = await Promise.all(selected.map(readImageAsDataUrl));
  pendingImages.value = [...pendingImages.value, ...images];
}

function readImageAsDataUrl(file: File): Promise<PendingImage> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      resolve({
        id: `img_${crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}_${Math.random()}`}`,
        data_url: String(reader.result || ""),
        name: file.name,
        size: file.size,
      });
    };
    reader.onerror = () => reject(reader.error || new Error("图片读取失败"));
    reader.readAsDataURL(file);
  });
}

function removePendingImage(id: string) {
  pendingImages.value = pendingImages.value.filter((image) => image.id !== id);
}

async function handleToolClick(tool: ConsultToolConfig) {
  if (tool.actionType === "link") {
    const url = normalizeToolUrl(tool.linkUrl || "");
    if (!url) {
      ElMessage.warning("该入口未配置跳转链接");
      return;
    }
    window.open(url, "_blank", "noopener,noreferrer");
    return;
  }
  await sendQuestion(tool.prompt || tool.title);
}

function normalizeToolUrl(url: string) {
  const value = url.trim();
  if (!value) return "";
  if (/^(https?:)?\/\//i.test(value)) return value;
  return `https://${value}`;
}

function getToolIconPath(iconName?: string) {
  return defaultToolIconOptions.find((item) => item.value === iconName)?.path
    || defaultToolIconOptions.find((item) => item.value === defaultToolIconName)?.path
    || defaultToolIconOptions[0].path;
}

function buildHistory(): ChatHistoryMessage[] {
  return messages.value
    .filter((item) => item.role === "user" || item.role === "assistant")
    .map((item) => ({
      role: item.role,
      content: item.content,
    }));
}

function updateAssistantMessage(messageId: string, patch: Partial<ConsultMessage>) {
  const index = messages.value.findIndex((message) => message.messageId === messageId);
  if (index < 0) return;
  messages.value[index] = { ...messages.value[index], ...patch };
}

function removeAssistantMessage(messageId: string) {
  messages.value = messages.value.filter((message) => message.messageId !== messageId);
}

function handleComposerEnter(event: KeyboardEvent) {
  // Enter confirms the current candidate while a Chinese IME is composing.
  if (event.isComposing || event.keyCode === 229) return;
  event.preventDefault();
  void handleSend();
}

async function handleSend() {
  const content = inputValue.value.trim();
  if (robotUnavailable.value) return;
  if (!canSendMessage.value) return;
  if (pendingImages.value.length && !supportsImageInput.value) {
    ElMessage.warning("当前机器人未配置多模态模型，不能发送图片");
    pendingImages.value = [];
    return;
  }

  stopVoiceInput();
  const images = pendingImages.value.map(({ data_url, name }) => ({ data_url, name }));
  const conversationTitle = content || `图片咨询（${images.length}张）`;
  ensureConversation(conversationTitle);
  const history = buildHistory();
  const userMessageId = createMessageId("user");
  const assistantMessageId = createMessageId("assistant");
  const messageTimestamp = Date.now();
  messages.value.push({
    id: messageTimestamp,
    messageId: userMessageId,
    role: "user",
    content,
    images,
  });
  syncConversation();
  messages.value.push({
    id: messageTimestamp + 1,
    messageId: assistantMessageId,
    role: "assistant",
    content: "",
    sources: [],
  });
  inputValue.value = "";
  pendingImages.value = [];
  if (imageInputRef.value) imageInputRef.value.value = "";
  streaming.value = true;
  streamingContent.value = "";
  streamingThinking.value = "";
  streamingSources.value = [];
  activeAbortController.value = new AbortController();
  activeAssistantMessageId.value = assistantMessageId;
  stopRequested.value = false;
  resetSourceOpenState();
  errorText.value = "";
  shouldStickToBottom.value = true;
  scrollToBottom();

  let pendingContent = "";
  let contentFrame: number | null = null;
  const flushPendingContent = () => {
    contentFrame = null;
    if (!pendingContent) return;
    streamingContent.value += pendingContent;
    pendingContent = "";
    updateAssistantMessage(assistantMessageId, { content: streamingContent.value });
  };
  const scheduleContentFlush = () => {
    if (contentFrame !== null) return;
    contentFrame = window.requestAnimationFrame(flushPendingContent);
  };
  const cancelContentFlush = () => {
    if (contentFrame !== null) window.cancelAnimationFrame(contentFrame);
    contentFrame = null;
    pendingContent = "";
  };

  await streamPublicChat(content, pageConfig.value.knowledgeBaseIds || [], history, 5, {
    onToken: (chunk) => {
      pendingContent += chunk;
      scheduleContentFlush();
    },
    onThinking: (event) => {
      streamingThinking.value += event.content;
    },
    onToolResult: (event) => {
      streamingSources.value = mergeSources(
        streamingSources.value,
        parseSourceLinks(event.content),
      );
      updateAssistantMessage(assistantMessageId, { sources: [...streamingSources.value] });
    },
    onDone: (fullText) => {
      if (contentFrame !== null) window.cancelAnimationFrame(contentFrame);
      flushPendingContent();
      updateAssistantMessage(assistantMessageId, {
        content: fullText || streamingContent.value,
        sources: [...streamingSources.value],
      });
      streaming.value = false;
      streamingContent.value = "";
      streamingThinking.value = "";
      streamingSources.value = [];
      activeAbortController.value = null;
      activeAssistantMessageId.value = "";
      stopRequested.value = false;
      resetSourceOpenState();
      syncConversation();
    },
    onError: (err) => {
      if (err.name === "AbortError") {
        if (stopRequested.value) {
          if (contentFrame !== null) window.cancelAnimationFrame(contentFrame);
          flushPendingContent();
          finalizeStoppedAnswer();
        } else {
          cancelContentFlush();
          resetStreamingState();
        }
        return;
      }
      cancelContentFlush();
      resetStreamingState();
      errorText.value = err.message || "咨询服务暂时不可用";
    },
  }, {
    userId: currentUser.userId,
    userType: currentUser.userType,
    serviceId: getActiveServiceId(),
    userMessageId,
    assistantMessageId,
    robotId: pageConfig.value.id || getRouteRobotId() || "default",
    robotName: pageConfig.value.name || pageConfig.value.brand.name || "",
    images,
    signal: activeAbortController.value.signal,
  });
}

function stopGenerating() {
  if (!streaming.value) return;
  stopRequested.value = true;
  activeAbortController.value?.abort();
}

function resetStreamingState(removeActiveMessage = true) {
  const assistantMessageId = activeAssistantMessageId.value;
  if (removeActiveMessage && assistantMessageId) {
    removeAssistantMessage(assistantMessageId);
  }
  streaming.value = false;
  streamingContent.value = "";
  streamingThinking.value = "";
  streamingSources.value = [];
  activeAbortController.value = null;
  activeAssistantMessageId.value = "";
  stopRequested.value = false;
  resetSourceOpenState();
}

function finalizeStoppedAnswer() {
  const content = streamingContent.value.trim() || "回答已停止。";
  const assistantMessageId = activeAssistantMessageId.value;
  if (assistantMessageId) {
    updateAssistantMessage(assistantMessageId, {
      content,
      sources: [...streamingSources.value],
    });
  }
  resetStreamingState(false);
  syncConversation();
}

function getCurrentUserContext() {
  const token = localStorage.getItem("token");
  if (token) {
    try {
      const storedUser = JSON.parse(localStorage.getItem("openqa.auth.user") || "null");
      const authenticatedUserId = String(storedUser?.id ?? "").trim();
      if (authenticatedUserId) {
        return {
          userId: authenticatedUserId,
          userType: "formal" as const,
        };
      }
    } catch {
      // Ignore invalid local profile data; the backend still validates the token.
    }
  }

  const params = new URLSearchParams(window.location.search);
  const businessId =
    params.get("businessId") ||
    params.get("business_id") ||
    params.get("userId") ||
    params.get("user_id") ||
    "";
  if (businessId.trim()) {
    return {
      userId: businessId.trim(),
      userType: "formal" as const,
    };
  }

  let guestId = localStorage.getItem(GUEST_ID_KEY);
  if (!guestId) {
    guestId = `guest_${crypto.randomUUID ? crypto.randomUUID() : Date.now().toString(36)}`;
    localStorage.setItem(GUEST_ID_KEY, guestId);
  }
  return {
    userId: guestId,
    userType: "guest" as const,
  };
}

function createServiceId() {
  return `svc_${crypto.randomUUID ? crypto.randomUUID() : Date.now().toString(36)}`;
}

function createMessageId(role: "user" | "assistant") {
  return `msg_${role}_${crypto.randomUUID ? crypto.randomUUID() : `${Date.now().toString(36)}_${Math.random().toString(36).slice(2)}`}`;
}

function getActiveServiceId() {
  const target = conversations.value.find((item) => item.id === activeConversationId.value);
  return target?.serviceId || createServiceId();
}

function renderMarkdown(content: string) {
  const normalized = normalizeMarkdownContent(content || "");
  const raw = marked.parse(normalizeMarkdownLinks(rewriteAnswerImageUrls(normalized))) as string;
  const sanitized = DOMPurify.sanitize(raw, {
    ADD_ATTR: ["target", "rel", "loading"],
  });
  const wrapper = document.createElement("div");
  wrapper.innerHTML = sanitized;
  wrapper.querySelectorAll<HTMLElement>("pre > code.language-mermaid, pre > code[class~='mermaid']").forEach((code) => {
    const diagram = document.createElement("div");
    diagram.className = "mermaid consult-mermaid";
    diagram.textContent = code.textContent || "";
    code.closest("pre")?.replaceWith(diagram);
  });
  wrapper.querySelectorAll<HTMLAnchorElement>("a[href]").forEach((link) => {
    normalizeRenderedLink(link);
    link.setAttribute("target", "_blank");
    link.setAttribute("rel", "noopener noreferrer");
  });
  wrapper.querySelectorAll("img").forEach((image) => {
    image.setAttribute("loading", "lazy");
    image.setAttribute("decoding", "async");
    image.setAttribute("title", "点击查看大图");
  });
  return wrapper.innerHTML;
}

function handleMarkdownClick(event: MouseEvent) {
  const target = event.target;
  if (!(target instanceof Element)) return;
  const image = target.closest("img");
  if (!(image instanceof HTMLImageElement) || !image.src) return;

  event.preventDefault();
  imagePreviewUrl.value = image.currentSrc || image.src;
  imagePreviewAlt.value = image.alt || "图片预览";
  imagePreviewVisible.value = true;
}

function normalizeMarkdownContent(content: string) {
  const text = content.includes("\\n") && !content.includes("\n")
    ? content.replace(/\\n/g, "\n")
    : content;
  return wrapBareMermaidBlocks(text)
    .replace(/^(\s*)\*\s*来源[:：]\s*\*\*\s*/gm, "$1* **来源：**")
    .replace(/^(#{1,6})([^\s#])/gm, "$1 $2")
    .replace(/^(\s*[-+])([^\s])/gm, "$1 $2")
    .replace(/^(\s*\*)(?!\*)([^\s])/gm, "$1 $2")
    .replace(/^(\s*\d+\.)([^\s])/gm, "$1 $2")
    .replace(/^(\s*>)([^\s])/gm, "$1 $2");
}

function wrapBareMermaidBlocks(content: string) {
  const lines = content.split("\n");
  const output: string[] = [];
  let index = 0;
  let inFence = false;

  while (index < lines.length) {
    const line = lines[index];
    const trimmed = line.trim();
    if (/^(```|~~~)/.test(trimmed)) {
      inFence = !inFence;
      output.push(line);
      index += 1;
      continue;
    }

    if (!inFence && isMermaidStartLine(trimmed)) {
      const block: string[] = [line];
      index += 1;
      while (index < lines.length && isMermaidContinuationLine(lines[index])) {
        block.push(lines[index]);
        index += 1;
      }
      output.push("```mermaid", ...block, "```");
      continue;
    }

    output.push(line);
    index += 1;
  }

  return output.join("\n");
}

function isMermaidStartLine(line: string) {
  return /^(graph|flowchart|sequenceDiagram|classDiagram|classDiagram-v2|stateDiagram|stateDiagram-v2|erDiagram|gantt|pie|journey|gitGraph|mindmap|timeline|quadrantChart|xychart-beta|requirementDiagram|C4Context)\b/.test(line);
}

function isMermaidContinuationLine(line: string) {
  const trimmed = line.trim();
  if (!trimmed) return true;
  if (isMermaidStartLine(trimmed)) return true;
  if (/^(style|classDef|class|linkStyle|click|subgraph|end|direction|accTitle|accDescr)\b/.test(trimmed)) return true;
  if (/(-->|---|-.->|==>|--\||\|--|\|)/.test(trimmed)) return true;
  if (/^[A-Za-z0-9_]+\s*[\[({]/.test(trimmed)) return true;
  return false;
}

function scheduleMermaidRender() {
  if (mermaidRenderTimer) {
    window.clearTimeout(mermaidRenderTimer);
  }
  mermaidRenderTimer = window.setTimeout(() => {
    mermaidRenderTimer = null;
    void renderMermaidDiagrams();
  }, 80);
}

async function renderMermaidDiagrams() {
  await nextTick();
  const root = scrollRef.value;
  if (!root) return;
  const nodes = Array.from(root.querySelectorAll<HTMLElement>(".consult-mermaid:not([data-processed='true'])"));
  if (!nodes.length) return;
  try {
    const mermaid = loadMermaidRuntime();
    if (!mermaid) return;
    await mermaid.run({ nodes });
  } catch (error) {
    console.warn("Failed to render Mermaid diagram", error);
  }
}

function loadMermaidRuntime() {
  if (mermaidRuntime) return mermaidRuntime;
  const candidate = (window as Window & { mermaid?: MermaidRuntime }).mermaid;
  if (!candidate) return null;
  candidate.initialize({
    startOnLoad: false,
    securityLevel: "strict",
    theme: "default",
    flowchart: {
      htmlLabels: true,
      curve: "basis",
    },
  });
  mermaidRuntime = candidate;
  return mermaidRuntime;
}

function normalizeRenderedLink(link: HTMLAnchorElement) {
  const trailingPunctuation = "）)]}，。；、！？,.!?;:";
  splitOverextendedLinkText(link);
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

function splitOverextendedLinkText(link: HTMLAnchorElement) {
  const text = link.textContent || "";
  const urlMatch = text.match(/https?:\/\/[^\s<>"']+/);
  if (!urlMatch || urlMatch.index === undefined) return;

  const rawUrl = urlMatch[0];
  const cleanUrl = trimRenderedUrl(rawUrl);
  if (!cleanUrl) return;

  const before = text.slice(0, urlMatch.index);
  const after = `${rawUrl.slice(cleanUrl.length)}${text.slice(urlMatch.index + rawUrl.length)}`;
  if (!before && !after) return;

  if (before) {
    link.before(document.createTextNode(before));
  }
  link.textContent = cleanUrl;
  link.setAttribute("href", cleanUrl);
  if (after) {
    link.after(document.createTextNode(after));
  }
}

function trimRenderedUrl(url: string) {
  const trailingPunctuation = "）)]}，。；、！？,.!?;:";
  let cleanUrl = url;
  while (cleanUrl && trailingPunctuation.includes(cleanUrl.slice(-1))) {
    cleanUrl = cleanUrl.slice(0, -1);
  }
  return cleanUrl;
}

function rewriteAnswerImageUrls(content: string): string {
  return content.replace(
    /!\[([^\]]*)\]\((https?:\/\/web-sucai-smart-minio\.test\.cai-inc\.com\/open-qa\/[^)\s]+)\)/g,
    (_match, alt: string, url: string) => `![${alt}](${getKnowledgeImagePreviewUrl(url)})`,
  );
}

function parseSourceLinks(content: string): SourceLink[] {
  try {
    const parsed = JSON.parse(content);
    const items = Array.isArray(parsed) ? parsed : Array.isArray(parsed?.results) ? parsed.results : [];
    return items
      .map((item: Record<string, unknown>) => {
        const documentId = item.document_id ?? item.documentId ?? item.fileId;
        const fileName =
          typeof item.fileName === "string"
            ? item.fileName
            : typeof item.filename === "string"
              ? item.filename
              : "知识库原文";
        const summary =
          typeof item.summary === "string"
            ? item.summary.trim()
            : typeof item.title === "string"
              ? item.title.trim()
              : "";
        const chunkIndex = item.chunk_index ?? item.chunkIndex ?? item.chunkId;
        const chunkId = item.id ?? item.chunk_id ?? item.chunkId;
        const chunkContent =
          typeof item.chunk_content === "string"
            ? item.chunk_content
            : typeof item.content === "string"
              ? item.content
              : typeof item.chunk === "string"
                ? item.chunk
                : typeof item.text === "string"
                  ? item.text
                  : "";
        if (!chunkContent.trim()) return null;
        const titleParts = [
          fileName,
          summary,
          chunkIndex !== undefined && chunkIndex !== null ? `切片 ${String(chunkIndex)}` : "",
        ].filter(Boolean);
        const normalizedContentKey = chunkContent.replace(/\s+/g, " ").trim().slice(0, 500);
        const keyParts = [documentId, chunkIndex, chunkId].filter((value) => value !== undefined && value !== null && String(value).trim());
        return {
          key: keyParts.length ? keyParts.join(":") : `${fileName}:${normalizedContentKey}`,
          title: titleParts.join(" · "),
          content: chunkContent,
        };
      })
      .filter(Boolean) as SourceLink[];
  } catch {
    return [];
  }
}

function mergeSources(current: SourceLink[], incoming: SourceLink[]): SourceLink[] {
  const seen = new Set(current.map((item) => item.key));
  const next = [...current];
  for (const item of incoming) {
    if (seen.has(item.key)) continue;
    seen.add(item.key);
    next.push(item);
  }
  return next;
}

async function submitFeedback(message: ConsultMessage, feedbackType: QualityFeedbackType) {
  if (message.role !== "assistant" || isStreamingAssistant(message)) return;
  const question = findQuestionBefore(message);
  try {
    const record = await submitQualityFeedback({
      robot_id: pageConfig.value.id || getRouteRobotId() || "default",
      robot_name: pageConfig.value.name || pageConfig.value.brand.name || "",
      service_id: getActiveServiceId(),
      assistant_message_id: message.messageId,
      feedback_type: feedbackType,
      user_id: currentUser.userId,
      user_type: currentUser.userType,
      question: question?.content || "",
      answer: message.content,
    });
    message.feedbackType = record.feedback_type;
    syncConversation();
    ElMessage.success(feedbackType === "like" ? "已点赞" : "已点踩");
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : "提交反馈失败");
  }
}

async function copyAnswer(message: ConsultMessage) {
  try {
    await copyText(message.content || "");
    ElMessage.success("已复制答案");
  } catch {
    ElMessage.error("复制失败");
  }
}

function findQuestionBefore(message: ConsultMessage) {
  const index = messages.value.findIndex((item) => item.messageId === message.messageId);
  if (index <= 0) return null;
  for (let i = index - 1; i >= 0; i -= 1) {
    if (messages.value[i].role === "user") return messages.value[i];
  }
  return null;
}

function getAssistantStage(message: ConsultMessage): AnswerStage {
  if (!isStreamingAssistant(message)) return "completed";
  if (streamingContent.value.trim()) return "generating";
  if (streamingThinking.value.trim() || message.sources?.length) return "thinking";
  return "retrieving";
}

function getAssistantStageLabel(message: ConsultMessage) {
  const stage = getAssistantStage(message);
  const labels: Record<AnswerStage, string> = {
    retrieving: "正在检索资料",
    thinking: "正在思考",
    generating: "正在生成答案",
    completed: "回答完成",
  };
  return labels[stage];
}

function isSourcesOpen(message: ConsultMessage) {
  if (openedSourceMessages.value.has(message.messageId)) return true;
  return isStreamingAssistant(message) && getAssistantStage(message) !== "generating";
}

function isStreamingAssistant(message: ConsultMessage) {
  return streaming.value && message.messageId === activeAssistantMessageId.value;
}

function resetSourceOpenState() {
  openedSourceMessages.value = new Set();
  openedSourceKeys.value = {};
}

function getSourceKey(message: ConsultMessage, source: SourceLink, index: number) {
  return source.key || `${message.messageId}-source-${index}`;
}

function getOpenSourceKey(message: ConsultMessage) {
  if (!message.sources?.length) return "";
  if (Object.prototype.hasOwnProperty.call(openedSourceKeys.value, message.messageId)) {
    return openedSourceKeys.value[message.messageId] || "";
  }
  return "";
}

function isSourceOpen(message: ConsultMessage, source: SourceLink, index: number) {
  if (!isSourcesOpen(message)) return false;
  return getOpenSourceKey(message) === getSourceKey(message, source, index);
}

function toggleSources(message: ConsultMessage) {
  const next = new Set(openedSourceMessages.value);
  if (next.has(message.messageId)) {
    next.delete(message.messageId);
  } else {
    next.add(message.messageId);
  }
  openedSourceMessages.value = next;
  scheduleMermaidRender();
}

function toggleSource(message: ConsultMessage, source: SourceLink, index: number) {
  const sourceKey = getSourceKey(message, source, index);
  openedSourceMessages.value = new Set(openedSourceMessages.value).add(message.messageId);
  const nextSourceKey = getOpenSourceKey(message) === sourceKey ? "" : sourceKey;
  openedSourceKeys.value = {
    ...openedSourceKeys.value,
    [message.messageId]: nextSourceKey,
  };
  scheduleMermaidRender();
}

function isNearBottom(el: HTMLElement) {
  return el.scrollHeight - el.scrollTop - el.clientHeight < 96;
}

function handleScroll() {
  if (!scrollRef.value) return;
  shouldStickToBottom.value = isNearBottom(scrollRef.value);
}

async function scrollToBottom() {
  await nextTick();
  if (scrollRef.value) {
    scrollRef.value.scrollTop = scrollRef.value.scrollHeight;
  }
}

watch(
  () => [messages.value.length, streamingContent.value],
  async () => {
    if (shouldStickToBottom.value) {
      await scrollToBottom();
    }
    scheduleMermaidRender();
  },
  { deep: true },
);

watch(
  () => [route.params.robotId, route.query.robotId],
  () => {
    startNewConversation();
    loadPageConfig();
  },
);
</script>
