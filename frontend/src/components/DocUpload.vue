<template>
  <div class="doc-upload">
    <el-upload
      drag
      :auto-upload="false"
      :on-change="handleFile"
      accept=".pdf,.doc,.docx,.docm,.ppt,.pptx,.pptm,.ofd,.odt,.rtf,.wps,.md,.txt,.markdown,.xlsx,.csv,.png,.jpg,.jpeg,.gif,.bmp,.webp,.tif,.tiff"
      multiple
      :show-file-list="false"
    >
      <el-icon class="upload-icon"><UploadFilled /></el-icon>
      <div class="upload-text">
        <p>点击或拖拽文件到此处</p>
        <p class="upload-tip">支持 PDF、Word、PowerPoint、OFD、WPS、ODT、RTF、Markdown、TXT、XLSX、CSV、图片（最大 50MB）</p>
      </div>
    </el-upload>

    <div v-if="uploading" class="upload-progress">
      <el-progress :percentage="100" :indeterminate="true" />
      <span>上传中...</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { storeToRefs } from "pinia";
import { UploadFilled } from "@element-plus/icons-vue";
import { ElMessage } from "element-plus";
import { useKnowledgeStore } from "@/stores/knowledge";
import type { UploadFile } from "element-plus";

const props = defineProps<{
  kbId: number;
}>();

const knowledgeStore = useKnowledgeStore();
const { uploading } = storeToRefs(knowledgeStore);

const emit = defineEmits<{
  uploaded: [];
}>();

const ALLOWED_TYPES = [
  "application/pdf",
  "application/msword",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  "application/vnd.ms-word.document.macroenabled.12",
  "application/vnd.ms-powerpoint",
  "application/vnd.openxmlformats-officedocument.presentationml.presentation",
  "application/vnd.ms-powerpoint.presentation.macroenabled.12",
  "application/ofd",
  "application/vnd.ms-works",
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  "text/csv",
  "application/csv",
  "text/markdown",
  "text/plain",
  "image/png",
  "image/jpeg",
  "image/gif",
  "image/bmp",
  "image/webp",
  "image/tiff",
];

async function handleFile(file: UploadFile) {
  const rawFile = file.raw;
  if (!rawFile) return;

  if (!ALLOWED_TYPES.includes(rawFile.type) && !rawFile.name.match(/\.(pdf|doc|docx|docm|ppt|pptx|pptm|ofd|wps|md|txt|markdown|xlsx|csv|png|jpg|jpeg|gif|bmp|webp|tif|tiff)$/i)) {
    ElMessage.error("不支持的文件类型。允许：PDF、DOC、DOCX、DOCM、PPT、PPTX、PPTM、OFD、WPS、MD、TXT、XLSX、CSV、图片");
    return;
  }

  if (rawFile.size > 50 * 1024 * 1024) {
    ElMessage.error("文件太大（最大 50MB）");
    return;
  }

  try {
    await knowledgeStore.uploadDocument(props.kbId, rawFile);
    ElMessage.success("文档上传成功，等待解析");
    emit("uploaded");
  } catch {
    // The axios interceptor displays the backend error detail.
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
  font-size: 14px;
  color: #606266;
}

.upload-tip {
  font-size: 12px;
  color: #909399;
}

.upload-progress {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 16px;
  font-size: 13px;
  color: #909399;
}
</style>
