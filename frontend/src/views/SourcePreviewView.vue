<template>
  <div class="source-preview-page">
    <main class="preview-shell">
      <header class="preview-header">
        <div>
          <span class="preview-kicker">Source File Preview</span>
          <h1>{{ pageTitle }}</h1>
        </div>
        <a class="open-original" :href="previewUrl" target="_blank" rel="noopener noreferrer">
          新开原文件
        </a>
      </header>

      <section class="preview-stage">
        <div v-if="loading" class="preview-loading">
          <span class="loading-ring" />
          <strong>正在加载文件预览</strong>
          <em>大文件或 Office 文件转换可能需要一些时间</em>
        </div>
        <div v-else-if="loadFailed" class="preview-loading preview-error">
          <strong>预览加载失败</strong>
          <em>请新开原文件或稍后重试。</em>
        </div>
        <iframe
          v-if="previewUrl"
          class="preview-frame"
          :src="previewUrl"
          :title="pageTitle"
          @load="handleLoaded"
          @error="handleFailed"
        />
      </section>
    </main>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { apiUrl } from "@/config/api";

const route = useRoute();
const loading = ref(true);
const loadFailed = ref(false);
let loadingTimer: ReturnType<typeof setTimeout> | null = null;

const pageTitle = computed(() => {
  const value = route.query.title;
  const title = Array.isArray(value) ? value[0] : value;
  return title?.trim() || "来源文件预览";
});

const previewUrl = computed(() => {
  const explicitUrl = Array.isArray(route.query.url) ? route.query.url[0] : route.query.url;
  if (explicitUrl) return explicitUrl;

  const documentId = Array.isArray(route.params.documentId)
    ? route.params.documentId[0]
    : route.params.documentId;
  return documentId ? apiUrl(`/knowledge/public/documents/${encodeURIComponent(documentId)}/original`) : "";
});

function resetLoading() {
  if (loadingTimer) clearTimeout(loadingTimer);
  loading.value = true;
  loadFailed.value = false;
  loadingTimer = setTimeout(() => {
    loading.value = false;
    loadingTimer = null;
  }, 45000);
}

function handleLoaded() {
  if (loadingTimer) {
    clearTimeout(loadingTimer);
    loadingTimer = null;
  }
  loading.value = false;
  loadFailed.value = false;
}

function handleFailed() {
  if (loadingTimer) {
    clearTimeout(loadingTimer);
    loadingTimer = null;
  }
  loading.value = false;
  loadFailed.value = true;
}

watch(previewUrl, resetLoading, { immediate: true });

onBeforeUnmount(() => {
  if (loadingTimer) clearTimeout(loadingTimer);
});
</script>

<style scoped>
.source-preview-page {
  min-height: 100vh;
  padding: clamp(18px, 3.4vw, 44px);
  overflow: auto;
  background:
    linear-gradient(90deg, rgba(96, 165, 250, 0.18) 1px, transparent 1px),
    linear-gradient(180deg, rgba(96, 165, 250, 0.14) 1px, transparent 1px),
    radial-gradient(circle at 18% 12%, rgba(14, 165, 233, 0.24), transparent 28%),
    radial-gradient(circle at 84% 18%, rgba(59, 130, 246, 0.18), transparent 30%),
    #eef7ff;
  background-size: 28px 28px, 28px 28px, auto, auto, auto;
}

.preview-shell {
  display: flex;
  width: min(1280px, 100%);
  min-height: calc(100vh - clamp(36px, 6.8vw, 88px));
  margin: 0 auto;
  flex-direction: column;
  gap: 18px;
}

.preview-header {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 18px;
  padding: 4px 2px;
}

.preview-kicker {
  display: block;
  margin-bottom: 6px;
  color: #2563eb;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0;
}

.preview-header h1 {
  margin: 0;
  color: #0f172a;
  font-size: clamp(20px, 2.6vw, 30px);
  line-height: 1.35;
  overflow-wrap: anywhere;
}

.open-original {
  flex: 0 0 auto;
  padding: 9px 14px;
  border: 1px solid rgba(37, 99, 235, 0.22);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.82);
  color: #2563eb;
  font-size: 14px;
  font-weight: 600;
  text-decoration: none;
}

.preview-stage {
  position: relative;
  flex: 1;
  min-height: 560px;
  overflow: hidden;
  border: 1px solid rgba(147, 197, 253, 0.52);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.92);
  box-shadow: 0 22px 60px rgba(37, 99, 235, 0.16);
}

.preview-frame {
  display: block;
  width: 100%;
  height: 100%;
  min-height: inherit;
  border: none;
  background: #fff;
}

.preview-loading {
  position: absolute;
  inset: 0;
  z-index: 2;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  padding: 24px;
  background: rgba(239, 247, 255, 0.94);
  color: #475569;
  text-align: center;
}

.preview-loading strong {
  color: #0f172a;
  font-size: 16px;
  font-weight: 700;
}

.preview-loading em {
  color: #64748b;
  font-size: 13px;
  font-style: normal;
}

.loading-ring {
  width: 36px;
  height: 36px;
  border: 3px solid #bfdbfe;
  border-top-color: #2563eb;
  border-radius: 50%;
  animation: source-preview-spin 0.8s linear infinite;
}

.preview-error {
  background: rgba(255, 255, 255, 0.94);
}

@keyframes source-preview-spin {
  to {
    transform: rotate(360deg);
  }
}

@media (max-width: 760px) {
  .source-preview-page {
    padding: 14px;
  }

  .preview-shell {
    min-height: calc(100vh - 28px);
    gap: 12px;
  }

  .preview-header {
    align-items: stretch;
    flex-direction: column;
  }

  .open-original {
    width: 100%;
    text-align: center;
  }

  .preview-stage {
    min-height: 68vh;
  }
}
</style>
