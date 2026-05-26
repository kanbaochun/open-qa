import { defineStore } from "pinia";
import { ref } from "vue";
import * as knowledgeApi from "@/api/knowledge";
import type { DocumentItem } from "@/api/knowledge";

export const useKnowledgeStore = defineStore("knowledge", () => {
  const documents = ref<DocumentItem[]>([]);
  const uploading = ref(false);

  async function loadDocuments() {
    const res = await knowledgeApi.getDocuments();
    documents.value = res.documents;
  }

  async function uploadDocument(file: File) {
    uploading.value = true;
    try {
      await knowledgeApi.uploadDocument(file);
      await loadDocuments();
    } finally {
      uploading.value = false;
    }
  }

  async function removeDocument(id: number) {
    await knowledgeApi.deleteDocument(id);
    documents.value = documents.value.filter((d) => d.id !== id);
  }

  return { documents, uploading, loadDocuments, uploadDocument, removeDocument };
});