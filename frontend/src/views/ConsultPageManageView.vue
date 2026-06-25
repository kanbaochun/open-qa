<template>
  <div class="robot-manage-page">
    <header class="page-header">
      <div>
        <h1>{{ currentView === "list" ? "机器人管理" : activeRobot?.name || "机器人配置" }}</h1>
        <p>
          {{
            currentView === "list"
              ? "管理对外咨询机器人，点击机器人进入配置页面。"
              : "配置机器人知识库、页面展示和咨询模块。"
          }}
        </p>
      </div>
      <div v-if="currentView === 'list'" class="header-actions">
        <el-input
          v-model="searchKeyword"
          placeholder="搜索机器人名称或品牌"
          :prefix-icon="Search"
          clearable
        />
        <el-button type="primary" :icon="Plus" @click="addRobot">新建机器人</el-button>
      </div>
      <div v-else class="header-actions">
        <el-button @click="backToList">返回列表</el-button>
        <el-button type="primary" :loading="saving" @click="handleSave">保存配置</el-button>
      </div>
    </header>

    <div v-if="loading" class="loading-state">
      <el-icon :size="24" class="is-loading"><Loading /></el-icon>
      <span>加载中...</span>
    </div>

    <div v-else-if="currentView === 'list'">
      <div v-if="filteredRobots.length === 0" class="empty-state">
        <el-icon :size="52" color="#c0c4cc"><Management /></el-icon>
        <h2>{{ searchKeyword ? "没有找到匹配的机器人" : "还没有机器人" }}</h2>
        <p>{{ searchKeyword ? "尝试更换关键词或清空搜索条件" : "新建机器人后即可配置咨询页和知识库" }}</p>
        <el-button v-if="searchKeyword" text type="primary" @click="searchKeyword = ''">清空搜索</el-button>
        <el-button v-else type="primary" :icon="Plus" @click="addRobot">新建机器人</el-button>
      </div>

      <div v-else class="robot-grid">
        <article
          v-for="robot in filteredRobots"
          :key="robot.id"
          class="robot-card"
          tabindex="0"
          @click="openRobot(robot.id)"
          @keydown.enter="openRobot(robot.id)"
        >
          <div class="robot-card-head">
            <div class="robot-card-logo">
              <img v-if="robot.brand.logoUrl" :src="robot.brand.logoUrl" alt="机器人 Logo" />
              <span v-else>{{ robot.brand.logoText || robot.brand.name.slice(0, 1) || "机" }}</span>
            </div>
            <div class="robot-card-title">
              <h2>{{ robot.name || robot.brand.name || "未命名机器人" }}</h2>
              <p class="robot-card-id">ID：{{ robot.id }}</p>
              <p>{{ robot.brand.subtitle || "暂无副标题" }}</p>
            </div>
          </div>
          <div class="robot-card-stats">
            <span>{{ robot.knowledgeBaseIds.length }} 个知识库</span>
            <span>{{ robot.questions.length }} 个常见问题</span>
            <span>{{ robot.tools.length }} 个工具</span>
          </div>
          <div class="robot-card-footer">
            <div class="robot-tags">
              <el-tag :type="robot.enabled ? 'success' : 'info'" size="small">
                {{ robot.enabled ? "已启用" : "已停用" }}
              </el-tag>
              <el-tag v-if="robot.id === form.defaultRobotId" type="primary" size="small">默认</el-tag>
            </div>
            <div class="robot-card-actions">
              <el-button text type="primary" @click.stop="openRobot(robot.id)">配置</el-button>
              <el-button
                text
                type="danger"
                :icon="Delete"
                :disabled="form.robots.length <= 1"
                :loading="deletingRobotId === robot.id"
                aria-label="删除机器人"
                @click.stop="deleteRobot(robot)"
              />
            </div>
          </div>
        </article>
      </div>
    </div>

    <div v-else class="manage-layout">
      <main v-if="activeRobot" class="edit-panel">
        <section class="panel robot-toolbar">
          <div class="robot-toolbar-info">
            <h2>{{ activeRobot.name || "未命名机器人" }}</h2>
            <p>
              机器人ID：
              <span class="robot-id-text">{{ activeRobot.id }}</span>
            </p>
            <p>
              访问地址：
              <a class="consult-link" :href="consultUrl(activeRobot.id)" target="_blank" rel="noopener noreferrer">
                {{ consultUrl(activeRobot.id) }}
              </a>
            </p>
          </div>
          <div class="toolbar-actions">
            <el-button :disabled="activeRobot.id === form.defaultRobotId" @click="setDefaultRobot">设为默认</el-button>
            <el-button @click="copyConsultUrl">复制</el-button>
            <el-button
              :disabled="form.robots.length <= 1"
              :loading="deletingRobotId === activeRobot.id"
              type="danger"
              plain
              @click="removeActiveRobot"
            >
              删除
            </el-button>
          </div>
        </section>

        <section class="panel">
          <el-tabs v-model="activeTab" class="config-tabs">
            <el-tab-pane label="基础信息" name="base">
              <div class="tab-page">
                <div class="tab-intro">
                  <h3>基础信息</h3>
                  <p>定义机器人在后台和咨询页中的身份、展示名称和品牌视觉。</p>
                </div>
                <el-form label-position="top">
                  <section class="config-section">
                    <div class="config-section-title">
                      <strong>机器人身份</strong>
                      <span>用于后台识别、默认机器人切换和访问链接生成。</span>
                    </div>
                    <div class="form-grid">
                      <el-form-item label="机器人ID">
                        <el-input :model-value="activeRobot.id" readonly />
                      </el-form-item>
                      <el-form-item label="机器人名称">
                        <el-input v-model="activeRobot.name" maxlength="40" />
                      </el-form-item>
                      <el-form-item label="启用状态">
                        <el-switch v-model="activeRobot.enabled" active-text="启用" inactive-text="停用" />
                      </el-form-item>
                    </div>
                  </section>

                  <section class="config-section">
                    <div class="config-section-title">
                      <strong>品牌展示</strong>
                      <span>控制咨询页左上角品牌区、助手称呼和浏览器标题展示。</span>
                    </div>
                    <div class="form-grid">
                      <el-form-item label="品牌名称">
                        <el-input v-model="activeRobot.brand.name" maxlength="20" />
                      </el-form-item>
                      <el-form-item label="品牌副标题">
                        <el-input v-model="activeRobot.brand.subtitle" maxlength="40" />
                      </el-form-item>
                      <el-form-item label="助手名称">
                        <el-input v-model="activeRobot.brand.assistantName" maxlength="20" />
                      </el-form-item>
                      <el-form-item label="文字 Logo">
                        <el-input v-model="activeRobot.brand.logoText" maxlength="8" placeholder="未上传 Logo 时显示" />
                      </el-form-item>
                    </div>
                    <el-form-item label="品牌 Logo">
                      <div class="upload-row">
                        <div class="image-preview logo-preview">
                          <img v-if="activeRobot.brand.logoUrl" :src="activeRobot.brand.logoUrl" alt="品牌 Logo" />
                          <span v-else>{{ activeRobot.brand.logoText || "默认" }}</span>
                        </div>
                        <input ref="logoInputRef" type="file" accept="image/*" hidden @change="handleBrandLogoChange" />
                        <el-button :loading="uploadingTarget === 'brand-logo'" @click="logoInputRef?.click()">上传图片</el-button>
                        <el-button v-if="activeRobot.brand.logoUrl" text @click="activeRobot.brand.logoUrl = ''">清除</el-button>
                      </div>
                    </el-form-item>
                  </section>
                </el-form>
              </div>
            </el-tab-pane>

            <el-tab-pane label="欢迎语" name="welcome">
              <div class="tab-page">
                <div class="tab-intro">
                  <h3>欢迎语</h3>
                  <p>配置用户进入咨询页后第一眼看到的标题、说明和机器人形象。</p>
                </div>
                <el-form label-position="top">
                  <section class="config-section">
                    <div class="config-section-title">
                      <strong>首屏文案</strong>
                      <span>标题建议简短，说明用于概括机器人可提供的服务范围。</span>
                    </div>
                    <div class="form-grid">
                      <el-form-item label="标题前缀">
                        <el-input v-model="activeRobot.welcome.titlePrefix" maxlength="30" />
                      </el-form-item>
                      <el-form-item label="高亮标题">
                        <el-input v-model="activeRobot.welcome.highlight" maxlength="30" />
                      </el-form-item>
                    </div>
                    <el-form-item label="欢迎说明">
                      <el-input v-model="activeRobot.welcome.description" type="textarea" :rows="4" maxlength="160" show-word-limit />
                    </el-form-item>
                  </section>

                  <section class="config-section">
                    <div class="config-section-title">
                      <strong>欢迎形象</strong>
                      <span>用于欢迎区域展示，未上传时使用默认机器人图。</span>
                    </div>
                    <el-form-item label="欢迎语形象">
                      <div class="upload-row">
                        <div class="image-preview hero-preview">
                          <img v-if="activeRobot.welcome.imageUrl" :src="activeRobot.welcome.imageUrl" alt="欢迎语形象" />
                          <span v-else>默认机器人</span>
                        </div>
                        <input ref="welcomeImageInputRef" type="file" accept="image/*" hidden @change="handleWelcomeImageChange" />
                        <el-button :loading="uploadingTarget === 'welcome-image'" @click="welcomeImageInputRef?.click()">上传图片</el-button>
                        <el-button v-if="activeRobot.welcome.imageUrl" text @click="activeRobot.welcome.imageUrl = ''">清除</el-button>
                      </div>
                    </el-form-item>
                  </section>
                </el-form>
              </div>
            </el-tab-pane>

            <el-tab-pane label="知识库" name="knowledge">
              <div class="tab-page">
                <div class="tab-intro">
                  <h3>知识库绑定</h3>
                  <p>选择机器人回答时可检索的知识库；不绑定时会直接使用大模型回答。</p>
                </div>
                <section class="config-section">
                  <div class="knowledge-overview">
                    <div>
                      <strong>{{ activeRobot.knowledgeBaseIds.length }}</strong>
                      <span>已绑定知识库</span>
                    </div>
                    <div>
                      <strong>{{ selectedKnowledgeBaseNames.length ? selectedKnowledgeBaseNames.join("、") : "普通大模型回答" }}</strong>
                      <span>当前回答模式</span>
                    </div>
                  </div>
                  <el-form label-position="top">
                    <el-form-item label="绑定知识库">
                      <el-select
                        v-model="activeRobot.knowledgeBaseIds"
                        multiple
                        filterable
                        clearable
                        collapse-tags
                        collapse-tags-tooltip
                        placeholder="不选择时使用普通大模型回答"
                        :loading="kbLoading"
                        style="width: 100%"
                      >
                        <el-option
                          v-for="kb in knowledgeBases"
                          :key="kb.id"
                          :label="`${kb.name}（${kb.document_count} 个文档）`"
                          :value="kb.id"
                        />
                      </el-select>
                    </el-form-item>
                    <div class="knowledge-summary">
                      <el-tag v-if="!activeRobot.knowledgeBaseIds.length" type="info">未绑定知识库</el-tag>
                      <el-tag v-for="name in selectedKnowledgeBaseNames" :key="name">{{ name }}</el-tag>
                    </div>
                  </el-form>
                </section>
              </div>
            </el-tab-pane>

            <el-tab-pane label="常见问题" name="questions">
              <div class="tab-page">
                <div class="tab-intro action-intro">
                  <div>
                    <h3>常见问题</h3>
                    <p>这些问题会显示在咨询页欢迎区域，适合放高频入口和测试问题。</p>
                  </div>
                  <el-button :icon="Plus" @click="addQuestion">新增问题</el-button>
                </div>
                <div class="list-editor config-section">
                  <div v-for="(_, index) in activeRobot.questions" :key="index" class="question-edit-row">
                    <span>{{ index + 1 }}</span>
                    <el-input v-model="activeRobot.questions[index]" maxlength="80" placeholder="请输入常见问题" />
                    <el-button :icon="Delete" text @click="removeQuestion(index)" />
                  </div>
                  <div v-if="!activeRobot.questions.length" class="inline-empty">暂无常见问题</div>
                </div>
              </div>
            </el-tab-pane>

            <el-tab-pane label="常用工具" name="tools">
              <div class="tab-page">
                <div class="tab-intro action-intro">
                  <div>
                    <h3>常用工具</h3>
                    <p>工具会展示为快捷入口，点击后自动发送预设问题。</p>
                  </div>
                  <el-button :icon="Plus" @click="addTool">新增工具</el-button>
                </div>
                <div class="tool-editor">
                  <article v-for="(tool, index) in activeRobot.tools" :key="index" class="tool-edit-card">
                    <div class="tool-edit-head">
                      <div>
                        <strong>{{ tool.title || `工具 ${index + 1}` }}</strong>
                        <span>快捷入口 {{ index + 1 }}</span>
                      </div>
                      <el-button :icon="Delete" text @click="removeTool(index)" />
                    </div>
                    <div class="form-grid">
                      <el-form-item label="名称">
                        <el-input v-model="tool.title" maxlength="12" />
                      </el-form-item>
                      <el-form-item label="颜色">
                        <el-select v-model="tool.tone">
                          <el-option label="绿色" value="green" />
                          <el-option label="橙色" value="orange" />
                          <el-option label="紫色" value="purple" />
                          <el-option label="蓝色" value="blue" />
                          <el-option label="黄色" value="yellow" />
                        </el-select>
                      </el-form-item>
                      <el-form-item label="文字图标">
                        <el-input v-model="tool.icon" maxlength="2" />
                      </el-form-item>
                    </div>
                    <el-form-item label="工具图标">
                      <div class="upload-row">
                        <div class="image-preview tool-icon-preview">
                          <img v-if="tool.iconUrl" :src="tool.iconUrl" :alt="tool.title" />
                          <span v-else>{{ tool.icon || tool.title.slice(0, 1) }}</span>
                        </div>
                        <input :id="`tool-icon-input-${index}`" type="file" accept="image/*" hidden @change="(event) => handleToolIconChange(index, event)" />
                        <el-button :loading="uploadingTarget === `tool-${index}`" @click="openToolIconPicker(index)">上传图标</el-button>
                        <el-button v-if="tool.iconUrl" text @click="tool.iconUrl = ''">清除</el-button>
                      </div>
                    </el-form-item>
                    <el-form-item label="点击后发送的问题">
                      <el-input v-model="tool.prompt" maxlength="80" placeholder="用户点击该工具后自动发送的问题" />
                    </el-form-item>
                  </article>
                  <div v-if="!activeRobot.tools.length" class="inline-empty">暂无常用工具</div>
                </div>
              </div>
            </el-tab-pane>

            <el-tab-pane label="敏感词拦截" name="sensitive-word">
              <div class="tab-page">
                <div class="tab-intro">
                  <h3>敏感词拦截</h3>
                  <p>命中敏感词后会在调用模型和检索前直接拦截，并返回标准回复。</p>
                </div>
                <el-form label-position="top">
                  <section class="config-section">
                    <div class="form-grid">
                      <el-form-item label="拦截状态">
                        <el-switch v-model="activeRobot.sensitiveWord.enabled" active-text="启用" inactive-text="停用" />
                      </el-form-item>
                      <el-form-item label="敏感词库">
                        <el-select
                          v-model="activeRobot.sensitiveWord.wordSetIds"
                          multiple
                          filterable
                          clearable
                          collapse-tags
                          collapse-tags-tooltip
                          placeholder="请选择敏感词库"
                          :loading="sensitiveWordsLoading"
                          style="width: 100%"
                        >
                          <el-option
                            v-for="item in sensitiveWordSets"
                            :key="item.id"
                            :label="`${item.name}（${item.word_count} 个词）`"
                            :value="item.id"
                          />
                        </el-select>
                      </el-form-item>
                    </div>
                    <el-form-item label="命中后的标准回复">
                      <el-input
                        v-model="activeRobot.sensitiveWord.replyText"
                        type="textarea"
                        :rows="5"
                        maxlength="500"
                        show-word-limit
                      />
                    </el-form-item>
                  </section>
                </el-form>
              </div>
            </el-tab-pane>

            <el-tab-pane label="提示词配置" name="prompts">
              <div class="tab-page">
                <div class="tab-intro action-intro">
                  <div>
                    <h3>提示词配置</h3>
                    <p>按能力拆分机器人提示词，调整后会影响该机器人的识别、检索和回答风格。</p>
                  </div>
                  <el-button @click="resetActivePrompt">恢复当前项默认提示词</el-button>
                </div>
                <section class="config-section prompt-section">
                  <el-tabs v-model="activePromptTab" class="prompt-tabs">
                    <el-tab-pane label="意图识别" name="intentRecognition">
                      <el-input
                        v-model="activeRobot.prompts.intentRecognition"
                        type="textarea"
                        :rows="18"
                        resize="vertical"
                      />
                    </el-tab-pane>
                    <el-tab-pane label="综合回答" name="answer">
                      <el-input
                        v-model="activeRobot.prompts.answer"
                        type="textarea"
                        :rows="18"
                        resize="vertical"
                      />
                    </el-tab-pane>
                    <el-tab-pane label="技能管理" name="skill">
                      <el-input
                        v-model="activeRobot.prompts.skill"
                        type="textarea"
                        :rows="18"
                        resize="vertical"
                      />
                    </el-tab-pane>
                    <el-tab-pane label="MCP 调用" name="mcp">
                      <el-input
                        v-model="activeRobot.prompts.mcp"
                        type="textarea"
                        :rows="18"
                        resize="vertical"
                      />
                    </el-tab-pane>
                    <el-tab-pane label="敏感词处理" name="sensitiveHandling">
                      <el-input
                        v-model="activeRobot.prompts.sensitiveHandling"
                        type="textarea"
                        :rows="18"
                        resize="vertical"
                      />
                    </el-tab-pane>
                  </el-tabs>
                </section>
              </div>
            </el-tab-pane>

            <el-tab-pane label="页脚" name="footer">
              <div class="tab-page">
                <div class="tab-intro">
                  <h3>页脚提示</h3>
                  <p>配置咨询页底部固定提示，适合展示 AI 生成说明、免责声明或技术来源。</p>
                </div>
                <section class="config-section">
                  <el-form label-position="top">
                    <el-form-item label="页脚提示">
                      <el-input v-model="activeRobot.footerText" type="textarea" :rows="4" maxlength="100" show-word-limit />
                    </el-form-item>
                  </el-form>
                </section>
              </div>
            </el-tab-pane>

            <el-tab-pane label="预览" name="preview">
              <div class="preview-stack">
                <section class="preview-brand">
                  <div class="preview-logo">
                    <img v-if="activeRobot.brand.logoUrl" :src="activeRobot.brand.logoUrl" alt="品牌 Logo" />
                    <span v-else>{{ activeRobot.brand.logoText || activeRobot.brand.name.slice(0, 1) }}</span>
                  </div>
                  <div>
                    <strong>{{ activeRobot.brand.name || "品牌名称" }}</strong>
                    <span>{{ activeRobot.brand.subtitle || "品牌副标题" }}</span>
                  </div>
                </section>
                <section class="preview-hero">
                  <div class="preview-robot">
                    <img v-if="activeRobot.welcome.imageUrl" :src="activeRobot.welcome.imageUrl" alt="欢迎语形象" />
                  </div>
                  <div>
                    <h2>{{ activeRobot.welcome.titlePrefix }}<span>{{ activeRobot.welcome.highlight }}</span></h2>
                    <p>{{ activeRobot.welcome.description }}</p>
                  </div>
                </section>
                <section class="preview-card">
                  <h3>常见问题</h3>
                  <ol>
                    <li v-for="item in activeRobot.questions.slice(0, 5)" :key="item">{{ item }}</li>
                  </ol>
                </section>
                <section class="preview-card">
                  <h3>常用工具</h3>
                  <div class="preview-tools">
                    <span v-for="tool in activeRobot.tools.slice(0, 9)" :key="tool.title" :class="tool.tone">
                      <img v-if="tool.iconUrl" :src="tool.iconUrl" :alt="tool.title" />
                      <b v-else>{{ tool.icon || tool.title.slice(0, 1) }}</b>
                      {{ tool.title }}
                    </span>
                  </div>
                </section>
              </div>
            </el-tab-pane>
          </el-tabs>
        </section>
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { storeToRefs } from "pinia";
import { Delete, Loading, Management, Plus, Search } from "@element-plus/icons-vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { useKnowledgeStore } from "@/stores/knowledge";
import {
  defaultPromptConfig,
  defaultRobotConfigCollection,
  defaultConsultPageConfig,
  getRobotConfigCollection,
  updateRobotConfigCollection,
  uploadConsultAsset,
  type ConsultPageConfig,
  type RobotConfigCollection,
} from "@/api/consultPage";
import { getSensitiveWordSets, type SensitiveWordSetItem } from "@/api/sensitiveWords";

const saving = ref(false);
const loading = ref(false);
const uploadingTarget = ref("");
const deletingRobotId = ref("");
const logoInputRef = ref<HTMLInputElement | null>(null);
const welcomeImageInputRef = ref<HTMLInputElement | null>(null);
const activeRobotId = ref(defaultConsultPageConfig.id);
const activeTab = ref("base");
const activePromptTab = ref<keyof typeof defaultPromptConfig>("intentRecognition");
const currentView = ref<"list" | "config">("list");
const searchKeyword = ref("");
const sensitiveWordsLoading = ref(false);
const DEFAULT_ROBOT_LOGO_URL = "/robot-default.png";
const sensitiveWordSets = ref<SensitiveWordSetItem[]>([]);
const form = reactive<RobotConfigCollection>(cloneConfig(defaultRobotConfigCollection));
const knowledgeStore = useKnowledgeStore();
const { knowledgeBases, kbLoading } = storeToRefs(knowledgeStore);

const activeRobot = computed(() => {
  return form.robots.find((robot) => robot.id === activeRobotId.value) || form.robots[0];
});

const selectedKnowledgeBaseNames = computed(() => {
  const selected = new Set(activeRobot.value?.knowledgeBaseIds || []);
  return knowledgeBases.value.filter((kb) => selected.has(kb.id)).map((kb) => kb.name);
});

const filteredRobots = computed(() => {
  const kw = searchKeyword.value.trim().toLowerCase();
  if (!kw) return form.robots;
  return form.robots.filter((robot) => {
    return (
      (robot.name || "").toLowerCase().includes(kw) ||
      (robot.brand.name || "").toLowerCase().includes(kw) ||
      (robot.brand.subtitle || "").toLowerCase().includes(kw)
    );
  });
});

onMounted(() => {
  loadConfig();
  loadSensitiveWordSets();
  knowledgeStore.loadKnowledgeBases().catch(() => {
    ElMessage.warning("知识库列表加载失败");
  });
});

function cloneConfig<T>(config: T): T {
  return JSON.parse(JSON.stringify(config));
}

function normalizeRobot(robot: Partial<ConsultPageConfig>): ConsultPageConfig {
  const base = cloneConfig(defaultConsultPageConfig);
  return {
    ...base,
    ...robot,
    brand: { ...base.brand, ...(robot.brand || {}) },
    welcome: { ...base.welcome, ...(robot.welcome || {}) },
    questions: Array.isArray(robot.questions) ? [...robot.questions] : [...base.questions],
    tools: Array.isArray(robot.tools) ? robot.tools.map((item) => ({ ...item })) : base.tools.map((item) => ({ ...item })),
    modes: Array.isArray(robot.modes) ? robot.modes.map((item) => ({ ...item })) : base.modes.map((item) => ({ ...item })),
    sensitiveWord: {
      ...base.sensitiveWord,
      ...(robot.sensitiveWord || {}),
      wordSetIds: Array.isArray(robot.sensitiveWord?.wordSetIds) ? [...robot.sensitiveWord.wordSetIds] : [],
    },
    prompts: { ...base.prompts, ...(robot.prompts || {}) },
    knowledgeBaseIds: Array.isArray(robot.knowledgeBaseIds) ? [...robot.knowledgeBaseIds] : [],
  };
}

function assignConfig(config: RobotConfigCollection, preferredRobotId = "") {
  const robots = config.robots?.length ? config.robots.map(normalizeRobot) : [normalizeRobot(defaultConsultPageConfig)];
  const usedIds = new Set<string>();
  robots.forEach((robot) => {
    robot.id = uniqueRobotId(robot.id?.trim() || createRobotId(), usedIds);
    usedIds.add(robot.id);
  });
  form.robots.splice(0, form.robots.length, ...robots);
  form.defaultRobotId = robots.some((robot) => robot.id === config.defaultRobotId)
    ? config.defaultRobotId
    : robots[0].id;
  activeRobotId.value = robots.some((robot) => robot.id === preferredRobotId)
    ? preferredRobotId
    : form.defaultRobotId;
}

async function loadConfig() {
  loading.value = true;
  try {
    assignConfig(await getRobotConfigCollection());
  } catch {
    assignConfig(defaultRobotConfigCollection);
  } finally {
    loading.value = false;
  }
}

async function loadSensitiveWordSets() {
  sensitiveWordsLoading.value = true;
  try {
    sensitiveWordSets.value = await getSensitiveWordSets();
  } catch {
    sensitiveWordSets.value = [];
  } finally {
    sensitiveWordsLoading.value = false;
  }
}

function createRobotId() {
  return `robot_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`;
}

function uniqueRobotId(id: string, usedIds: Set<string>) {
  if (!usedIds.has(id)) return id;

  let index = 2;
  let nextId = `${id}_${index}`;
  while (usedIds.has(nextId)) {
    index += 1;
    nextId = `${id}_${index}`;
  }
  return nextId;
}

function addRobot() {
  const robot = normalizeRobot({
    id: createRobotId(),
    name: "新机器人",
    brand: {
      ...defaultConsultPageConfig.brand,
      name: "新机器人",
      assistantName: "新机器人",
      logoUrl: DEFAULT_ROBOT_LOGO_URL,
    },
  });
  form.robots.push(robot);
  activeRobotId.value = robot.id;
  activeTab.value = "base";
  currentView.value = "config";
}

function openRobot(robotId: string) {
  activeRobotId.value = robotId;
  activeTab.value = "base";
  currentView.value = "config";
}

function backToList() {
  currentView.value = "list";
}

function setDefaultRobot() {
  if (!activeRobot.value) return;
  form.defaultRobotId = activeRobot.value.id;
  activeRobot.value.enabled = true;
}

async function copyConsultUrl() {
  if (!activeRobot.value) return;
  try {
    await navigator.clipboard.writeText(consultUrl(activeRobot.value.id));
    ElMessage.success("访问链接已复制");
  } catch {
    ElMessage.error("复制失败，请手动复制访问地址");
  }
}

async function removeActiveRobot() {
  if (!activeRobot.value || form.robots.length <= 1) return;
  await deleteRobot(activeRobot.value);
}

function addQuestion() {
  activeRobot.value?.questions.push("请输入常见问题");
}

function removeQuestion(index: number) {
  activeRobot.value?.questions.splice(index, 1);
}

function addTool() {
  activeRobot.value?.tools.push({
    title: "新工具",
    icon: "新",
    iconUrl: "",
    prompt: "请输入点击后发送的问题",
    tone: "blue",
  });
}

function removeTool(index: number) {
  activeRobot.value?.tools.splice(index, 1);
}

function resetActivePrompt() {
  if (!activeRobot.value) return;
  activeRobot.value.prompts[activePromptTab.value] = defaultPromptConfig[activePromptTab.value];
}

function buildPayloadFromRobots(robotsSource: ConsultPageConfig[], defaultRobotId = form.defaultRobotId): RobotConfigCollection {
  const robots = robotsSource.map((robot) => normalizeRobot(robot));
  return {
    defaultRobotId: robots.some((robot) => robot.id === defaultRobotId)
      ? defaultRobotId
      : robots[0].id,
    robots,
  };
}

function buildPayload(): RobotConfigCollection {
  return buildPayloadFromRobots(form.robots);
}

async function deleteRobot(robot: ConsultPageConfig) {
  if (form.robots.length <= 1) return;
  try {
    await ElMessageBox.confirm(
      `确定要删除机器人"${robot.name || robot.brand.name || "未命名机器人"}"吗？删除后该机器人配置不可恢复。`,
      "确认删除",
      { type: "warning", confirmButtonText: "删除", cancelButtonText: "取消" },
    );
  } catch {
    return;
  }

  deletingRobotId.value = robot.id;
  try {
    const wasDeletingActiveRobot = activeRobotId.value === robot.id;
    const nextRobots = form.robots.filter((item) => item.id !== robot.id);
    const nextDefaultRobotId = form.defaultRobotId === robot.id
      ? (nextRobots.find((item) => item.enabled)?.id || nextRobots[0].id)
      : form.defaultRobotId;
    const saved = await updateRobotConfigCollection(buildPayloadFromRobots(nextRobots, nextDefaultRobotId));
    assignConfig(saved, wasDeletingActiveRobot ? nextDefaultRobotId : activeRobotId.value);
    if (currentView.value === "config" && wasDeletingActiveRobot) {
      currentView.value = "list";
    }
    ElMessage.success("删除成功");
  } catch (e) {
    const message = e instanceof Error ? e.message : "删除失败";
    ElMessage.error(message);
  } finally {
    deletingRobotId.value = "";
  }
}

async function handleSave() {
  saving.value = true;
  try {
    const preferredRobotId = activeRobotId.value;
    const saved = await updateRobotConfigCollection(buildPayload());
    assignConfig(saved, preferredRobotId);
    ElMessage.success("机器人配置已保存");
  } finally {
    saving.value = false;
  }
}

async function uploadFromInput(target: string, event: Event) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  input.value = "";
  if (!file) return "";

  uploadingTarget.value = target;
  try {
    return await uploadConsultAsset(file);
  } finally {
    uploadingTarget.value = "";
  }
}

async function handleBrandLogoChange(event: Event) {
  const url = await uploadFromInput("brand-logo", event);
  if (url && activeRobot.value) activeRobot.value.brand.logoUrl = url;
}

async function handleWelcomeImageChange(event: Event) {
  const url = await uploadFromInput("welcome-image", event);
  if (url && activeRobot.value) activeRobot.value.welcome.imageUrl = url;
}

async function handleToolIconChange(index: number, event: Event) {
  const url = await uploadFromInput(`tool-${index}`, event);
  if (url && activeRobot.value?.tools[index]) activeRobot.value.tools[index].iconUrl = url;
}

function openToolIconPicker(index: number) {
  document.getElementById(`tool-icon-input-${index}`)?.click();
}

function consultUrl(robotId: string) {
  return `${window.location.origin}/consult/${robotId}`;
}
</script>

<style scoped>
.robot-manage-page {
  padding: 32px;
  width: 100%;
  height: 100%;
  box-sizing: border-box;
  overflow-y: auto;
  background: #f7f8fa;
}

.page-header,
.section-head,
.tool-edit-head,
.robot-toolbar,
.toolbar-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
}

.page-header {
  margin-bottom: 20px;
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

.robot-toolbar h2 {
  margin: 0;
}

.robot-toolbar p {
  margin: 8px 0 0;
  color: #7b8798;
}

.robot-toolbar-info {
  min-width: 0;
}

.robot-id-text,
.consult-link,
.robot-card-id {
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
}

.robot-id-text {
  color: #475569;
}

.consult-link {
  color: #2563eb;
  overflow-wrap: anywhere;
  text-decoration: none;
}

.consult-link:hover {
  text-decoration: underline;
}

.header-actions,
.toolbar-actions {
  display: flex;
  align-items: center;
  flex-shrink: 0;
  gap: 12px;
  flex-wrap: wrap;
}

.header-actions .el-input {
  width: 320px;
}

.manage-layout {
  display: block;
}

.panel {
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  background: #fff;
  box-shadow: 0 12px 28px rgba(15, 23, 42, 0.04);
}

.loading-state,
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 300px;
  gap: 12px;
  color: #909399;
  border: 1px dashed #d8dde6;
  border-radius: 8px;
  background: #fff;
}

.empty-state h2 {
  margin: 0;
  color: #1f2937;
  font-size: 18px;
  font-weight: 600;
}

.empty-state p {
  margin: 0;
  color: #6b7280;
  font-size: 14px;
}

.robot-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  justify-content: start;
  gap: 20px;
}

.robot-card {
  display: flex;
  min-height: 168px;
  flex-direction: column;
  justify-content: flex-start;
  padding: 20px;
  border: 1px solid #e8eaed;
  border-radius: 8px;
  background: #fff;
  cursor: pointer;
  transition: box-shadow 0.2s, border-color 0.2s;
}

.robot-card:hover,
.robot-card:focus {
  border-color: #409eff;
  box-shadow: 0 8px 24px rgba(31, 41, 55, 0.08);
  outline: none;
}

.robot-card-head,
.robot-card-footer,
.robot-card-stats,
.robot-tags {
  display: flex;
  align-items: center;
  gap: 10px;
}

.robot-card-head {
  align-items: flex-start;
}

.robot-card-logo {
  width: 36px;
  height: 36px;
  display: grid;
  place-items: center;
  flex: 0 0 36px;
  overflow: hidden;
  border-radius: 8px;
  background: #eef5ff;
  color: #409eff;
  font-size: 18px;
  font-weight: 800;
}

.robot-card-logo img {
  width: 100%;
  height: 100%;
  object-fit: contain;
}

.robot-card-title {
  min-width: 0;
}

.robot-card-title h2 {
  overflow: hidden;
  margin: 0 0 8px;
  color: #1f2937;
  font-size: 16px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.robot-card-title p {
  display: -webkit-box;
  overflow: hidden;
  margin: 0;
  color: #6b7280;
  font-size: 13px;
  line-height: 1.5;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.robot-card-title .robot-card-id {
  display: block;
  margin: 0 0 6px;
  color: #94a3b8;
  font-size: 12px;
  line-height: 1.3;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.robot-card-stats {
  flex-wrap: wrap;
  margin-top: 12px;
  color: #9ca3af;
  font-size: 12px;
}

.robot-card-stats span {
  padding: 5px 8px;
  border-radius: 6px;
  background: #f8fafc;
}

.robot-card-footer {
  margin-top: auto;
  justify-content: space-between;
  padding-top: 10px;
}

.robot-card-actions {
  display: flex;
  align-items: center;
  flex: 0 0 auto;
  gap: 2px;
}

.robot-tags {
  gap: 8px;
}

.robot-tags :deep(.el-tag) {
  height: 20px;
  padding: 0 7px;
  font-size: 12px;
  line-height: 18px;
}

.robot-card-actions :deep(.el-button) {
  height: 24px;
  min-height: 24px;
  padding: 0 6px;
  font-size: 13px;
}

.robot-card-actions :deep(.el-button .el-icon) {
  font-size: 13px;
}

.edit-panel,
.tool-editor,
.list-editor,
.preview-stack {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.panel {
  padding: 28px;
}

.config-tabs :deep(.el-tabs__header) {
  margin-bottom: 22px;
}

.config-tabs :deep(.el-tabs__item) {
  height: 42px;
  padding: 0 20px;
  font-size: 15px;
}

.config-tabs :deep(.el-tabs__content) {
  padding-top: 4px;
}

.tab-page {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.tab-intro {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  padding: 16px 18px;
  border: 1px solid #e8edf5;
  border-radius: 8px;
  background: #f8fafc;
}

.tab-intro h3 {
  margin: 0;
  color: #111827;
  font-size: 17px;
  font-weight: 700;
}

.tab-intro p {
  margin: 6px 0 0;
  color: #64748b;
  font-size: 13px;
  line-height: 1.6;
}

.action-intro {
  align-items: center;
}

.config-section {
  padding: 20px;
  border: 1px solid #eef2f7;
  border-radius: 8px;
  background: #fff;
}

.config-section + .config-section {
  margin-top: 18px;
}

.config-section-title {
  margin-bottom: 18px;
}

.config-section-title strong {
  display: block;
  color: #1f2937;
  font-size: 15px;
  font-weight: 700;
}

.config-section-title span {
  display: block;
  margin-top: 5px;
  color: #7b8798;
  font-size: 13px;
  line-height: 1.5;
}

.config-tabs :deep(.el-form-item) {
  margin-bottom: 22px;
}

.config-tabs :deep(.el-form-item__label) {
  margin-bottom: 8px;
  color: #374151;
  font-weight: 500;
  line-height: 1.4;
}

.config-tabs :deep(.el-input__wrapper),
.config-tabs :deep(.el-textarea__inner),
.config-tabs :deep(.el-select__wrapper) {
  border-radius: 8px;
}

.prompt-tabs :deep(.el-textarea__inner) {
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
  line-height: 1.6;
}

.prompt-section {
  padding-top: 12px;
}

.tab-head {
  margin-bottom: 20px;
}

.tab-head h3 {
  margin: 0;
  color: #1f2937;
  font-size: 16px;
  font-weight: 600;
}

.form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 2px 24px;
}

.upload-row,
.knowledge-summary {
  display: flex;
  align-items: center;
  gap: 14px;
  flex-wrap: wrap;
}

.knowledge-overview {
  display: grid;
  grid-template-columns: 180px minmax(0, 1fr);
  gap: 14px;
  margin-bottom: 20px;
}

.knowledge-overview > div {
  min-width: 0;
  padding: 14px 16px;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  background: #f8fafc;
}

.knowledge-overview strong,
.knowledge-overview span {
  display: block;
}

.knowledge-overview strong {
  overflow: hidden;
  color: #1f2937;
  font-size: 16px;
  font-weight: 700;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.knowledge-overview span {
  margin-top: 6px;
  color: #7b8798;
  font-size: 12px;
}

.image-preview {
  display: grid;
  place-items: center;
  overflow: hidden;
  border: 1px solid #dbe3ef;
  border-radius: 8px;
  background: #f8fafc;
  color: #94a3b8;
  font-size: 13px;
}

.image-preview img,
.preview-logo img,
.preview-robot img,
.preview-tools img {
  width: 100%;
  height: 100%;
  object-fit: contain;
}

.logo-preview {
  width: 72px;
  height: 72px;
}

.hero-preview {
  width: 120px;
  height: 86px;
}

.tool-icon-preview {
  width: 46px;
  height: 46px;
  color: #475569;
  font-weight: 800;
}

.question-edit-row {
  display: grid;
  grid-template-columns: 32px minmax(0, 1fr) 36px;
  gap: 14px;
  align-items: center;
  padding: 10px 0;
}

.question-edit-row span {
  color: #64748b;
  font-weight: 700;
  text-align: center;
}

.tool-edit-card {
  padding: 20px;
  border: 1px solid #eef2f7;
  border-radius: 8px;
  background: #fbfdff;
}

.tool-edit-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 18px;
}

.tool-edit-head strong,
.tool-edit-head span {
  display: block;
}

.tool-edit-head strong {
  color: #1f2937;
  font-size: 15px;
  font-weight: 700;
}

.tool-edit-head span {
  margin-top: 4px;
  color: #94a3b8;
  font-size: 12px;
}

.inline-empty {
  display: grid;
  place-items: center;
  min-height: 92px;
  border: 1px dashed #d8dde6;
  border-radius: 8px;
  color: #94a3b8;
  font-size: 13px;
}

.preview-brand {
  display: flex;
  align-items: center;
  gap: 12px;
}

.preview-logo {
  width: 54px;
  height: 54px;
  display: grid;
  place-items: center;
  border-radius: 14px;
  background: linear-gradient(145deg, #dff4ff, #6e83ff);
  color: #fff;
  font-size: 22px;
  font-weight: 800;
  overflow: hidden;
}

.preview-brand strong,
.preview-brand span {
  display: block;
}

.preview-brand span,
.preview-hero p {
  color: #7b8798;
}

.preview-hero {
  display: flex;
  gap: 14px;
  padding: 16px;
  border-radius: 8px;
  background: #eef7ff;
}

.preview-robot {
  width: 58px;
  height: 48px;
  display: grid;
  place-items: center;
  flex: 0 0 58px;
  border-radius: 18px;
  background: linear-gradient(135deg, #06cffa, #1b61ff);
  overflow: hidden;
}

.preview-hero h2 {
  margin: 0 0 8px;
  font-size: 20px;
}

.preview-hero h2 span {
  color: #4f5bff;
}

.preview-hero p {
  margin: 0;
  font-size: 13px;
  line-height: 1.6;
}

.preview-card {
  padding: 16px;
  border: 1px solid #eef2f7;
  border-radius: 8px;
}

.preview-card h3 {
  margin: 0 0 12px;
}

.preview-card ol {
  margin: 0;
  padding-left: 22px;
  color: #4b5563;
}

.preview-card li {
  margin: 8px 0;
}

.preview-tools {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
}

.preview-tools span {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  overflow: hidden;
  padding: 9px;
  border-radius: 8px;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: #374151;
  font-size: 13px;
}

.preview-tools img,
.preview-tools b {
  width: 18px;
  height: 18px;
  flex: 0 0 18px;
}

.preview-tools b {
  display: grid;
  place-items: center;
}

.preview-tools .green { background: #e9f9e7; }
.preview-tools .orange { background: #fff0e5; }
.preview-tools .purple { background: #f0eaff; }
.preview-tools .blue { background: #eff6ff; }
.preview-tools .yellow { background: #fff7dc; }

@media (max-width: 1120px) {
  .robot-grid {
    grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  }

  .form-grid,
  .knowledge-overview {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 720px) {
  .robot-manage-page {
    padding: 16px;
  }

  .page-header,
  .header-actions,
  .robot-toolbar,
  .toolbar-actions,
  .tab-intro,
  .action-intro {
    align-items: stretch;
    flex-direction: column;
  }

  .form-grid,
  .preview-tools {
    grid-template-columns: 1fr;
  }

  .panel {
    padding: 20px;
  }

  .config-tabs :deep(.el-tabs__item) {
    padding: 0 14px;
    font-size: 14px;
  }

  .header-actions .el-input,
  .header-actions .el-button {
    width: 100%;
  }
}
</style>
