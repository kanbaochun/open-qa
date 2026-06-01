<template>
  <div class="skill-page">
    <div class="developing-state">
      <el-icon class="developing-icon"><DataAnalysis /></el-icon>
      <h1>技能</h1>
      <p>正在开发中...</p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { DataAnalysis } from "@element-plus/icons-vue";
</script>

<style scoped>
.skill-page {
  width: 100%;
  height: 100%;
  box-sizing: border-box;
  padding: 32px;
  background: #f7f8fa;
  display: flex;
  align-items: center;
  justify-content: center;
}

.developing-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  width: min(420px, 100%);
  min-height: 280px;
  border: 1px dashed #d8dde6;
  border-radius: 8px;
  background: #fff;
  color: #6b7280;
}

.developing-icon {
  width: 52px;
  height: 52px;
  border-radius: 12px;
  background: #eef5ff;
  color: #409eff;
  font-size: 26px;
}

.developing-state h1 {
  margin: 0;
  color: #1f2937;
  font-size: 22px;
  font-weight: 600;
}

.developing-state p {
  margin: 0;
  font-size: 14px;
}
</style>
