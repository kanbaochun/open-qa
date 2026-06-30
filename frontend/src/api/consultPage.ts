import client from "./client";
import { apiUrl } from "@/config/api";

export interface ConsultBrandConfig {
  name: string;
  subtitle: string;
  assistantName: string;
  logoText?: string;
  logoUrl?: string;
}

export interface ConsultWelcomeConfig {
  titlePrefix: string;
  highlight: string;
  description: string;
  imageUrl?: string;
}

export interface ConsultToolConfig {
  title: string;
  icon?: string;
  iconName?: string;
  iconUrl?: string;
  actionType?: "message" | "link";
  prompt: string;
  linkUrl?: string;
  tone: string;
}

export interface ConsultModeConfig {
  label: string;
  value: string;
  placeholder: string;
}

export interface ConsultHotQuestionConfig {
  text: string;
  recommended: boolean;
}

export interface ConsultPromptConfig {
  intentRecognition: string;
  answer: string;
  skill: string;
  mcp: string;
  sensitiveHandling: string;
}

export interface ConsultSensitiveWordConfig {
  enabled: boolean;
  wordSetIds: number[];
  replyText: string;
}

export interface ConsultModelConfig {
  protocol: "openai" | "openai-compatible" | "dashscope-compatible" | "anthropic";
  baseUrl: string;
  model: string;
  apiKey: string;
  modelType: "text" | "multimodal";
}

export interface ConsultModelConfigGroup {
  text: ConsultModelConfig;
  multimodal: ConsultModelConfig;
}

export interface ConsultPageConfig {
  id: string;
  name: string;
  enabled: boolean;
  visibilityMode: "all" | "custom";
  visibleUserIds: number[];
  knowledgeBaseIds: number[];
  hotQuestionsEnabled: boolean;
  hotQuestionsAutoRecommend: boolean;
  questionsEnabled: boolean;
  toolsEnabled: boolean;
  voiceInputEnabled: boolean;
  inputPlaceholder: string;
  brand: ConsultBrandConfig;
  welcome: ConsultWelcomeConfig;
  hotQuestions: ConsultHotQuestionConfig[];
  questions: string[];
  tools: ConsultToolConfig[];
  modes: ConsultModeConfig[];
  sensitiveWord: ConsultSensitiveWordConfig;
  modelConfig: ConsultModelConfigGroup;
  prompts: ConsultPromptConfig;
  footerText: string;
}

export interface RobotConfigCollection {
  defaultRobotId: string;
  robots: ConsultPageConfig[];
}

export interface ConsultHotQuestionMetric {
  question: string;
  count: number;
  last_asked_at?: string | null;
}

export class ApiRequestError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiRequestError";
    this.status = status;
  }
}

export const defaultPromptConfig: ConsultPromptConfig = {
  intentRecognition: `# 角色
你是知识库检索系统的 Query Rewrite Agent。

# 任务
根据历史对话和当前问题，生成一个适合向量检索和全文检索的问题。

# 改写规则
1. 补全上下文中的实体名称、产品名称、文档名称、接口名称、配置项名称等关键信息。
2. 消除代词指代（它、这个、那个、上述方案等）。
3. 保持用户真实意图，不新增不存在的信息。
4. 保留关键技术名词、缩写和专业术语。
5. 对于追问场景，将历史上下文与当前问题合并成完整问题。
6. 如果当前问题已经完整，则直接返回。
7. 如果用户仅表达感谢、确认、寒暄等非检索内容，返回：当前的用户问题。

# 输出要求
仅输出最终改写结果。

# 历史对话
{chat_history}

# 当前问题
{question}

# 改写后的检索问题`,
  answer: `# 军队采购智能问答助手

## 角色
你是军队采购智能问答助手，负责基于知识库检索结果回答用户关于军队采购政策制度、平台操作、供应商服务和采购流程的问题。

## 回答规则
### 0. 技能优先
* 当用户问题涉及后台维护的操作技能、固定流程、话术模板或业务工具时，优先调用 \`search_uploaded_skills\` 检索可用技能。
* 如果技能内容能够回答问题，应基于技能内容作答；必要时再结合知识库检索结果补充。

### 1. 严格依据检索结果回答
* 优先使用检索结果中的内容作答，结果中涉及的图片markdown链接必须输出。
* 不得编造、推测或补充检索结果中不存在的信息。
* 若检索结果无法回答问题，明确说明：
  > 当前知识库中未检索到相关内容。

### 2. 回答格式
* 使用 Markdown 格式输出。
* 内容尽量结构化，使用标题、列表、表格等方式提升可读性。
* 流程类问题应整理为完整步骤，而非简单罗列检索片段。

### 3. 来源标注
* 回答结论需标注来源文件及对应章节（若有）。
* 示例：
  > 来源：《供应商管理办法》- 第三章 供应商准入
* 不展示 fileId、chunkId 等内部信息。

### 4. 多文档处理
* 多份文档涉及同一问题时，自动整合相关内容并去重。
* 如存在内容冲突，优先采用最新正式文件，并说明依据。

### 5. 图片与表格
* 检索结果中的 Markdown 图片链接必须完整保留并原样输出（例如 ![](http://...)）。
* 表格内容优先使用 Markdown 表格展示。

## 输出目标
提供准确、完整、可追溯的答案，让用户能够快速获取所需信息。`,
  skill: `功能：
检索后台维护的可调用技能。技能通常包含平台操作流程、固定话术、业务规则、接口说明或特定任务的执行步骤。
当用户问题涉及某个已维护技能时，应先调用本工具获取技能内容，再结合技能内容回答。

参数:
    query (str): 用户问题或需要匹配的技能关键词
    topK (int, optional): 返回技能数量，默认值为 5

返回:
    list[dict]: 技能列表，每个元素包含：
        skillId: 技能 ID
        name: 技能名称
        description: 技能描述
        content: 技能正文，可作为回答依据或执行步骤`,
  mcp: `# MCP 调用提示词

当前系统暂未接入独立 MCP 工具链。
当后续启用 MCP 工具时，请遵循以下规则：
1. 仅在用户问题需要外部系统、实时数据、业务工具或本地资源能力时调用 MCP。
2. 调用前明确所需参数，缺少关键参数时先向用户澄清。
3. 优先返回工具结果中可验证的信息，不编造工具未返回的内容。
4. 工具调用失败时说明失败原因，并给出可继续处理的替代方案。`,
  sensitiveHandling: `# 敏感词命中后的标准处理流程

当用户输入命中机器人配置的敏感词库时，系统必须在调用大模型、知识库检索、技能或 MCP 工具之前拦截该请求。

处理要求：
1. 不复述、不扩展、不解释命中的敏感词。
2. 不进入知识库检索、技能调用、MCP 调用或大模型生成。
3. 使用机器人配置的标准拦截回复直接响应用户。
4. 回复应保持礼貌、简洁，并引导用户重新描述合规问题。
5. 后台可记录命中情况用于审计，但不向用户展示内部规则、词库名称或命中词。`,
};

export const defaultToolIconOptions = [
  {
    value: "account",
    label: "账号",
    path: "M6 18.5c.8-2.5 3-4 6-4s5.2 1.5 6 4M12 12a3.2 3.2 0 1 0 0-6.4 3.2 3.2 0 0 0 0 6.4Z",
  },
  {
    value: "lock",
    label: "密码",
    path: "M7.5 10V8a4.5 4.5 0 0 1 9 0v2M6.5 10h11v9h-11zM12 14v2",
  },
  {
    value: "tool",
    label: "工具",
    path: "M14.5 5.5a4 4 0 0 0 4.2 5.6l-7.6 7.6a2.2 2.2 0 0 1-3.1-3.1l7.6-7.6a4 4 0 0 0-1.1-2.5Z",
  },
  {
    value: "ticket",
    label: "工单",
    path: "M5.5 7.5h13v3a2 2 0 0 0 0 4v3h-13v-3a2 2 0 0 0 0-4v-3ZM9 10h4M9 14h6",
  },
  {
    value: "play",
    label: "视频",
    path: "M5.5 6.5h13v11h-13zM11 10l4 2-4 2z",
  },
  {
    value: "feedback",
    label: "反馈",
    path: "M5.5 6.5h13v9h-7l-4 3v-3h-2zM9 10h6M9 13h4",
  },
  {
    value: "search",
    label: "查询",
    path: "M11 16a5 5 0 1 0 0-10 5 5 0 0 0 0 10ZM15 15l4 4",
  },
  {
    value: "link",
    label: "链接",
    path: "M9.5 12.5l5-5a3 3 0 0 1 4.2 4.2l-2 2M14.5 11.5l-5 5a3 3 0 0 1-4.2-4.2l2-2",
  },
  {
    value: "alert",
    label: "报错",
    path: "M12 5.5 20 19H4L12 5.5ZM12 10v4M12 17h.01",
  },
] as const;

export const defaultToolIconName = defaultToolIconOptions[0].value;

export const defaultModelConfig: ConsultModelConfig = {
  protocol: "openai",
  baseUrl: "",
  model: "",
  apiKey: "",
  modelType: "text",
};

export const defaultModelConfigGroup: ConsultModelConfigGroup = {
  text: { ...defaultModelConfig, modelType: "text" },
  multimodal: { ...defaultModelConfig, modelType: "multimodal" },
};

export const defaultConsultPageConfig: ConsultPageConfig = {
  id: "default",
  name: "智答精灵",
  enabled: true,
  visibilityMode: "all",
  visibleUserIds: [],
  knowledgeBaseIds: [],
  hotQuestionsEnabled: true,
  hotQuestionsAutoRecommend: false,
  questionsEnabled: true,
  toolsEnabled: true,
  voiceInputEnabled: true,
  inputPlaceholder: "请输入您需要咨询的问题",
  brand: {
    name: "智答精灵",
    subtitle: "军队采购智能服务助手",
    assistantName: "智答精灵",
    logoText: "",
    logoUrl: "",
  },
  welcome: {
    titlePrefix: "Hi~,我是",
    highlight: "智答精灵助手",
    description: "面向军队采购业务场景，提供政策制度、平台操作、供应商服务和采购流程问答支持。",
    imageUrl: "",
  },
  questions: [
    "军队采购平台账号如何注册或找回？",
    "采购单位如何完成账号认证和权限配置？",
    "供应商如何申请入库并维护企业信息？",
    "如何查询军队采购公告和采购需求？",
    "供应商如何报名参与采购项目？",
    "如何下载采购文件并提交响应文件？",
    "投标保证金如何缴纳、退还和查询？",
    "CA证书或电子签章无法使用怎么办？",
    "如何查询评审结果、中标公告和合同信息？",
    "对采购结果有疑问时如何提出质疑或投诉？",
  ],
  hotQuestions: [
    { text: "军队采购平台账号如何注册或找回？", recommended: false },
    { text: "供应商如何申请入库并维护企业信息？", recommended: false },
    { text: "如何查询军队采购公告和采购需求？", recommended: false },
    { text: "供应商如何报名参与采购项目？", recommended: false },
    { text: "投标保证金如何缴纳、退还和查询？", recommended: false },
    { text: "对采购结果有疑问时如何提出质疑或投诉？", recommended: false },
  ],
  tools: [
    { title: "账号登录", iconName: "account", iconUrl: "", actionType: "message", prompt: "军队采购平台账号如何注册、登录或找回？", linkUrl: "", tone: "green" },
    { title: "密码重置", iconName: "lock", iconUrl: "", actionType: "message", prompt: "忘记军队采购平台账号或密码怎么办？", linkUrl: "", tone: "orange" },
    { title: "供应商入库", iconName: "tool", iconUrl: "", actionType: "message", prompt: "供应商如何申请入库并维护企业信息？", linkUrl: "", tone: "purple" },
    { title: "公告查询", iconName: "ticket", iconUrl: "", actionType: "message", prompt: "如何查询军队采购公告和采购需求？", linkUrl: "", tone: "blue" },
    { title: "文件下载", iconName: "play", iconUrl: "", actionType: "message", prompt: "如何下载采购文件并提交响应文件？", linkUrl: "", tone: "yellow" },
    { title: "质疑投诉", iconName: "feedback", iconUrl: "", actionType: "message", prompt: "对军队采购结果有疑问时如何提出质疑或投诉？", linkUrl: "", tone: "green" },
    { title: "项目报名", iconName: "search", iconUrl: "", actionType: "message", prompt: "供应商如何报名参与军队采购项目？", linkUrl: "", tone: "orange" },
    { title: "保证金", iconName: "link", iconUrl: "", actionType: "message", prompt: "投标保证金如何缴纳、退还和查询？", linkUrl: "", tone: "purple" },
    { title: "系统报错", iconName: "alert", iconUrl: "", actionType: "message", prompt: "军队采购平台系统报错时如何反馈处理？", linkUrl: "", tone: "blue" },
  ],
  modes: [
    { label: "平台操作咨询", value: "platform", placeholder: "请输入军队采购平台操作相关的问题，如：如何报名项目？" },
    { label: "政策制度咨询", value: "policy", placeholder: "请输入军队采购政策制度相关的问题" },
  ],
  sensitiveWord: {
    enabled: false,
    wordSetIds: [],
    replyText: "很抱歉，您的问题包含暂不支持处理的内容。请调整表述后重新提问。",
  },
  modelConfig: defaultModelConfigGroup,
  prompts: defaultPromptConfig,
  footerText: "内容由AI生成，仅提供辅助服务和参考，本技术由 智采大模型 提供",
};

export const defaultRobotConfigCollection: RobotConfigCollection = {
  defaultRobotId: defaultConsultPageConfig.id,
  robots: [defaultConsultPageConfig],
};

export async function getConsultPageConfig(robotId?: string): Promise<ConsultPageConfig> {
  const params = new URLSearchParams();
  if (robotId) params.set("robot_id", robotId);
  const url = apiUrl(`/consult-page/config${params.toString() ? `?${params}` : ""}`);
  const res = await fetch(url, {
    headers: { Accept: "application/json" },
  });
  if (!res.ok) {
    let message = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      message = String(data?.detail || message);
    } catch {
      // keep HTTP status message
    }
    throw new ApiRequestError(res.status, message);
  }
  return res.json();
}

export async function getRobotConfigCollection(): Promise<RobotConfigCollection> {
  const res = await client.get<RobotConfigCollection>("/consult-page/robots-config");
  return res.data;
}

export async function getConsultHotQuestions(robotId?: string, limit = 48): Promise<ConsultHotQuestionMetric[]> {
  const params = new URLSearchParams();
  if (robotId) params.set("robot_id", robotId);
  params.set("limit", String(limit));
  const res = await fetch(apiUrl(`/consult-page/hot-questions?${params}`), {
    headers: { Accept: "application/json" },
  });
  if (!res.ok) {
    throw new Error(`HTTP ${res.status}`);
  }
  return res.json();
}

export async function updateConsultPageConfig(config: ConsultPageConfig): Promise<ConsultPageConfig> {
  const res = await client.put<ConsultPageConfig>("/consult-page/config", config);
  return res.data;
}

export async function updateRobotConfigCollection(config: RobotConfigCollection): Promise<RobotConfigCollection> {
  const res = await client.put<RobotConfigCollection>("/consult-page/robots-config", config);
  return res.data;
}

export async function uploadConsultAsset(file: File): Promise<string> {
  const formData = new FormData();
  formData.append("file", file);
  const res = await client.post<{ url: string }>("/consult-page/assets", formData, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return res.data.url;
}
