<template>
  <div class="knowledge-view">
    <div class="knowledge-header">
      <h2>Knowledge Base Management</h2>
    </div>

    <DocUpload @uploaded="onUploaded" />

    <el-table :data="documents" style="width: 100%; margin-top: 20px" v-loading="loading">
      <el-table-column prop="filename" label="Filename" min-width="200" />
      <el-table-column prop="file_type" label="Type" width="100" />
      <el-table-column label="Status" width="120">
        <template #default="{ row }">
          <el-tag
            :type="statusTagType(row.status)"
            size="small"
          >
            {{ row.status }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="chunk_count" label="Chunks" width="100" />
      <el-table-column prop="created_at" label="Created" width="180">
        <template #default="{ row }">
          {{ formatDate(row.created_at) }}
        </template>
      </el-table-column>
      <el-table-column label="Actions" width="100" fixed="right">
        <template #default="{ row }">
          <el-button
            type="danger"
            :icon="Delete"
            circle
            size="small"
            @click="handleDelete(row.id)"
          />
        </template>
      </el-table-column>
    </el-table>

    <el-empty v-if="!loading && documents.length === 0" description="No documents yet" />
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { storeToRefs } from "pinia";
import { Delete } from "@element-plus/icons-vue";
import { ElMessageBox } from "element-plus";
import { useKnowledgeStore } from "@/stores/knowledge";
import DocUpload from "@/components/DocUpload.vue";

const knowledgeStore = useKnowledgeStore();
const { documents } = storeToRefs(knowledgeStore);
const loading = ref(false);

onMounted(async () => {
  loading.value = true;
  await knowledgeStore.loadDocuments();
  loading.value = false;
});

function statusTagType(status: string) {
  switch (status) {
    case "ready":
      return "success";
    case "error":
      return "danger";
    case "parsing":
      return "warning";
    default:
      return "info";
  }
}

function formatDate(dateStr: string) {
  if (!dateStr) return "";
  return new Date(dateStr).toLocaleString("zh-CN", { timeZone: "Asia/Shanghai" });
}

async function onUploaded() {
  loading.value = true;
  await knowledgeStore.loadDocuments();
  loading.value = false;
}

async function handleDelete(id: number) {
  try {
    await ElMessageBox.confirm("Delete this document?", "Confirm", {
      type: "warning",
    });
    await knowledgeStore.removeDocument(id);
  } catch {
    // cancelled
  }
}
</script>

<style scoped>
.knowledge-view {
  padding: 24px;
  height: 100%;
  overflow-y: auto;
}

.knowledge-header {
  margin-bottom: 20px;
}

.knowledge-header h2 {
  margin: 0;
  font-size: 20px;
  color: #303133;
}
</style>