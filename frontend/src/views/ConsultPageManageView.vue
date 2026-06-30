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
            <span>{{ robot.questionsEnabled === false ? "问题已关闭" : `${robot.questions.length} 个常见问题` }}</span>
            <span>{{ robot.toolsEnabled === false ? "入口已关闭" : `${robot.tools.length} 个快捷入口` }}</span>
          </div>
          <div class="robot-card-footer">
            <div class="robot-tags">
              <el-tag :type="robot.enabled ? 'success' : 'info'" size="small">
                {{ robot.enabled ? "已启用" : "已停用" }}
              </el-tag>
              <el-tag v-if="robot.id === form.defaultRobotId" type="primary" size="small">默认</el-tag>
              <el-tag :type="robot.visibilityMode === 'custom' ? 'warning' : 'info'" size="small" effect="plain">
                {{ robot.visibilityMode === "custom" ? "指定账号" : "全部账号" }}
              </el-tag>
            </div>
            <div class="robot-card-actions">
              <el-button text type="primary" @click.stop="openRobotVisibilityDialog(robot)">可见范围</el-button>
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
                        <div class="generated-id-display">
                          <span>{{ activeRobot.id }}</span>
                          <em>系统生成</em>
                        </div>
                      </el-form-item>
                      <el-form-item label="机器人名称">
                        <el-input v-model="activeRobot.name" maxlength="40" />
                      </el-form-item>
                      <el-form-item label="启用状态">
                        <el-switch v-model="activeRobot.enabled" active-text="启用" inactive-text="停用" />
                      </el-form-item>
                      <el-form-item label="语音输入">
                        <el-switch v-model="activeRobot.voiceInputEnabled" active-text="启用" inactive-text="关闭" />
                      </el-form-item>
                      <el-form-item label="输入框引导文案">
                        <el-input
                          v-model="activeRobot.inputPlaceholder"
                          maxlength="80"
                          placeholder="请输入您需要咨询的问题"
                          show-word-limit
                        />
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

                  <section class="config-section">
                    <div class="config-section-title section-title-with-action">
                      <div>
                        <strong>热门问题</strong>
                        <span>配置咨询页左侧的热门问题列表，最多 48 条，独立于欢迎区域的常见问题。</span>
                      </div>
                      <div class="inline-actions">
                        <span class="item-count">{{ activeRobot.hotQuestions.length }}/48</span>
                        <el-switch v-model="activeRobot.hotQuestionsEnabled" active-text="启用" inactive-text="关闭" />
                        <el-button :icon="Plus" :disabled="activeRobot.hotQuestions.length >= MAX_HOT_QUESTIONS" @click="addHotQuestion">新增问题</el-button>
                      </div>
                    </div>
                    <div class="hot-recommend-setting">
                      <div>
                        <strong>热度推荐</strong>
                        <span>根据当前机器人咨询问题热度推荐。开启后，优先展示带“荐”标的问题，之后按当前机器人咨询问题提问量从高到低展示。</span>
                      </div>
                      <el-switch v-model="activeRobot.hotQuestionsAutoRecommend" active-text="启用" inactive-text="关闭" />
                    </div>
                    <div class="list-editor compact-list-editor">
                      <div v-for="(_, index) in activeRobot.hotQuestions" :key="index" class="question-edit-row hot-question-edit-row">
                        <span>{{ index + 1 }}</span>
                        <el-input v-model="activeRobot.hotQuestions[index].text" maxlength="80" placeholder="请输入热门问题" />
                        <el-switch
                          v-model="activeRobot.hotQuestions[index].recommended"
                          active-text="荐"
                          inactive-text=""
                          inline-prompt
                          class="recommend-switch"
                        />
                        <el-button :icon="Delete" text @click="removeHotQuestion(index)" />
                      </div>
                      <div v-if="!activeRobot.hotQuestions.length" class="inline-empty">暂无热门问题</div>
                    </div>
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

            <el-tab-pane label="模型配置" name="model">
              <div class="tab-page">
                <div class="tab-intro">
                  <h3>模型配置</h3>
                  <p>配置当前机器人生成回答时调用的大模型；不同机器人可以使用不同模型服务。</p>
                </div>
                <el-form label-position="top">
                  <section class="config-section">
                    <div class="config-section-title">
                      <strong>大模型请求配置</strong>
                      <span>分别配置文本问答和图片问答调用的模型服务，支持 OpenAI、DashScope 兼容接口和 Anthropic 协议。</span>
                    </div>
                    <div class="model-config-stack">
                      <article
                        v-for="item in modelConfigSections"
                        :key="item.type"
                        class="model-config-card"
                      >
                        <div class="model-config-head">
                          <strong>{{ item.title }}</strong>
                          <span>{{ item.description }}</span>
                        </div>
                        <div class="form-grid">
                          <el-form-item label="模型协议">
                            <el-select
                              v-model="activeRobot.modelConfig[item.type].protocol"
                              style="width: 100%"
                              @change="handleModelProtocolChange(item.type)"
                            >
                              <el-option label="OpenAI 协议" value="openai" />
                              <el-option label="OpenAI 兼容协议" value="openai-compatible" />
                              <el-option label="DashScope 兼容协议" value="dashscope-compatible" />
                              <el-option label="Anthropic 协议" value="anthropic" />
                            </el-select>
                          </el-form-item>
                          <el-form-item label="模型地址">
                            <el-input
                              v-model="activeRobot.modelConfig[item.type].baseUrl"
                              maxlength="1000"
                              :placeholder="modelBaseUrlPlaceholder(item.type)"
                            />
                          </el-form-item>
                          <el-form-item label="模型名称">
                            <el-input
                              v-model="activeRobot.modelConfig[item.type].model"
                              maxlength="200"
                              :placeholder="item.type === 'multimodal' ? '留空时使用 config.py 中的多模态模型' : '留空时使用 config.py 中的文本模型'"
                            />
                          </el-form-item>
                        </div>
                        <el-form-item label="模型 Key">
                          <el-input
                            v-model="activeRobot.modelConfig[item.type].apiKey"
                            type="password"
                            maxlength="1000"
                            show-password
                            placeholder="未填写时使用系统默认 LLM_API_KEY"
                          />
                        </el-form-item>
                      </article>
                    </div>
                  </section>

                  <section class="config-section">
                    <div class="config-section-title">
                      <strong>检索向量化模型</strong>
                      <span>机器人检索知识库时，统一使用知识库管理中的向量化模型配置，确保入库向量和查询向量维度、模型协议保持一致。</span>
                    </div>
                    <el-alert
                      type="info"
                      show-icon
                      :closable="false"
                      title="如需调整检索向量化模型，请到 知识库管理 > 向量化模型配置 中统一修改。"
                    />
                  </section>
                </el-form>
              </div>
            </el-tab-pane>

            <el-tab-pane label="常见问题" name="questions">
              <div class="tab-page">
                <div class="tab-intro action-intro">
                  <div>
                    <h3>常见问题</h3>
                    <p>这些问题会显示在咨询页欢迎区域，适合放高频入口和测试问题。</p>
                  </div>
                  <div class="inline-actions">
                    <el-switch v-model="activeRobot.questionsEnabled" active-text="启用" inactive-text="关闭" />
                    <el-button :icon="Plus" @click="addQuestion">新增问题</el-button>
                  </div>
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

            <el-tab-pane label="快捷入口" name="tools">
              <div class="tab-page">
                <div class="tab-intro action-intro">
                  <div>
                    <h3>快捷入口</h3>
                    <p>快捷入口会展示在咨询页，点击后可发送预设问题或跳转指定链接。</p>
                  </div>
                  <div class="inline-actions">
                    <el-switch v-model="activeRobot.toolsEnabled" active-text="启用" inactive-text="关闭" />
                    <el-button :icon="Plus" @click="addTool">新增入口</el-button>
                  </div>
                </div>
                <div class="tool-editor">
                  <article v-for="(tool, index) in activeRobot.tools" :key="index" class="tool-edit-card">
                    <div class="tool-edit-head">
                      <div>
                        <strong>{{ tool.title || `入口 ${index + 1}` }}</strong>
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
                      <el-form-item label="动作类型">
                        <el-select v-model="tool.actionType">
                          <el-option label="发送消息" value="message" />
                          <el-option label="跳转链接" value="link" />
                        </el-select>
                      </el-form-item>
                    </div>
                    <el-form-item label="默认图标">
                      <el-select v-model="tool.iconName">
                        <el-option
                          v-for="option in defaultToolIconOptions"
                          :key="option.value"
                          :label="option.label"
                          :value="option.value"
                        />
                      </el-select>
                    </el-form-item>
                    <el-form-item label="自定义图标">
                      <div class="upload-row">
                        <div class="image-preview tool-icon-preview">
                          <img v-if="tool.iconUrl" :src="tool.iconUrl" :alt="tool.title" />
                          <svg v-else viewBox="0 0 24 24" aria-hidden="true">
                            <path :d="getToolIconPath(tool.iconName)" />
                          </svg>
                        </div>
                        <input :id="`tool-icon-input-${index}`" type="file" accept="image/*" hidden @change="(event) => handleToolIconChange(index, event)" />
                        <el-button :loading="uploadingTarget === `tool-${index}`" @click="openToolIconPicker(index)">上传图标</el-button>
                        <el-button v-if="tool.iconUrl" text @click="tool.iconUrl = ''">清除</el-button>
                      </div>
                    </el-form-item>
                    <el-form-item v-if="tool.actionType !== 'link'" label="点击后发送的问题">
                      <el-input v-model="tool.prompt" maxlength="80" placeholder="用户点击该入口后自动发送的问题" />
                    </el-form-item>
                    <el-form-item v-else label="跳转链接地址">
                      <el-input v-model="tool.linkUrl" maxlength="300" placeholder="例如：https://example.com/help" />
                    </el-form-item>
                  </article>
                  <div v-if="!activeRobot.tools.length" class="inline-empty">暂无快捷入口</div>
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

            <el-tab-pane label="机器人测试" name="test">
              <div class="tab-page robot-test-page">
                <div class="tab-intro action-intro">
                  <div>
                    <h3>机器人测试</h3>
                    <p>使用当前机器人绑定的知识库和机器人身份进行后台测试。</p>
                  </div>
                  <el-button type="primary" :icon="Plus" @click="startRobotTestConversation">新建测试会话</el-button>
                </div>

                <section class="config-section robot-test-shell">
                  <aside class="robot-test-history">
                    <div class="test-history-head">
                      <strong>当前机器人会话</strong>
                      <span>{{ robotConversations.length }} 条</span>
                    </div>
                    <button
                      v-for="conv in robotConversations"
                      :key="conv.id"
                      class="test-history-item"
                      :class="{ active: conv.id === chatStore.currentConversationId }"
                      type="button"
                      @click="selectRobotConversation(conv.id)"
                    >
                      <span>{{ conv.title || "新对话" }}</span>
                      <small>{{ formatConvTime(conv.updated_at) }}</small>
                    </button>
                    <div v-if="robotConversations.length === 0" class="inline-empty">暂无测试会话</div>
                  </aside>

                  <main class="robot-test-chat">
                    <div class="robot-test-chat-head">
                      <div>
                        <strong>{{ activeRobot.name || activeRobot.brand.name || "未命名机器人" }}</strong>
                        <span>{{ selectedKnowledgeBaseNames.length ? selectedKnowledgeBaseNames.join("、") : "未绑定知识库" }}</span>
                      </div>
                      <el-tag :type="activeRobot.enabled ? 'success' : 'info'" effect="plain">
                        {{ activeRobot.enabled ? "已启用" : "已停用" }}
                      </el-tag>
                    </div>

                    <div class="robot-test-messages">
                      <template v-if="isCurrentRobotConversation">
                        <ChatMessage
                          v-for="message in chatStore.messages"
                          :key="message.id"
                          :message="message"
                          :thinking="chatStore.messageThinkings.get(message.id)"
                          :tool-calls="chatStore.messageToolCalls.get(message.id)"
                        />
                        <ChatMessage
                          v-if="chatStore.isStreaming || chatStore.streamingContent"
                          :message="streamingMessage"
                          :streaming="true"
                          :thinking="chatStore.streamingThinking"
                          :tool-calls="chatStore.toolCalls"
                        />
                      </template>
                      <div v-else class="robot-test-empty">
                        <el-icon :size="40"><Management /></el-icon>
                        <h3>开始测试当前机器人</h3>
                        <p>新建测试会话后，可直接验证知识库、提示词和敏感词配置效果。</p>
                        <el-button type="primary" :icon="Plus" @click="startRobotTestConversation">新建测试会话</el-button>
                      </div>
                    </div>

                    <el-alert
                      v-if="chatStore.streamError"
                      class="robot-test-error"
                      type="error"
                      show-icon
                      :closable="false"
                      :title="chatStore.streamError"
                    />
                    <ChatInput
                      :disabled="chatStore.isStreaming"
                      :knowledge-base-names="selectedKnowledgeBaseNames"
                      @send="sendRobotTestMessage"
                    />
                  </main>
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
                  <ol v-if="activeRobot.questionsEnabled !== false">
                    <li v-for="item in activeRobot.questions.slice(0, 5)" :key="item">{{ item }}</li>
                  </ol>
                  <div v-else class="inline-empty">已关闭常见问题</div>
                </section>
                <section class="preview-card">
                  <h3>快捷入口</h3>
                  <div v-if="activeRobot.toolsEnabled !== false" class="preview-tools">
                    <span v-for="tool in activeRobot.tools.slice(0, 9)" :key="tool.title" :class="tool.tone">
                      <img v-if="tool.iconUrl" :src="tool.iconUrl" :alt="tool.title" />
                      <b v-else>
                        <svg viewBox="0 0 24 24" aria-hidden="true">
                          <path :d="getToolIconPath(tool.iconName)" />
                        </svg>
                      </b>
                      {{ tool.title }}
                      <em>{{ tool.actionType === "link" ? "跳转" : "消息" }}</em>
                    </span>
                  </div>
                  <div v-else class="inline-empty">已关闭快捷入口</div>
                </section>
              </div>
            </el-tab-pane>
          </el-tabs>
        </section>
      </main>
    </div>

    <el-dialog v-model="visibilityDialogVisible" title="可见范围" width="520px">
      <el-form label-width="88px">
        <el-form-item label="当前资源">
          <span class="dialog-resource-name">{{ visibilityTarget?.name || visibilityTarget?.brand.name || "-" }}</span>
        </el-form-item>
        <el-form-item label="可见范围">
          <el-radio-group v-model="visibilityForm.mode">
            <el-radio value="all">全部账号可见</el-radio>
            <el-radio value="custom">指定账号可见</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="visibilityForm.mode === 'custom'" label="选择账号">
          <el-select
            v-model="visibilityForm.userIds"
            multiple
            filterable
            clearable
            collapse-tags
            collapse-tags-tooltip
            placeholder="请选择可见账号"
            :loading="userOptionsLoading"
            style="width: 100%"
          >
            <el-option
              v-for="user in userOptions"
              :key="user.id"
              :label="user.displayName ? `${user.displayName}（${user.username}）` : user.username"
              :value="user.id"
            />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="visibilityDialogVisible = false">取消</el-button>
        <el-button
          type="primary"
          :loading="visibilitySaving"
          :disabled="visibilityForm.mode === 'custom' && visibilityForm.userIds.length === 0"
          @click="saveRobotVisibility"
        >
          保存
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { storeToRefs } from "pinia";
import { Delete, Loading, Management, Plus, Search } from "@element-plus/icons-vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { useKnowledgeStore } from "@/stores/knowledge";
import { useChatStore } from "@/stores/chat";
import ChatInput from "@/components/ChatInput.vue";
import ChatMessage from "@/components/ChatMessage.vue";
import type { Message } from "@/api/chat";
import {
  defaultPromptConfig,
  defaultModelConfig,
  defaultModelConfigGroup,
  defaultRobotConfigCollection,
  defaultConsultPageConfig,
  defaultToolIconName,
  defaultToolIconOptions,
  getRobotConfigCollection,
  updateRobotConfigCollection,
  uploadConsultAsset,
  type ConsultHotQuestionConfig,
  type ConsultModelConfig,
  type ConsultModelConfigGroup,
  type ConsultPageConfig,
  type ConsultToolConfig,
  type RobotConfigCollection,
} from "@/api/consultPage";
import { getSensitiveWordSets, type SensitiveWordSetItem } from "@/api/sensitiveWords";
import { getUserOptions, type AdminUser } from "@/api/admin";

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
const userOptionsLoading = ref(false);
const visibilityDialogVisible = ref(false);
const visibilitySaving = ref(false);
const DEFAULT_ROBOT_LOGO_URL = "/robot-default.png";
const MAX_HOT_QUESTIONS = 48;
const sensitiveWordSets = ref<SensitiveWordSetItem[]>([]);
const userOptions = ref<AdminUser[]>([]);
const visibilityTarget = ref<ConsultPageConfig | null>(null);
const visibilityForm = ref<{ mode: ConsultPageConfig["visibilityMode"]; userIds: number[] }>({
  mode: "all",
  userIds: [],
});
const modelConfigSections = [
  {
    type: "text",
    title: "文本模型",
    description: "用于纯文本对话、知识库检索后的回答生成。",
  },
  {
    type: "multimodal",
    title: "多模态模型",
    description: "用于用户上传图片后的视觉理解和图文回答。",
  },
] as const;
const form = reactive<RobotConfigCollection>(cloneConfig(defaultRobotConfigCollection));
const knowledgeStore = useKnowledgeStore();
const chatStore = useChatStore();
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

const robotConversations = computed(() => {
  const robotId = activeRobot.value?.id;
  if (!robotId) return [];
  return chatStore.conversations
    .filter((conv) => conv.robot_id === robotId)
    .sort((a, b) => new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime());
});

const isCurrentRobotConversation = computed(() => {
  return Boolean(
    activeRobot.value?.id &&
    chatStore.selectedRobot?.id === activeRobot.value.id &&
    chatStore.currentConversationId,
  );
});

const streamingMessage = computed<Message>(() => ({
  id: -1,
  conversation_id: chatStore.currentConversationId || 0,
  role: "assistant",
  content: chatStore.streamingContent || "正在思考...",
  thinking: chatStore.streamingThinking || null,
  tool_calls: chatStore.toolCalls.length ? chatStore.toolCalls : null,
  created_at: new Date().toISOString(),
}));

onMounted(() => {
  chatStore.loadConversations();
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
  const questions = Array.isArray(robot.questions) ? [...robot.questions] : [...base.questions];
  const rawHotQuestions = Array.isArray(robot.hotQuestions) ? robot.hotQuestions : questions;
  return {
    ...base,
    ...robot,
    brand: { ...base.brand, ...(robot.brand || {}) },
    welcome: { ...base.welcome, ...(robot.welcome || {}) },
    hotQuestionsEnabled: robot.hotQuestionsEnabled !== false,
    visibilityMode: robot.visibilityMode === "custom" ? "custom" : "all",
    visibleUserIds: robot.visibilityMode === "custom" && Array.isArray(robot.visibleUserIds)
      ? normalizeUserIds(robot.visibleUserIds)
      : [],
    hotQuestionsAutoRecommend: robot.hotQuestionsAutoRecommend === true,
    questionsEnabled: robot.questionsEnabled !== false,
    toolsEnabled: robot.toolsEnabled !== false,
    voiceInputEnabled: robot.voiceInputEnabled !== false,
    inputPlaceholder: (robot.inputPlaceholder || base.inputPlaceholder).trim().slice(0, 80) || base.inputPlaceholder,
    hotQuestions: normalizeHotQuestions(rawHotQuestions),
    questions,
    tools: Array.isArray(robot.tools) ? robot.tools.map(normalizeTool) : base.tools.map(normalizeTool),
    modes: Array.isArray(robot.modes) ? robot.modes.map((item) => ({ ...item })) : base.modes.map((item) => ({ ...item })),
    sensitiveWord: {
      ...base.sensitiveWord,
      ...(robot.sensitiveWord || {}),
      wordSetIds: Array.isArray(robot.sensitiveWord?.wordSetIds) ? [...robot.sensitiveWord.wordSetIds] : [],
    },
    modelConfig: normalizeModelConfigGroup(robot.modelConfig),
    prompts: { ...base.prompts, ...(robot.prompts || {}) },
    knowledgeBaseIds: Array.isArray(robot.knowledgeBaseIds) ? [...robot.knowledgeBaseIds] : [],
  };
}

function normalizeSingleModelConfig(
  config: Partial<ConsultModelConfig> | undefined,
  modelType: ConsultModelConfig["modelType"],
): ConsultModelConfig {
  const protocol = config?.protocol;
  return {
    ...defaultModelConfig,
    ...(config || {}),
    protocol: protocol && ["openai", "openai-compatible", "dashscope-compatible", "anthropic"].includes(protocol)
      ? protocol
      : defaultModelConfig.protocol,
    modelType,
  };
}

function normalizeModelConfigGroup(raw: Partial<ConsultModelConfigGroup> | ConsultModelConfig | undefined): ConsultModelConfigGroup {
  const config = raw as Partial<ConsultModelConfigGroup> & Partial<ConsultModelConfig> | undefined;
  const hasNestedConfig = Boolean(config && ("text" in config || "multimodal" in config));
  if (hasNestedConfig) {
    return {
      text: normalizeSingleModelConfig(config?.text, "text"),
      multimodal: normalizeSingleModelConfig(config?.multimodal, "multimodal"),
    };
  }

  const legacy = config as Partial<ConsultModelConfig> | undefined;
  const group = cloneConfig(defaultModelConfigGroup);
  if (legacy?.modelType === "multimodal") {
    group.multimodal = normalizeSingleModelConfig(legacy, "multimodal");
  } else if (legacy) {
    group.text = normalizeSingleModelConfig(legacy, "text");
  }
  return group;
}

function normalizeHotQuestions(items: Array<ConsultHotQuestionConfig | string>): ConsultHotQuestionConfig[] {
  return items
    .map((item) => {
      if (typeof item === "string") {
        return { text: item.trim(), recommended: false };
      }
      return {
        text: String(item?.text || "").trim(),
        recommended: item?.recommended === true,
      };
    })
    .filter((item) => item.text)
    .slice(0, MAX_HOT_QUESTIONS);
}

function normalizeTool(tool: ConsultPageConfig["tools"][number]): ConsultToolConfig {
  return {
    ...tool,
    actionType: tool.actionType === "link" ? "link" : "message",
    iconName: defaultToolIconOptions.some((item) => item.value === tool.iconName) ? tool.iconName : defaultToolIconName,
    prompt: tool.prompt || tool.title || "",
    linkUrl: tool.linkUrl || "",
  };
}

function normalizeUserIds(ids: unknown[]): number[] {
  const result: number[] = [];
  ids.forEach((item) => {
    const parsed = Number(item);
    if (Number.isInteger(parsed) && parsed > 0 && !result.includes(parsed)) {
      result.push(parsed);
    }
  });
  return result;
}

async function ensureUserOptions() {
  if (userOptions.value.length || userOptionsLoading.value) return;
  userOptionsLoading.value = true;
  try {
    userOptions.value = await getUserOptions();
  } catch (e) {
    const message = e instanceof Error ? e.message : "账号列表加载失败";
    ElMessage.error(message);
  } finally {
    userOptionsLoading.value = false;
  }
}

function getToolIconPath(iconName?: string) {
  return defaultToolIconOptions.find((item) => item.value === iconName)?.path
    || defaultToolIconOptions.find((item) => item.value === defaultToolIconName)?.path
    || defaultToolIconOptions[0].path;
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

function openRobotVisibilityDialog(robot: ConsultPageConfig) {
  visibilityTarget.value = robot;
  visibilityForm.value = {
    mode: robot.visibilityMode === "custom" ? "custom" : "all",
    userIds: [...(robot.visibleUserIds || [])],
  };
  visibilityDialogVisible.value = true;
  ensureUserOptions();
}

async function saveRobotVisibility() {
  const target = visibilityTarget.value;
  if (!target) return;
  if (visibilityForm.value.mode === "custom" && visibilityForm.value.userIds.length === 0) {
    ElMessage.warning("请选择可见账号");
    return;
  }

  visibilitySaving.value = true;
  try {
    target.visibilityMode = visibilityForm.value.mode;
    target.visibleUserIds = visibilityForm.value.mode === "custom"
      ? normalizeUserIds(visibilityForm.value.userIds)
      : [];
    const saved = await updateRobotConfigCollection(buildPayload());
    assignConfig(saved, activeRobotId.value);
    visibilityDialogVisible.value = false;
    ElMessage.success("可见范围已更新");
  } catch (e) {
    const message = e instanceof Error ? e.message : "可见范围保存失败";
    ElMessage.error(message);
  } finally {
    visibilitySaving.value = false;
  }
}

function backToList() {
  currentView.value = "list";
}

function startRobotTestConversation() {
  if (!activeRobot.value) return;
  chatStore.startNewConversation(activeRobot.value);
  activeTab.value = "test";
}

function selectRobotConversation(id: number) {
  chatStore.selectConversation(id);
}

function sendRobotTestMessage(content: string) {
  if (!activeRobot.value) return;
  if (!isCurrentRobotConversation.value) {
    chatStore.startNewConversation(activeRobot.value);
  }
  chatStore.sendMessage(content);
}

function formatConvTime(dateStr: string) {
  if (!dateStr) return "-";
  const d = new Date(dateStr);
  const now = new Date();
  const diff = now.getTime() - d.getTime();
  if (diff < 86400000) {
    return d.toLocaleTimeString("zh-CN", {
      timeZone: "Asia/Shanghai",
      hour: "2-digit",
      minute: "2-digit",
    });
  }
  return d.toLocaleDateString("zh-CN", {
    timeZone: "Asia/Shanghai",
    month: "short",
    day: "numeric",
  });
}

function addQuestion() {
  activeRobot.value?.questions.push("请输入常见问题");
}

function removeQuestion(index: number) {
  activeRobot.value?.questions.splice(index, 1);
}

function addHotQuestion() {
  if (!activeRobot.value || activeRobot.value.hotQuestions.length >= MAX_HOT_QUESTIONS) return;
  activeRobot.value.hotQuestions.push({ text: "请输入热门问题", recommended: false });
}

function removeHotQuestion(index: number) {
  activeRobot.value?.hotQuestions.splice(index, 1);
}

function addTool() {
  activeRobot.value?.tools.push({
    title: "新入口",
    iconName: defaultToolIconName,
    iconUrl: "",
    actionType: "message",
    prompt: "请输入点击后发送的问题",
    linkUrl: "",
    tone: "blue",
  });
}

function removeTool(index: number) {
  activeRobot.value?.tools.splice(index, 1);
}

function modelBaseUrlPlaceholder(modelType: ConsultModelConfig["modelType"]) {
  const config = activeRobot.value?.modelConfig[modelType];
  if (config?.protocol === "anthropic") return "可留空使用 Anthropic 官方默认地址";
  return modelType === "multimodal"
    ? "留空时使用 config.py 中的多模态模型地址"
    : "留空时使用 config.py 中的文本模型地址";
}

function handleModelProtocolChange(modelType: ConsultModelConfig["modelType"]) {
  if (!activeRobot.value) return;
  const modelConfig = activeRobot.value.modelConfig[modelType];
  if (modelConfig.protocol === "anthropic") {
    if (!modelConfig.model || modelConfig.model === defaultModelConfig.model) {
      modelConfig.model = "claude-3-5-sonnet-latest";
    }
    if (modelConfig.baseUrl === defaultModelConfig.baseUrl) {
      modelConfig.baseUrl = "";
    }
    return;
  }

  if (!modelConfig.model || modelConfig.model.startsWith("claude-")) {
    modelConfig.model = defaultModelConfig.model;
  }
  if (!modelConfig.baseUrl) {
    modelConfig.baseUrl = defaultModelConfig.baseUrl;
  }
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

.dialog-resource-name {
  color: #1f2937;
  font-weight: 600;
  overflow-wrap: anywhere;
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

.generated-id-display {
  display: flex;
  min-height: 40px;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 0 12px;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  background: #f8fafc;
  color: #475569;
}

.generated-id-display span {
  min-width: 0;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
  font-size: 13px;
  line-height: 1.4;
  overflow-wrap: anywhere;
}

.generated-id-display em {
  flex: 0 0 auto;
  font-size: 12px;
  font-style: normal;
  color: #94a3b8;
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
  align-items: flex-start;
  margin-top: auto;
  justify-content: space-between;
  padding-top: 10px;
  gap: 10px 14px;
  flex-wrap: wrap;
}

.robot-card-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex: 1 1 160px;
  gap: 4px;
  min-width: 0;
  flex-wrap: wrap;
}

.robot-tags {
  flex: 1 1 190px;
  gap: 8px;
  min-width: 0;
  flex-wrap: wrap;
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
  margin-left: 0;
  padding: 0 5px;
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

.inline-actions {
  display: flex;
  align-items: center;
  gap: 12px;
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

.section-title-with-action {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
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

.compact-list-editor {
  gap: 12px;
}

.hot-recommend-setting {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin: -4px 0 14px;
  padding: 12px 14px;
  border: 1px solid #e8edf5;
  border-radius: 8px;
  background: #f8fafc;
}

.hot-recommend-setting strong,
.hot-recommend-setting span {
  display: block;
}

.hot-recommend-setting strong {
  color: #1f2937;
  font-size: 14px;
}

.hot-recommend-setting span {
  margin-top: 4px;
  color: #64748b;
  font-size: 12px;
  line-height: 1.6;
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

.model-config-stack {
  display: grid;
  gap: 16px;
}

.model-config-card {
  padding: 16px;
  border: 1px solid #e8edf5;
  border-radius: 8px;
  background: #f8fafc;
}

.model-config-head {
  margin-bottom: 16px;
}

.model-config-head strong,
.model-config-head span {
  display: block;
}

.model-config-head strong {
  color: #1f2937;
  font-size: 14px;
  font-weight: 700;
}

.model-config-head span {
  margin-top: 4px;
  color: #64748b;
  font-size: 12px;
  line-height: 1.6;
}

.model-config-card :deep(.el-form-item:last-child) {
  margin-bottom: 0;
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

.robot-test-page {
  min-height: 620px;
}

.robot-test-shell {
  display: grid;
  grid-template-columns: 280px minmax(0, 1fr);
  gap: 16px;
  padding: 16px;
}

.robot-test-history {
  min-height: 540px;
  max-height: 640px;
  overflow-y: auto;
  padding: 12px;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  background: #f8fafc;
}

.test-history-head,
.robot-test-chat-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.test-history-head {
  margin-bottom: 10px;
  color: #0f172a;
  font-size: 13px;
}

.test-history-head span {
  color: #64748b;
  font-size: 12px;
}

.test-history-item {
  display: flex;
  width: 100%;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
  margin-bottom: 6px;
  padding: 10px;
  border: 1px solid transparent;
  border-radius: 8px;
  background: transparent;
  color: #334155;
  text-align: left;
  cursor: pointer;
}

.test-history-item:hover,
.test-history-item.active {
  border-color: #bfdbfe;
  background: #eff6ff;
  color: #1d4ed8;
}

.test-history-item span {
  width: 100%;
  overflow: hidden;
  font-size: 13px;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.test-history-item small {
  color: #64748b;
  font-size: 12px;
}

.robot-test-chat {
  display: flex;
  min-width: 0;
  min-height: 540px;
  max-height: 720px;
  flex-direction: column;
  overflow: hidden;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  background: linear-gradient(180deg, #f8fbff 0%, #ffffff 46%);
}

.robot-test-chat-head {
  flex-shrink: 0;
  padding: 14px 16px;
  border-bottom: 1px solid #e2e8f0;
  background: rgba(255, 255, 255, 0.88);
}

.robot-test-chat-head div {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 4px;
}

.robot-test-chat-head strong {
  color: #0f172a;
  font-size: 15px;
}

.robot-test-chat-head span {
  overflow: hidden;
  color: #64748b;
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.robot-test-messages {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 18px 8px 8px;
}

.robot-test-empty {
  display: grid;
  min-height: 360px;
  place-items: center;
  align-content: center;
  gap: 10px;
  color: #94a3b8;
  text-align: center;
}

.robot-test-empty h3 {
  margin: 0;
  color: #0f172a;
  font-size: 18px;
}

.robot-test-empty p {
  max-width: 360px;
  margin: 0;
  color: #64748b;
  font-size: 13px;
  line-height: 1.7;
}

.robot-test-error {
  flex-shrink: 0;
  margin: 0 16px 10px;
}

.robot-test-chat :deep(.chat-input-wrapper) {
  padding: 0 16px 16px;
}

.robot-test-chat :deep(.chat-input-container) {
  max-width: none;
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

.tool-icon-preview svg,
.preview-tools svg {
  width: 20px;
  height: 20px;
}

.tool-icon-preview path,
.preview-tools path {
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.question-edit-row {
  display: grid;
  grid-template-columns: 32px minmax(0, 1fr) 36px;
  gap: 14px;
  align-items: center;
  padding: 10px 0;
}

.hot-question-edit-row {
  grid-template-columns: 32px minmax(0, 1fr) 68px 36px;
}

.item-count {
  color: #64748b;
  font-size: 13px;
}

.recommend-switch {
  justify-self: center;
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

.preview-tools em {
  margin-left: auto;
  color: #64748b;
  font-size: 11px;
  font-style: normal;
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
