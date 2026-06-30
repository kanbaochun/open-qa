import { defineStore } from "pinia";
import { ref } from "vue";
import * as knowledgeApi from "@/api/knowledge";
import type {
  KnowledgeBaseItem,
  DocumentItem,
  ChunkItem,
  FaqKnowledgeItem,
  FaqKnowledgePayload,
  MarkdownDocumentPayload,
} from "@/api/knowledge";

export const useKnowledgeStore = defineStore("knowledge", () => {
  // ── 知识库列表 ────────────────────────────────────────
  const knowledgeBases = ref<KnowledgeBaseItem[]>([]);
  const kbLoading = ref(false);
  const kbLoaded = ref(false);
  const kbError = ref("");
  let kbLoadPromise: Promise<void> | null = null;

  async function loadKnowledgeBases(force = false) {
    if (kbLoadPromise) return kbLoadPromise;
    if (kbLoaded.value && !force) return;

    kbLoading.value = true;
    kbError.value = "";
    kbLoadPromise = knowledgeApi
      .getKnowledgeBases()
      .then((items) => {
        knowledgeBases.value = items;
        kbLoaded.value = true;
      })
      .catch((err) => {
        kbError.value = err instanceof Error ? err.message : "知识库加载失败";
        throw err;
      })
      .finally(() => {
        kbLoading.value = false;
        kbLoadPromise = null;
      });
    return kbLoadPromise;
  }

  async function createKnowledgeBase(name: string, description: string = "") {
    const kb = await knowledgeApi.createKnowledgeBase(name, description);
    knowledgeBases.value = [kb, ...knowledgeBases.value.filter((item) => item.id !== kb.id)];
    kbLoaded.value = true;
    return kb;
  }

  async function deleteKnowledgeBase(id: number) {
    await knowledgeApi.deleteKnowledgeBase(id);
    knowledgeBases.value = knowledgeBases.value.filter((kb) => kb.id !== id);
  }

  async function renameKnowledgeBase(id: number, name: string, description: string = "") {
    const kb = await knowledgeApi.renameKnowledgeBase(id, name, description);
    knowledgeBases.value = knowledgeBases.value.map((item) =>
      item.id === id ? kb : item
    );
    return kb;
  }

  async function updateKnowledgeBaseVisibility(
    id: number,
    visibilityMode: KnowledgeBaseItem["visibility_mode"],
    visibleUserIds: number[] = []
  ) {
    const kb = await knowledgeApi.updateKnowledgeBaseVisibility(id, visibilityMode, visibleUserIds);
    knowledgeBases.value = knowledgeBases.value.map((item) =>
      item.id === id ? kb : item
    );
    return kb;
  }

  async function refreshKnowledgeBaseCount(id: number) {
    try {
      const kb = await knowledgeApi.getKnowledgeBase(id);
      const exists = knowledgeBases.value.some((item) => item.id === id);
      if (exists) {
        knowledgeBases.value = knowledgeBases.value.map((item) =>
          item.id === id ? kb : item
        );
      } else {
        knowledgeBases.value = [kb, ...knowledgeBases.value];
      }
      kbLoaded.value = true;
    } catch {
      await loadKnowledgeBases(true);
    }
  }

  // ── 文档管理 ──────────────────────────────────────────
  const documents = ref<DocumentItem[]>([]);
  const documentTotal = ref(0);
  const documentPage = ref(1);
  const documentPageSize = ref(10);
  const documentSearchKeyword = ref("");
  const documentStatusCounts = ref<Record<string, number>>({});
  const documentsLoading = ref(false);
  const uploading = ref(false);
  const uploadTotal = ref(0);
  const uploadCompleted = ref(0);
  const uploadFailed = ref(0);
  const markdownSaving = ref(false);
  const batchParsing = ref(false);
  const parseSubmittingIds = ref<Set<number>>(new Set());
  let parsePollTimer: ReturnType<typeof setTimeout> | null = null;
  let documentLoadController: AbortController | null = null;
  let documentLoadSeq = 0;

  function isParsingStatus(status: string): boolean {
    return status === "queued" || status === "parsing" || status === "chunking";
  }

  function hasActiveParseDocument(): boolean {
    return documents.value.some((doc) => isParsingStatus(doc.status));
  }

  function setParseSubmitting(id: number, value: boolean) {
    const next = new Set(parseSubmittingIds.value);
    if (value) {
      next.add(id);
    } else {
      next.delete(id);
    }
    parseSubmittingIds.value = next;
  }

  function stopParsePolling() {
    if (parsePollTimer) {
      clearTimeout(parsePollTimer);
      parsePollTimer = null;
    }
  }

  function scheduleParsePolling(kbId: number, attemptsLeft = 120) {
    if (parsePollTimer || attemptsLeft <= 0) return;

    parsePollTimer = setTimeout(async () => {
      parsePollTimer = null;
      try {
        await loadDocuments(
          kbId,
          documentPage.value,
          documentPageSize.value,
          documentSearchKeyword.value,
          { silent: true }
        );
        if (hasActiveParseDocument()) {
          scheduleParsePolling(kbId, attemptsLeft - 1);
        }
      } catch {
        scheduleParsePolling(kbId, attemptsLeft - 1);
      }
    }, 2000);
  }

  function ensureParsePolling(kbId: number) {
    if (hasActiveParseDocument()) {
      scheduleParsePolling(kbId);
    } else {
      stopParsePolling();
    }
  }

  function isParseSubmitting(id: number): boolean {
    return parseSubmittingIds.value.has(id);
  }

  function isDocumentParseBusy(doc: DocumentItem): boolean {
    return isParsingStatus(doc.status) || isParseSubmitting(doc.id);
  }

  function mergeDocuments(updatedDocs: DocumentItem[]) {
    const updatedById = new Map(updatedDocs.map((doc) => [doc.id, doc]));
    documents.value = documents.value.map((doc) => updatedById.get(doc.id) || doc);
  }

  function isCanceledRequest(error: unknown): boolean {
    if (!error || typeof error !== "object") return false;
    const candidate = error as { code?: string; name?: string };
    return candidate.code === "ERR_CANCELED" || candidate.name === "CanceledError";
  }

  async function loadDocuments(
    kbId: number,
    page = documentPage.value,
    pageSize = documentPageSize.value,
    keyword = documentSearchKeyword.value,
    options: { silent?: boolean } = {}
  ) {
    const showLoading = !options.silent;
    if (options.silent && documentLoadController) {
      return;
    }

    if (showLoading) {
      documentLoadController?.abort();
    }

    const controller = new AbortController();
    const seq = ++documentLoadSeq;
    documentLoadController = controller;

    if (showLoading) {
      documentsLoading.value = true;
    }
    try {
      documentSearchKeyword.value = keyword.trim();
      const res = await knowledgeApi.getKbDocuments(
        kbId,
        page,
        pageSize,
        documentSearchKeyword.value,
        controller.signal
      );
      if (seq !== documentLoadSeq) {
        return;
      }
      documents.value = res.documents;
      documentTotal.value = res.total;
      documentPage.value = res.page;
      documentPageSize.value = res.page_size;
      documentStatusCounts.value = res.status_counts || {};
    } catch (error) {
      if (!isCanceledRequest(error)) {
        throw error;
      }
    } finally {
      if (documentLoadController === controller) {
        documentLoadController = null;
      }
      if (showLoading && seq === documentLoadSeq) {
        documentsLoading.value = false;
      }
    }
    ensureParsePolling(kbId);
  }

  async function uploadDocument(kbId: number, file: File, refresh = true) {
    uploading.value = true;
    try {
      await knowledgeApi.uploadDocument(kbId, file);
      if (refresh) {
        await loadDocuments(kbId);
        await refreshKnowledgeBaseCount(kbId);
      }
    } finally {
      uploading.value = false;
    }
  }

  async function uploadDocumentsBatch(kbId: number, files: File[], concurrency = 3) {
    if (files.length === 0) {
      return { total: 0, completed: 0, failed: 0 };
    }

    uploading.value = true;
    uploadTotal.value = files.length;
    uploadCompleted.value = 0;
    uploadFailed.value = 0;

    let nextIndex = 0;

    async function uploadNext() {
      while (nextIndex < files.length) {
        const currentIndex = nextIndex;
        nextIndex += 1;
        try {
          await knowledgeApi.uploadDocument(kbId, files[currentIndex]);
        } catch {
          uploadFailed.value += 1;
        } finally {
          uploadCompleted.value += 1;
          if (uploadCompleted.value % 10 === 0) {
            await loadDocuments(kbId);
          }
        }
      }
    }

    try {
      const workerCount = Math.min(Math.max(1, concurrency), files.length);
      await Promise.all(Array.from({ length: workerCount }, () => uploadNext()));
      await loadDocuments(kbId);
      await refreshKnowledgeBaseCount(kbId);
      return {
        total: uploadTotal.value,
        completed: uploadCompleted.value,
        failed: uploadFailed.value,
      };
    } finally {
      uploading.value = false;
    }
  }

  async function createMarkdownDocument(
    kbId: number,
    payload: MarkdownDocumentPayload
  ) {
    markdownSaving.value = true;
    try {
      const doc = await knowledgeApi.createMarkdownDocument(kbId, payload);
      await loadDocuments(kbId, 1, documentPageSize.value, documentSearchKeyword.value);
      await refreshKnowledgeBaseCount(kbId);
      return doc;
    } finally {
      markdownSaving.value = false;
    }
  }

  async function removeDocument(kbId: number, id: number) {
    await knowledgeApi.deleteKbDocument(kbId, id);
    documents.value = documents.value.filter((d) => d.id !== id);
    documentTotal.value = Math.max(0, documentTotal.value - 1);
    await loadDocuments(kbId);
    await refreshKnowledgeBaseCount(kbId);
    if (documents.value.length === 0 && documentPage.value > 1) {
      await loadDocuments(kbId, documentPage.value - 1, documentPageSize.value);
    }
  }

  async function parseDocument(kbId: number, id: number) {
    setParseSubmitting(id, true);
    try {
      const updated = await knowledgeApi.parseDocument(kbId, id);
      documents.value = documents.value.map((doc) =>
        doc.id === id ? updated : doc
      );
      setParseSubmitting(id, false);
      await loadDocuments(kbId);
      ensureParsePolling(kbId);
      return updated;
    } catch (error) {
      setParseSubmitting(id, false);
      throw error;
    }
  }

  async function parseDocumentsBatch(kbId: number, ids?: number[]) {
    const targetIds = ids?.length ? ids : undefined;
    const hasTargets = targetIds
      ? targetIds.length > 0
      : documentTotal.value > 0;

    if (!hasTargets) {
      return { total: 0, queued: 0 };
    }

    batchParsing.value = true;
    targetIds?.forEach((id) => setParseSubmitting(id, true));
    try {
      const result = await knowledgeApi.parseDocumentsBatch(kbId, targetIds);
      mergeDocuments(result.documents);
      result.documents.forEach((doc) => setParseSubmitting(doc.id, false));
      await loadDocuments(
        kbId,
        documentPage.value,
        documentPageSize.value,
        documentSearchKeyword.value,
        { silent: true }
      );
      ensureParsePolling(kbId);
      return { total: result.total, queued: result.queued };
    } catch (error) {
      targetIds?.forEach((id) => setParseSubmitting(id, false));
      throw error;
    } finally {
      batchParsing.value = false;
    }
  }

  async function waitForDocumentParseDone(
    kbId: number,
    id: number,
    attemptsLeft = 120
  ): Promise<DocumentItem | null> {
    if (attemptsLeft <= 0) {
      return documents.value.find((item) => item.id === id) || null;
    }

    await new Promise((resolve) => setTimeout(resolve, 2000));
    await loadDocuments(kbId);
    const doc = documents.value.find((item) => item.id === id) || null;
    if (!doc || !isParsingStatus(doc.status)) {
      return doc;
    }
    return waitForDocumentParseDone(kbId, id, attemptsLeft - 1);
  }

  // ── 常见问题知识 ──────────────────────────────────────
  const faqs = ref<FaqKnowledgeItem[]>([]);
  const faqTotal = ref(0);
  const faqPage = ref(1);
  const faqPageSize = ref(10);
  const faqSearchKeyword = ref("");
  const faqsLoading = ref(false);
  const faqSaving = ref(false);
  const faqImporting = ref(false);

  async function loadFaqs(
    kbId: number,
    page = faqPage.value,
    pageSize = faqPageSize.value,
    keyword = faqSearchKeyword.value
  ) {
    faqsLoading.value = true;
    try {
      faqSearchKeyword.value = keyword.trim();
      const res = await knowledgeApi.getKbFaqs(
        kbId,
        page,
        pageSize,
        faqSearchKeyword.value
      );
      faqs.value = res.faqs;
      faqTotal.value = res.total;
      faqPage.value = res.page;
      faqPageSize.value = res.page_size;
    } finally {
      faqsLoading.value = false;
    }
  }

  async function createFaq(kbId: number, payload: FaqKnowledgePayload) {
    faqSaving.value = true;
    try {
      const item = await knowledgeApi.createKbFaq(kbId, payload);
      await loadFaqs(kbId, 1, faqPageSize.value, faqSearchKeyword.value);
      return item;
    } finally {
      faqSaving.value = false;
    }
  }

  async function updateFaq(
    kbId: number,
    faqId: number,
    payload: FaqKnowledgePayload
  ) {
    faqSaving.value = true;
    try {
      const item = await knowledgeApi.updateKbFaq(kbId, faqId, payload);
      faqs.value = faqs.value.map((faq) => (faq.id === faqId ? item : faq));
      return item;
    } finally {
      faqSaving.value = false;
    }
  }

  async function removeFaq(kbId: number, faqId: number) {
    await knowledgeApi.deleteKbFaq(kbId, faqId);
    faqs.value = faqs.value.filter((faq) => faq.id !== faqId);
    faqTotal.value = Math.max(0, faqTotal.value - 1);
    await loadFaqs(kbId);
    if (faqs.value.length === 0 && faqPage.value > 1) {
      await loadFaqs(kbId, faqPage.value - 1, faqPageSize.value);
    }
  }

  async function importFaqs(kbId: number, file: File) {
    faqImporting.value = true;
    try {
      const result = await knowledgeApi.importKbFaqs(kbId, file);
      await loadFaqs(kbId, 1, faqPageSize.value, faqSearchKeyword.value);
      return result;
    } finally {
      faqImporting.value = false;
    }
  }

  // ── 切片详情 ──────────────────────────────────────────
  const chunks = ref<ChunkItem[]>([]);

  async function loadChunks(docId: number) {
    const res = await knowledgeApi.getDocumentChunks(docId);
    chunks.value = res.chunks;
  }

  async function updateChunk(docId: number, chunkId: number, chunkContent: string) {
    const chunk = await knowledgeApi.updateDocumentChunk(docId, chunkId, chunkContent);
    chunks.value = chunks.value.map((item) => (item.id === chunk.id ? chunk : item));
    return chunk;
  }

  return {
    knowledgeBases,
    kbLoading,
    kbLoaded,
    kbError,
    loadKnowledgeBases,
    createKnowledgeBase,
    deleteKnowledgeBase,
    renameKnowledgeBase,
    updateKnowledgeBaseVisibility,
    documents,
    documentTotal,
    documentPage,
    documentPageSize,
    documentSearchKeyword,
    documentStatusCounts,
    documentsLoading,
    uploading,
    uploadTotal,
    uploadCompleted,
    uploadFailed,
    markdownSaving,
    batchParsing,
    parseSubmittingIds,
    loadDocuments,
    uploadDocument,
    uploadDocumentsBatch,
    createMarkdownDocument,
    removeDocument,
    parseDocument,
    parseDocumentsBatch,
    isDocumentParseBusy,
    waitForDocumentParseDone,
    faqs,
    faqTotal,
    faqPage,
    faqPageSize,
    faqSearchKeyword,
    faqsLoading,
    faqSaving,
    faqImporting,
    loadFaqs,
    createFaq,
    updateFaq,
    removeFaq,
    importFaqs,
    chunks,
    loadChunks,
    updateChunk,
  };
});
