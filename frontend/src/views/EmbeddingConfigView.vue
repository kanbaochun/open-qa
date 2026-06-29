<template>
  <div class="embedding-config-page">
    <header class="page-header">
      <div>
        <button type="button" class="back-link" @click="router.push('/knowledge')">
          知识库管理
        </button>
        <h1>向量化模型配置</h1>
        <p>配置知识库文档切片和检索时使用的向量化模型。</p>
      </div>
      <el-button @click="loadConfig" :loading="loading">刷新</el-button>
    </header>

    <section class="config-panel" v-loading="loading">
      <el-form label-position="top" @submit.prevent>
        <el-form-item label="模型协议">
          <el-select v-model="form.protocol" placeholder="请选择模型协议">
            <el-option label="OpenAI 兼容协议" value="openai" />
          </el-select>
        </el-form-item>
        <el-form-item label="模型地址">
          <el-input
            v-model="form.base_url"
            maxlength="1000"
            placeholder="例如：https://dashscope.aliyuncs.com/compatible-mode/v1"
          />
        </el-form-item>
        <el-form-item label="模型名称">
          <el-input
            v-model="form.model"
            maxlength="200"
            placeholder="例如：text-embedding-v4"
          />
        </el-form-item>
        <el-form-item label="模型 Key">
          <el-input
            v-model="form.api_key"
            type="password"
            maxlength="1000"
            show-password
            placeholder="请输入模型访问 Key"
          />
        </el-form-item>
      </el-form>

      <div class="config-actions">
        <el-button @click="router.push('/knowledge')">取消</el-button>
        <el-button
          type="primary"
          :loading="saving"
          :disabled="!canSave"
          @click="saveConfig"
        >
          保存配置
        </el-button>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { useRouter } from "vue-router";
import { ElMessage } from "element-plus";
import {
  getEmbeddingModelConfig,
  updateEmbeddingModelConfig,
  type EmbeddingModelConfig,
} from "@/api/knowledge";

const router = useRouter();
const loading = ref(false);
const saving = ref(false);
const form = reactive<EmbeddingModelConfig>({
  protocol: "openai",
  base_url: "",
  model: "",
  api_key: "",
});

const canSave = computed(() => {
  return Boolean(form.protocol.trim() && form.base_url.trim() && form.model.trim());
});

onMounted(() => {
  loadConfig();
});

async function loadConfig() {
  loading.value = true;
  try {
    const config = await getEmbeddingModelConfig();
    form.protocol = config.protocol || "openai";
    form.base_url = config.base_url || "";
    form.model = config.model || "";
    form.api_key = config.api_key || "";
  } catch (e) {
    const message = e instanceof Error ? e.message : "向量化模型配置加载失败";
    ElMessage.error(message);
  } finally {
    loading.value = false;
  }
}

async function saveConfig() {
  if (!canSave.value) return;
  saving.value = true;
  try {
    const saved = await updateEmbeddingModelConfig({
      protocol: form.protocol.trim() || "openai",
      base_url: form.base_url.trim(),
      model: form.model.trim(),
      api_key: form.api_key.trim(),
    });
    form.protocol = saved.protocol;
    form.base_url = saved.base_url;
    form.model = saved.model;
    form.api_key = saved.api_key;
    ElMessage.success("向量化模型配置已保存");
  } catch (e) {
    const message = e instanceof Error ? e.message : "向量化模型配置保存失败";
    ElMessage.error(message);
  } finally {
    saving.value = false;
  }
}
</script>

<style scoped>
.embedding-config-page {
  min-height: 100%;
  box-sizing: border-box;
  padding: 32px;
  overflow-y: auto;
  background: #f7f8fa;
}

.page-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 20px;
  margin-bottom: 20px;
}

.back-link {
  margin: 0 0 10px;
  padding: 0;
  border: none;
  background: transparent;
  color: #2563eb;
  font-size: 13px;
  cursor: pointer;
}

.page-header h1 {
  margin: 0;
  color: #1f2937;
  font-size: 24px;
  font-weight: 600;
}

.page-header p {
  margin: 8px 0 0;
  color: #6b7280;
  font-size: 14px;
}

.config-panel {
  max-width: 760px;
  padding: 24px;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  background: #fff;
}

.config-panel :deep(.el-select) {
  width: 100%;
}

.config-actions {
  display: flex;
  justify-content: flex-end;
  gap: 12px;
  padding-top: 8px;
}
</style>
