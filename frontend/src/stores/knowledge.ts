import { defineStore } from "pinia";
import { ref } from "vue";
import * as knowledgeApi from "@/api/knowledge";
import type {
  KnowledgeBaseItem,
  DocumentItem,
  ChunkItem,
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

  // ── 文档管理 ──────────────────────────────────────────
  const documents = ref<DocumentItem[]>([]);
  const uploading = ref(false);
  const parsePollTimers = new Map<number, ReturnType<typeof setTimeout>>();

  function isParsingStatus(status: string): boolean {
    return status === "parsing" || status === "chunking";
  }

  function stopParsePolling(id: number) {
    const timer = parsePollTimers.get(id);
    if (timer) {
      clearTimeout(timer);
      parsePollTimers.delete(id);
    }
  }

  function scheduleParsePolling(kbId: number, id: number, attemptsLeft = 120) {
    stopParsePolling(id);
    if (attemptsLeft <= 0) return;

    const timer = setTimeout(async () => {
      try {
        await loadDocuments(kbId);
        const doc = documents.value.find((item) => item.id === id);
        if (doc && isParsingStatus(doc.status)) {
          scheduleParsePolling(kbId, id, attemptsLeft - 1);
        } else {
          stopParsePolling(id);
        }
      } catch {
        scheduleParsePolling(kbId, id, attemptsLeft - 1);
      }
    }, 2000);
    parsePollTimers.set(id, timer);
  }

  async function loadDocuments(kbId: number) {
    const res = await knowledgeApi.getKbDocuments(kbId);
    documents.value = res.documents;
  }

  async function uploadDocument(kbId: number, file: File) {
    uploading.value = true;
    try {
      await knowledgeApi.uploadDocument(kbId, file);
      await loadDocuments(kbId);
    } finally {
      uploading.value = false;
    }
  }

  async function removeDocument(kbId: number, id: number) {
    await knowledgeApi.deleteKbDocument(kbId, id);
    documents.value = documents.value.filter((d) => d.id !== id);
  }

  async function parseDocument(kbId: number, id: number) {
    const updated = await knowledgeApi.parseDocument(kbId, id);
    documents.value = documents.value.map((doc) =>
      doc.id === id ? updated : doc
    );
    if (isParsingStatus(updated.status)) {
      scheduleParsePolling(kbId, id);
    }
    return updated;
  }

  async function saveDocumentChunkConfig(
    kbId: number,
    id: number,
    strategy: string,
    config: Record<string, any>
  ) {
    const updated = await knowledgeApi.updateDocumentChunkConfig(
      kbId,
      id,
      strategy,
      config
    );
    documents.value = documents.value.map((doc) =>
      doc.id === id ? updated : doc
    );
    return updated;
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

  // ── 切片详情 ──────────────────────────────────────────
  const chunks = ref<ChunkItem[]>([]);

  async function loadChunks(docId: number) {
    const res = await knowledgeApi.getDocumentChunks(docId);
    chunks.value = res.chunks;
  }

  // ── 切片配置 ──────────────────────────────────────────
  async function saveChunkConfig(
    kbId: number,
    strategy: string,
    config: Record<string, any>
  ) {
    await knowledgeApi.updateChunkConfig(kbId, strategy, config);
  }

  return {
    knowledgeBases,
    kbLoading,
    kbLoaded,
    kbError,
    loadKnowledgeBases,
    createKnowledgeBase,
    deleteKnowledgeBase,
    documents,
    uploading,
    loadDocuments,
    uploadDocument,
    removeDocument,
    parseDocument,
    saveDocumentChunkConfig,
    waitForDocumentParseDone,
    chunks,
    loadChunks,
    saveChunkConfig,
  };
});
