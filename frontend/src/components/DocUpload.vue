<template>
  <div class="doc-upload">
    <el-upload
      drag
      :auto-upload="false"
      :limit="1"
      :on-change="handleFile"
      accept=".pdf,.docx,.md,.txt"
      :show-file-list="false"
    >
      <el-icon class="upload-icon"><UploadFilled /></el-icon>
      <div class="upload-text">
        <p>Click or drag file here</p>
        <p class="upload-tip">Supports PDF, Word, Markdown, TXT (max 50MB)</p>
      </div>
    </el-upload>

    <div v-if="uploading" class="upload-progress">
      <el-progress :percentage="100" :indeterminate="true" />
      <span>Uploading and processing...</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { storeToRefs } from "pinia";
import { UploadFilled } from "@element-plus/icons-vue";
import { ElMessage } from "element-plus";
import { useKnowledgeStore } from "@/stores/knowledge";
import type { UploadFile } from "element-plus";

const knowledgeStore = useKnowledgeStore();
const { uploading } = storeToRefs(knowledgeStore);

const emit = defineEmits<{
  uploaded: [];
}>();

const ALLOWED_TYPES = [
  "application/pdf",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  "text/markdown",
  "text/plain",
];

async function handleFile(file: UploadFile) {
  const rawFile = file.raw;
  if (!rawFile) return;

  if (!ALLOWED_TYPES.includes(rawFile.type) && !rawFile.name.match(/\.(md|txt)$/i)) {
    ElMessage.error("Unsupported file type. Allowed: PDF, DOCX, MD, TXT");
    return;
  }

  if (rawFile.size > 50 * 1024 * 1024) {
    ElMessage.error("File too large (max 50MB)");
    return;
  }

  try {
    await knowledgeStore.uploadDocument(rawFile);
    ElMessage.success("Document uploaded and processed successfully");
    emit("uploaded");
  } catch (err) {
    ElMessage.error("Upload failed");
  }
}
</script>

<style scoped>
.doc-upload {
  margin-bottom: 16px;
}

.upload-icon {
  font-size: 48px;
  color: #409eff;
  margin-bottom: 8px;
}

.upload-text p {
  margin: 4px 0;
}

.upload-tip {
  font-size: 12px;
  color: #909399;
}

.upload-progress {
  margin-top: 12px;
  display: flex;
  align-items: center;
  gap: 12px;
  color: #909399;
  font-size: 13px;
}
</style>