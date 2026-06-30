<template>
  <div class="admin-page">
    <header class="page-header">
      <div>
        <h1>账号管理</h1>
        <p>维护后台登录账号、角色绑定与账号状态。</p>
      </div>
      <el-button v-if="authStore.hasPermission('account:create')" type="primary" :icon="Plus" @click="openCreate">
        新增账号
      </el-button>
    </header>

    <section class="toolbar">
      <el-input v-model="keyword" :prefix-icon="Search" clearable placeholder="搜索账号、姓名、手机或邮箱" />
      <el-segmented v-model="statusFilter" :options="statusOptions" />
    </section>

    <el-table v-loading="loading" :data="filteredUsers" class="admin-table" height="calc(100vh - 210px)">
      <el-table-column prop="username" label="账号" min-width="150">
        <template #default="{ row }">
          <div class="primary-cell">
            <span>{{ row.username }}</span>
            <el-tag v-if="row.isBuiltinAdmin" size="small" type="danger">内置</el-tag>
          </div>
        </template>
      </el-table-column>
      <el-table-column prop="displayName" label="姓名/昵称" min-width="140" />
      <el-table-column label="角色" min-width="220">
        <template #default="{ row }">
          <el-tag v-for="role in row.roleNames" :key="role" class="role-tag" size="small">{{ role }}</el-tag>
          <span v-if="row.roleNames.length === 0" class="muted">未分配</span>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="110">
        <template #default="{ row }">
          <el-tag :type="row.status ? 'success' : 'info'" effect="plain">
            {{ row.status ? "启用" : "禁用" }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="初始密码" width="120">
        <template #default="{ row }">
          <el-tag :type="row.passwordChanged ? 'success' : 'warning'" effect="plain">
            {{ row.passwordChanged ? "已修改" : "待修改" }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="phone" label="手机" min-width="130" />
      <el-table-column prop="email" label="邮箱" min-width="180" />
      <el-table-column label="最后登录" min-width="170">
        <template #default="{ row }">{{ formatDate(row.lastLoginAt) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="260" fixed="right">
        <template #default="{ row }">
          <el-button
            v-if="authStore.hasPermission('account:update')"
            link
            type="primary"
            :icon="EditPen"
            @click="openEdit(row)"
          >
            编辑
          </el-button>
          <el-button
            v-if="authStore.hasPermission('account:reset-password')"
            link
            type="primary"
            :icon="Key"
            @click="handleResetPassword(row)"
          >
            重置
          </el-button>
          <el-button
            v-if="authStore.hasPermission('account:update') && !row.isBuiltinAdmin"
            link
            :type="row.status ? 'warning' : 'success'"
            @click="toggleStatus(row)"
          >
            {{ row.status ? "禁用" : "启用" }}
          </el-button>
          <el-button
            v-if="authStore.hasPermission('account:delete') && !row.isBuiltinAdmin"
            link
            type="danger"
            :icon="Delete"
            @click="handleDelete(row)"
          >
            删除
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-drawer v-model="drawerVisible" :title="editingUser ? '编辑账号' : '新增账号'" size="520px">
      <el-form label-position="top">
        <el-form-item v-if="!editingUser" label="账号">
          <el-input v-model="form.username" maxlength="32" placeholder="4-32 位数字或字母" />
        </el-form-item>
        <el-form-item label="姓名/昵称">
          <el-input v-model="form.displayName" maxlength="64" placeholder="请输入姓名或昵称" />
        </el-form-item>
        <el-form-item label="手机">
          <el-input v-model="form.phone" maxlength="32" placeholder="可选" />
        </el-form-item>
        <el-form-item label="邮箱">
          <el-input v-model="form.email" maxlength="128" placeholder="可选" />
        </el-form-item>
        <el-form-item label="角色">
          <el-select v-model="form.roleIds" multiple filterable collapse-tags collapse-tags-tooltip placeholder="请选择角色">
            <el-option v-for="role in roles" :key="role.id" :label="role.roleName" :value="role.id">
              <span>{{ role.roleName }}</span>
              <span class="option-code">{{ role.roleCode }}</span>
            </el-option>
          </el-select>
        </el-form-item>
        <el-form-item label="状态">
          <el-switch
            v-model="form.status"
            :disabled="editingUser?.isBuiltinAdmin"
            active-text="启用"
            inactive-text="禁用"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="drawerVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" :disabled="!canSave" @click="handleSave">保存</el-button>
      </template>
    </el-drawer>

    <el-dialog v-model="passwordDialogVisible" title="初始密码" width="420px" align-center>
      <div class="password-result">
        <span>{{ generatedPassword }}</span>
        <el-button :icon="CopyDocument" @click="copyPassword">复制</el-button>
      </div>
      <p class="dialog-hint">密码仅本次展示，请及时交付给账号使用人并提醒登录后修改。</p>
      <template #footer>
        <el-button type="primary" @click="passwordDialogVisible = false">知道了</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { CopyDocument, Delete, EditPen, Key, Plus, Search } from "@element-plus/icons-vue";
import { ElMessage, ElMessageBox } from "element-plus";
import * as adminApi from "@/api/admin";
import type { AdminRole, AdminUser } from "@/api/admin";
import { useAuthStore } from "@/stores/auth";
import { copyText } from "@/utils/clipboard";

const authStore = useAuthStore();
const users = ref<AdminUser[]>([]);
const roles = ref<AdminRole[]>([]);
const loading = ref(false);
const saving = ref(false);
const drawerVisible = ref(false);
const passwordDialogVisible = ref(false);
const generatedPassword = ref("");
const editingUser = ref<AdminUser | null>(null);
const keyword = ref("");
const statusFilter = ref("all");

const statusOptions = [
  { label: "全部", value: "all" },
  { label: "启用", value: "enabled" },
  { label: "禁用", value: "disabled" },
];

const form = reactive({
  username: "",
  displayName: "",
  phone: "",
  email: "",
  roleIds: [] as number[],
  status: true,
});

const canSave = computed(() => {
  const usernameOk = editingUser.value || /^[A-Za-z0-9]{4,32}$/.test(form.username);
  return Boolean(usernameOk);
});

const filteredUsers = computed(() => {
  const kw = keyword.value.trim().toLowerCase();
  return users.value.filter((user) => {
    const statusMatched =
      statusFilter.value === "all" ||
      (statusFilter.value === "enabled" && user.status) ||
      (statusFilter.value === "disabled" && !user.status);
    if (!statusMatched) return false;
    if (!kw) return true;
    return [user.username, user.displayName, user.phone, user.email, user.roleNames.join(",")]
      .filter(Boolean)
      .some((item) => String(item).toLowerCase().includes(kw));
  });
});

onMounted(loadData);

async function loadData() {
  loading.value = true;
  try {
    const [userRows, roleRows] = await Promise.all([adminApi.getUsers(), adminApi.getRoles()]);
    users.value = userRows;
    roles.value = roleRows;
  } finally {
    loading.value = false;
  }
}

function resetForm() {
  editingUser.value = null;
  form.username = "";
  form.displayName = "";
  form.phone = "";
  form.email = "";
  form.roleIds = [];
  form.status = true;
}

function openCreate() {
  resetForm();
  drawerVisible.value = true;
}

function openEdit(user: AdminUser) {
  editingUser.value = user;
  form.username = user.username;
  form.displayName = user.displayName || "";
  form.phone = user.phone || "";
  form.email = user.email || "";
  form.roleIds = [...user.roleIds];
  form.status = user.status;
  drawerVisible.value = true;
}

async function handleSave() {
  if (!canSave.value) return;
  saving.value = true;
  try {
    const payload = {
      displayName: form.displayName.trim() || null,
      phone: form.phone.trim() || null,
      email: form.email.trim() || null,
      roleIds: form.roleIds,
      status: form.status,
    };
    if (editingUser.value) {
      const saved = await adminApi.updateUser(editingUser.value.id, payload);
      upsertUser(saved);
      ElMessage.success("账号已更新");
    } else {
      const created = await adminApi.createUser({ ...payload, username: form.username.trim() });
      upsertUser(created.user);
      generatedPassword.value = created.initialPassword;
      passwordDialogVisible.value = true;
      ElMessage.success("账号已创建");
    }
    drawerVisible.value = false;
  } finally {
    saving.value = false;
  }
}

async function toggleStatus(user: AdminUser) {
  const saved = user.status ? await adminApi.disableUser(user.id) : await adminApi.enableUser(user.id);
  upsertUser(saved);
  ElMessage.success(user.status ? "账号已禁用" : "账号已启用");
}

async function handleResetPassword(user: AdminUser) {
  await ElMessageBox.confirm(`确定重置账号「${user.username}」的密码？旧密码将立即失效。`, "重置密码", {
    type: "warning",
  });
  const res = await adminApi.resetPassword(user.id);
  generatedPassword.value = res.initialPassword;
  passwordDialogVisible.value = true;
  await loadData();
}

async function handleDelete(user: AdminUser) {
  await ElMessageBox.confirm(`确定删除账号「${user.username}」？`, "删除账号", { type: "warning" });
  await adminApi.deleteUser(user.id);
  users.value = users.value.filter((item) => item.id !== user.id);
  ElMessage.success("账号已删除");
}

function upsertUser(user: AdminUser) {
  const index = users.value.findIndex((item) => item.id === user.id);
  if (index >= 0) users.value[index] = user;
  else users.value.unshift(user);
}

async function copyPassword() {
  try {
    await copyText(generatedPassword.value);
    ElMessage.success("已复制");
  } catch {
    ElMessage.error("复制失败，请手动选择密码复制");
  }
}

function formatDate(value?: string | null) {
  if (!value) return "-";
  return new Date(value).toLocaleString("zh-CN", { timeZone: "Asia/Shanghai", hour12: false });
}
</script>

<style scoped>
.admin-page {
  height: 100%;
  padding: 28px;
  overflow: hidden;
  box-sizing: border-box;
  background: #f6f8fb;
}

.page-header,
.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.page-header {
  margin-bottom: 16px;
}

.page-header h1 {
  margin: 0;
  color: #111827;
  font-size: 24px;
}

.page-header p {
  margin: 6px 0 0;
  color: #64748b;
}

.toolbar {
  margin-bottom: 14px;
}

.toolbar .el-input {
  max-width: 360px;
}

.admin-table {
  border: 1px solid #e5e7eb;
  border-radius: 8px;
}

.primary-cell {
  display: flex;
  align-items: center;
  gap: 8px;
  font-weight: 650;
}

.role-tag {
  margin: 2px 4px 2px 0;
}

.muted,
.dialog-hint {
  color: #64748b;
  font-size: 13px;
}

.option-code {
  float: right;
  margin-left: 18px;
  color: #94a3b8;
  font-size: 12px;
}

.password-result {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px;
  border: 1px solid #dbeafe;
  border-radius: 8px;
  background: #eff6ff;
}

.password-result span {
  color: #0f172a;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 20px;
  font-weight: 760;
  letter-spacing: 0.5px;
}
</style>
