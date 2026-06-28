<template>
  <div class="permission-page">
    <header class="page-header">
      <div>
        <h1>菜单权限</h1>
        <p>配置角色的页面、按钮权限和数据范围。</p>
      </div>
      <el-button v-if="authStore.hasPermission('role:create')" type="primary" :icon="Plus" @click="openCreateRole">
        新增角色
      </el-button>
    </header>

    <main class="permission-layout">
      <section class="role-panel">
        <div class="panel-toolbar">
          <el-input v-model="keyword" :prefix-icon="Search" clearable placeholder="搜索角色名称或编码" />
        </div>
        <div v-loading="loading" class="role-list">
          <button
            v-for="role in filteredRoles"
            :key="role.id"
            class="role-item"
            :class="{ active: activeRole?.id === role.id }"
            type="button"
            @click="selectRole(role)"
          >
            <span class="role-main">
              <strong>{{ role.roleName }}</strong>
              <small>{{ role.roleCode }}</small>
            </span>
            <span class="role-meta">
              <el-tag v-if="role.roleType === 'SUPER_ADMIN'" size="small" type="danger">内置</el-tag>
              <el-tag v-else size="small" effect="plain">{{ role.userCount }} 人</el-tag>
            </span>
          </button>
          <div v-if="!loading && filteredRoles.length === 0" class="empty-tip">暂无匹配角色</div>
        </div>
      </section>

      <section class="detail-panel" v-if="activeRole">
        <div class="detail-head">
          <div>
            <h2>{{ activeRole.roleName }}</h2>
            <p>{{ activeRole.description || "暂无描述" }}</p>
          </div>
          <div class="detail-actions">
            <el-switch
              :model-value="activeRole.status"
              :disabled="activeRole.isBuiltin || !authStore.hasPermission('role:update')"
              inline-prompt
              active-text="启用"
              inactive-text="停用"
              @change="(value) => toggleRoleStatus(Boolean(value))"
            />
            <el-button
              v-if="authStore.hasPermission('role:update')"
              :icon="EditPen"
              @click="openEditRole(activeRole)"
            >
              编辑
            </el-button>
            <el-button
              v-if="authStore.hasPermission('role:delete') && !activeRole.isBuiltin"
              type="danger"
              :icon="Delete"
              @click="deleteActiveRole"
            >
              删除
            </el-button>
          </div>
        </div>

        <div class="detail-grid">
          <section class="permission-section">
            <div class="section-head">
              <div>
                <h3>菜单与按钮权限</h3>
                <p>页面入口和操作按钮共用同一棵权限树。</p>
              </div>
              <el-button
                v-if="authStore.hasPermission('role:menus:update')"
                type="primary"
                :loading="savingMenus"
                :disabled="activeRole.isBuiltin"
                @click="saveMenus"
              >
                保存菜单
              </el-button>
            </div>
            <el-tree
              ref="menuTreeRef"
              class="menu-tree"
              :data="menuTree"
              node-key="id"
              show-checkbox
              default-expand-all
              :props="treeProps"
              :default-checked-keys="activeRole.menuIds"
              :check-strictly="false"
              :disabled="activeRole.isBuiltin"
            />
          </section>

          <section class="permission-section">
            <div class="section-head">
              <div>
                <h3>数据权限</h3>
                <p>第一期支持全部、本人和自定义范围。</p>
              </div>
              <el-button
                v-if="authStore.hasPermission('role:data-scope:update')"
                type="primary"
                :loading="savingScope"
                :disabled="activeRole.isBuiltin"
                @click="saveDataScope"
              >
                保存范围
              </el-button>
            </div>
            <el-radio-group v-model="scopeForm.scopeType" :disabled="activeRole.isBuiltin">
              <el-radio-button label="ALL">全部数据</el-radio-button>
              <el-radio-button label="SELF">仅本人数据</el-radio-button>
              <el-radio-button label="CUSTOM">指定范围</el-radio-button>
            </el-radio-group>
            <el-form label-position="top" class="scope-form">
              <el-form-item label="指定机器人 ID">
                <el-input
                  v-model="scopeForm.robotIds"
                  :disabled="activeRole.isBuiltin || scopeForm.scopeType !== 'CUSTOM'"
                  placeholder="例如：1001,1002,1003"
                />
              </el-form-item>
              <el-form-item label="指定项目 ID">
                <el-input
                  v-model="scopeForm.projectIds"
                  :disabled="activeRole.isBuiltin || scopeForm.scopeType !== 'CUSTOM'"
                  placeholder="例如：2001,2002"
                />
              </el-form-item>
            </el-form>
          </section>
        </div>
      </section>

      <section v-else class="detail-panel empty-detail">
        <el-empty description="请选择一个角色" />
      </section>
    </main>

    <el-drawer v-model="roleDrawerVisible" :title="editingRole ? '编辑角色' : '新增角色'" size="480px">
      <el-form label-position="top">
        <el-form-item label="角色编码">
          <el-input
            v-model="roleForm.roleCode"
            :disabled="Boolean(editingRole)"
            maxlength="64"
            placeholder="例如：ROBOT_OPERATOR"
          />
        </el-form-item>
        <el-form-item label="角色名称">
          <el-input v-model="roleForm.roleName" maxlength="64" placeholder="请输入角色名称" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="roleForm.description" type="textarea" :rows="3" maxlength="255" placeholder="可选" />
        </el-form-item>
        <el-form-item label="状态">
          <el-switch v-model="roleForm.status" :disabled="editingRole?.isBuiltin" active-text="启用" inactive-text="停用" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="roleDrawerVisible = false">取消</el-button>
        <el-button type="primary" :loading="savingRole" :disabled="!canSaveRole" @click="saveRole">保存</el-button>
      </template>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, reactive, ref } from "vue";
import { Delete, EditPen, Plus, Search } from "@element-plus/icons-vue";
import { ElMessage, ElMessageBox } from "element-plus";
import * as adminApi from "@/api/admin";
import type { AdminRole } from "@/api/admin";
import type { MenuNode } from "@/api/auth";
import { useAuthStore } from "@/stores/auth";

const authStore = useAuthStore();
const roles = ref<AdminRole[]>([]);
const menuTree = ref<MenuNode[]>([]);
const activeRole = ref<AdminRole | null>(null);
const loading = ref(false);
const keyword = ref("");
const roleDrawerVisible = ref(false);
const editingRole = ref<AdminRole | null>(null);
const savingRole = ref(false);
const savingMenus = ref(false);
const savingScope = ref(false);
const menuTreeRef = ref();

const treeProps = {
  label: "menuName",
  children: "children",
};

const roleForm = reactive({
  roleCode: "",
  roleName: "",
  description: "",
  status: true,
});

const scopeForm = reactive({
  scopeType: "SELF" as "ALL" | "SELF" | "CUSTOM",
  robotIds: "",
  projectIds: "",
});

const filteredRoles = computed(() => {
  const kw = keyword.value.trim().toLowerCase();
  if (!kw) return roles.value;
  return roles.value.filter((role) =>
    [role.roleName, role.roleCode, role.description].filter(Boolean).some((item) =>
      String(item).toLowerCase().includes(kw)
    )
  );
});

const canSaveRole = computed(() =>
  Boolean(/^[A-Za-z0-9_]{2,64}$/.test(roleForm.roleCode.trim()) && roleForm.roleName.trim())
);

onMounted(loadData);

async function loadData() {
  loading.value = true;
  try {
    const [roleRows, treeRows] = await Promise.all([adminApi.getRoles(), adminApi.getMenuTree()]);
    roles.value = roleRows;
    menuTree.value = treeRows;
    if (!activeRole.value && roleRows.length) {
      selectRole(roleRows[0]);
    } else if (activeRole.value) {
      const refreshed = roleRows.find((role) => role.id === activeRole.value?.id) || null;
      if (refreshed) selectRole(refreshed);
    }
  } finally {
    loading.value = false;
  }
}

async function selectRole(role: AdminRole) {
  activeRole.value = role;
  syncScope(role);
  await nextTick();
  menuTreeRef.value?.setCheckedKeys(role.menuIds || []);
}

function syncScope(role: AdminRole) {
  scopeForm.scopeType = role.dataScope?.scopeType || "SELF";
  const config = role.dataScope?.scopeConfig || {};
  scopeForm.robotIds = Array.isArray(config.robotIds) ? config.robotIds.join(",") : "";
  scopeForm.projectIds = Array.isArray(config.projectIds) ? config.projectIds.join(",") : "";
}

function openCreateRole() {
  editingRole.value = null;
  roleForm.roleCode = "";
  roleForm.roleName = "";
  roleForm.description = "";
  roleForm.status = true;
  roleDrawerVisible.value = true;
}

function openEditRole(role: AdminRole) {
  editingRole.value = role;
  roleForm.roleCode = role.roleCode;
  roleForm.roleName = role.roleName;
  roleForm.description = role.description || "";
  roleForm.status = role.status;
  roleDrawerVisible.value = true;
}

async function saveRole() {
  if (!canSaveRole.value) return;
  savingRole.value = true;
  try {
    const payload = {
      roleCode: roleForm.roleCode.trim().toUpperCase(),
      roleName: roleForm.roleName.trim(),
      description: roleForm.description.trim() || null,
      status: roleForm.status,
    };
    const saved = editingRole.value
      ? await adminApi.updateRole(editingRole.value.id, payload)
      : await adminApi.createRole(payload);
    upsertRole(saved);
    await selectRole(saved);
    roleDrawerVisible.value = false;
    ElMessage.success("角色已保存");
  } finally {
    savingRole.value = false;
  }
}

async function toggleRoleStatus(status: boolean) {
  if (!activeRole.value) return;
  const saved = await adminApi.updateRole(activeRole.value.id, {
    roleCode: activeRole.value.roleCode,
    roleName: activeRole.value.roleName,
    description: activeRole.value.description || null,
    status,
  });
  upsertRole(saved);
  await selectRole(saved);
}

async function deleteActiveRole() {
  if (!activeRole.value) return;
  await ElMessageBox.confirm(`确定删除角色「${activeRole.value.roleName}」？`, "删除角色", { type: "warning" });
  await adminApi.deleteRole(activeRole.value.id);
  roles.value = roles.value.filter((role) => role.id !== activeRole.value?.id);
  activeRole.value = roles.value[0] || null;
  if (activeRole.value) await selectRole(activeRole.value);
  ElMessage.success("角色已删除");
}

async function saveMenus() {
  if (!activeRole.value) return;
  savingMenus.value = true;
  try {
    const checked = menuTreeRef.value?.getCheckedKeys(false) || [];
    const halfChecked = menuTreeRef.value?.getHalfCheckedKeys() || [];
    const saved = await adminApi.updateRoleMenus(activeRole.value.id, [...checked, ...halfChecked]);
    upsertRole(saved);
    await selectRole(saved);
    ElMessage.success("菜单权限已保存");
  } finally {
    savingMenus.value = false;
  }
}

async function saveDataScope() {
  if (!activeRole.value) return;
  savingScope.value = true;
  try {
    const saved = await adminApi.updateRoleDataScope(activeRole.value.id, {
      scopeType: scopeForm.scopeType,
      scopeConfig:
        scopeForm.scopeType === "CUSTOM"
          ? { robotIds: parseIds(scopeForm.robotIds), projectIds: parseIds(scopeForm.projectIds) }
          : {},
    });
    upsertRole(saved);
    await selectRole(saved);
    ElMessage.success("数据权限已保存");
  } finally {
    savingScope.value = false;
  }
}

function parseIds(value: string) {
  return value
    .split(/[,，\s]+/)
    .map((item) => item.trim())
    .filter(Boolean)
    .map((item) => Number(item))
    .filter((item) => Number.isFinite(item));
}

function upsertRole(role: AdminRole) {
  const index = roles.value.findIndex((item) => item.id === role.id);
  if (index >= 0) roles.value[index] = role;
  else roles.value.unshift(role);
}
</script>

<style scoped>
.permission-page {
  height: 100%;
  padding: 28px;
  overflow: hidden;
  box-sizing: border-box;
  background: #f6f8fb;
}

.page-header,
.detail-head,
.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.page-header {
  margin-bottom: 16px;
}

.page-header h1,
.detail-head h2,
.section-head h3 {
  margin: 0;
  color: #111827;
}

.page-header h1 {
  font-size: 24px;
}

.page-header p,
.detail-head p,
.section-head p {
  margin: 6px 0 0;
  color: #64748b;
  font-size: 13px;
}

.permission-layout {
  display: grid;
  grid-template-columns: 320px minmax(0, 1fr);
  gap: 16px;
  height: calc(100% - 72px);
}

.role-panel,
.detail-panel,
.permission-section {
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  background: #ffffff;
}

.role-panel {
  display: flex;
  min-height: 0;
  flex-direction: column;
}

.panel-toolbar {
  padding: 14px;
  border-bottom: 1px solid #eef2f7;
}

.role-list {
  min-height: 0;
  overflow-y: auto;
  padding: 8px;
}

.role-item {
  display: flex;
  width: 100%;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 6px;
  padding: 12px;
  border: 1px solid transparent;
  border-radius: 8px;
  background: transparent;
  color: #334155;
  text-align: left;
  cursor: pointer;
}

.role-item:hover,
.role-item.active {
  border-color: #bfdbfe;
  background: #eff6ff;
}

.role-main {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 4px;
}

.role-main strong,
.role-main small {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.role-main small,
.empty-tip {
  color: #64748b;
}

.detail-panel {
  min-width: 0;
  min-height: 0;
  overflow-y: auto;
  padding: 18px;
}

.empty-detail {
  display: grid;
  place-items: center;
}

.detail-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.detail-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.1fr) minmax(360px, 0.9fr);
  gap: 16px;
  margin-top: 16px;
}

.permission-section {
  padding: 16px;
}

.menu-tree {
  margin-top: 12px;
  max-height: calc(100vh - 310px);
  overflow-y: auto;
}

.scope-form {
  margin-top: 18px;
}

@media (max-width: 1100px) {
  .permission-layout,
  .detail-grid {
    grid-template-columns: 1fr;
  }

  .permission-page {
    overflow-y: auto;
  }
}
</style>
