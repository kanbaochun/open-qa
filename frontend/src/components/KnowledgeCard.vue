<template>
  <div class="kb-card" @click="$emit('click')">
    <div class="kb-card-header">
      <div class="kb-card-title">
        <el-icon class="kb-card-icon">
          <Folder />
        </el-icon>
        <span class="kb-card-name" :title="kb.name">{{ kb.name }}</span>
      </div>
      <div v-if="canManage" class="kb-card-actions">
        <el-button
          class="kb-card-action"
          :icon="Edit"
          text
          size="small"
          aria-label="编辑知识库"
          @click.stop="$emit('rename')"
        />
        <el-button
          class="kb-card-action"
          :icon="User"
          text
          size="small"
          aria-label="设置可见范围"
          @click.stop="$emit('visibility')"
        />
        <el-button
          class="kb-card-action kb-card-delete"
          type="danger"
          :icon="Delete"
          text
          size="small"
          aria-label="删除知识库"
          @click.stop="$emit('delete')"
        />
      </div>
    </div>
    <div class="kb-card-desc">{{ kb.description || "暂无描述" }}</div>
    <div class="kb-card-meta">
      <span class="kb-card-stat strong">
        <el-icon :size="14"><Document /></el-icon>
        {{ kb.document_count }} 个文档
      </span>
      <el-tag size="small" :type="kb.visibility_mode === 'custom' ? 'warning' : 'info'" effect="plain">
        {{ kb.visibility_mode === "custom" ? "指定账号" : "全部账号" }}
      </el-tag>
    </div>
    <div class="kb-card-footer">
      <span class="kb-card-stat">
        <el-icon :size="14"><Clock /></el-icon>
        更新于 {{ formatTime(kb.updated_at) }}
      </span>
    </div>
  </div>
</template>

<script setup lang="ts">
import {
  Folder,
  Document,
  Clock,
  Delete,
  Edit,
  User,
} from "@element-plus/icons-vue";
import type { KnowledgeBaseItem } from "@/api/knowledge";

withDefaults(defineProps<{ kb: KnowledgeBaseItem; canManage?: boolean }>(), {
  canManage: true,
});
defineEmits<{
  click: [];
  rename: [];
  visibility: [];
  delete: [];
}>();

function formatTime(iso: string): string {
  const d = new Date(iso);
  return d.toLocaleDateString("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  });
}

</script>

<style scoped>
.kb-card {
  border: 1px solid #e8eaed;
  border-radius: 8px;
  padding: 20px;
  cursor: pointer;
  transition: box-shadow 0.2s, border-color 0.2s;
  background: #fff;
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-height: 168px;
}

.kb-card:hover {
  box-shadow: 0 8px 24px rgba(31, 41, 55, 0.08);
  border-color: #409eff;
}

.kb-card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.kb-card-title {
  display: flex;
  align-items: center;
  min-width: 0;
  gap: 10px;
}

.kb-card-icon {
  flex: 0 0 auto;
  width: 36px;
  height: 36px;
  border-radius: 8px;
  background: #eef5ff;
  color: #409eff;
  font-size: 20px;
}

.kb-card-name {
  font-size: 16px;
  font-weight: 600;
  color: #1f2937;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.kb-card-desc {
  font-size: 13px;
  color: #6b7280;
  line-height: 1.6;
  overflow: hidden;
  text-overflow: ellipsis;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  flex: 1;
}

.kb-card-meta,
.kb-card-footer {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px 16px;
  font-size: 12px;
  color: #9ca3af;
}

.kb-card-stat {
  display: flex;
  align-items: center;
  gap: 4px;
  min-width: 0;
}

.kb-card-stat.strong {
  color: #4b5563;
  font-weight: 500;
}

.kb-card-actions {
  display: flex;
  align-items: center;
  flex: 0 0 auto;
  gap: 2px;
}

.kb-card-action {
  flex: 0 0 auto;
  color: #9ca3af;
}

.kb-card-action:hover {
  color: #409eff;
}

.kb-card-delete:hover {
  color: #f56c6c;
}
</style>
