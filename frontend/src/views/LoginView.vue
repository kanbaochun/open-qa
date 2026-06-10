<template>
  <div class="login-page">
    <div class="login-orbit orbit-one" />
    <div class="login-orbit orbit-two" />
    <section class="login-panel">
      <div class="login-brand">
        <div class="brand-icon">
          <el-icon><ChatDotRound /></el-icon>
        </div>
        <div>
          <span class="brand-kicker">Knowledge AI Console</span>
          <h1>智能问答后台管理</h1>
          <p>登录后管理知识库、机器人、服务数据与智能问答能力</p>
        </div>
      </div>

      <el-form
        ref="formRef"
        :model="form"
        :rules="rules"
        label-position="top"
        @submit.prevent="handleLogin"
      >
        <el-form-item label="用户名" prop="username">
          <el-input
            v-model="form.username"
            size="large"
            autocomplete="username"
            placeholder="请输入用户名"
            @keyup.enter="handleLogin"
          />
        </el-form-item>
        <el-form-item label="密码" prop="password">
          <el-input
            v-model="form.password"
            size="large"
            type="password"
            show-password
            autocomplete="current-password"
            placeholder="请输入密码"
            @keyup.enter="handleLogin"
          />
        </el-form-item>
        <el-button
          class="login-button"
          type="primary"
          size="large"
          :loading="loading"
          @click="handleLogin"
        >
          登录
        </el-button>
      </el-form>
    </section>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { ElMessage, type FormInstance, type FormRules } from "element-plus";
import { ChatDotRound } from "@element-plus/icons-vue";
import { useAuthStore } from "@/stores/auth";

const route = useRoute();
const router = useRouter();
const authStore = useAuthStore();
const formRef = ref<FormInstance>();
const loading = ref(false);

const form = reactive({
  username: "",
  password: "",
});

const rules: FormRules = {
  username: [{ required: true, message: "请输入用户名", trigger: "blur" }],
  password: [{ required: true, message: "请输入密码", trigger: "blur" }],
};

async function handleLogin() {
  const valid = await formRef.value?.validate().catch(() => false);
  if (!valid) return;

  loading.value = true;
  try {
    await authStore.login(form.username, form.password);
    ElMessage.success("登录成功");
    const redirect = typeof route.query.redirect === "string" ? route.query.redirect : "/chat";
    await router.replace(redirect);
  } catch {
    // The axios interceptor displays the backend error detail.
  } finally {
    loading.value = false;
  }
}
</script>

<style scoped>
.login-page {
  position: relative;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  min-height: 100%;
  padding: 24px;
  box-sizing: border-box;
  background:
    linear-gradient(90deg, rgba(125, 211, 252, 0.08) 1px, transparent 1px),
    linear-gradient(180deg, rgba(125, 211, 252, 0.07) 1px, transparent 1px),
    radial-gradient(circle at 18% 18%, rgba(34, 211, 238, 0.28), transparent 30%),
    radial-gradient(circle at 82% 78%, rgba(139, 92, 246, 0.24), transparent 28%),
    linear-gradient(135deg, #07111f 0%, #10213a 48%, #06151f 100%);
  background-size: 34px 34px, 34px 34px, auto, auto, auto;
}

.login-orbit {
  position: absolute;
  border: 1px solid rgba(125, 211, 252, 0.2);
  border-radius: 999px;
  pointer-events: none;
}

.orbit-one {
  width: 520px;
  height: 520px;
  left: -160px;
  top: -180px;
  box-shadow: inset 0 0 60px rgba(34, 211, 238, 0.08);
}

.orbit-two {
  width: 360px;
  height: 360px;
  right: -90px;
  bottom: -100px;
  box-shadow: inset 0 0 70px rgba(139, 92, 246, 0.1);
}

.login-panel {
  position: relative;
  z-index: 1;
  width: 100%;
  max-width: 460px;
  padding: 32px;
  box-sizing: border-box;
  border: 1px solid rgba(125, 211, 252, 0.24);
  border-radius: 8px;
  background: rgba(8, 19, 35, 0.82);
  box-shadow: 0 28px 80px rgba(0, 0, 0, 0.32), inset 0 1px 0 rgba(255, 255, 255, 0.08);
  backdrop-filter: blur(16px);
}

.login-brand {
  display: flex;
  align-items: flex-start;
  gap: 14px;
  margin-bottom: 28px;
}

.brand-icon {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 48px;
  height: 48px;
  border-radius: 8px;
  background: linear-gradient(135deg, #10b981, #2563eb 55%, #8b5cf6);
  color: #fff;
  font-size: 24px;
  box-shadow: 0 0 32px rgba(34, 211, 238, 0.28);
}

.brand-kicker {
  display: block;
  margin-bottom: 5px;
  color: #7dd3fc;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.7px;
  text-transform: uppercase;
}

.login-brand h1 {
  margin: 0;
  color: #f8fbff;
  font-size: 25px;
  font-weight: 760;
}

.login-brand p {
  margin: 6px 0 0;
  color: #9fb1ca;
  font-size: 14px;
  line-height: 1.55;
}

.login-button {
  width: 100%;
  margin-top: 4px;
  border: 0;
  background: linear-gradient(135deg, #10b981, #2563eb 55%, #7c3aed);
  box-shadow: 0 14px 30px rgba(37, 99, 235, 0.26);
}

.login-panel :deep(.el-form-item__label) {
  color: #cbd8ea;
}

.login-panel :deep(.el-input__wrapper) {
  border: 1px solid rgba(125, 211, 252, 0.18);
  background: rgba(15, 23, 42, 0.68);
  box-shadow: none;
}

.login-panel :deep(.el-input__inner) {
  color: #f8fbff;
}

.login-panel :deep(.el-input__inner::placeholder) {
  color: #6f819c;
}

</style>
