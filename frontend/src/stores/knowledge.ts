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

  async function loadKnowledgeBases() {
    kbLoading.value = true;
    try {
      knowledgeBases.value = await knowledgeApi.getKnowledgeBases();
    } finally {
      kbLoading.value = false;
    }
  }

  async function createKnowledgeBase(name: string, description: string = "") {
    await knowledgeApi.createKnowledgeBase(name, description);
    await loadKnowledgeBases();
  }

  async function deleteKnowledgeBase(id: number) {
    await knowledgeApi.deleteKnowledgeBase(id);
    knowledgeBases.value = knowledgeBases.value.filter((kb) => kb.id !== id);
  }

  // ── 文档管理 ──────────────────────────────────────────
  const documents = ref<DocumentItem[]>([]);
  const uploading = ref(false);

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
    chunks,
    loadChunks,
    saveChunkConfig,
  };
});
