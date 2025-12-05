# 更新日志

## 2025-12-05
- AI引擎对话测试改为页面底部固定面板，无需弹窗，支持 Ctrl+Enter 发送与滚动定位到面板。
- 面板选择逻辑改为事件委托，按钮携带 `data-id`、`data-name`，选择后徽章由“未选择”变为模型名并启用输入与发送。
- 修复 `layui` 未初始化导致交互失效的问题，表单与 `layer` 模块采用延迟加载与兜底初始化。
- 聊天接口自动补全路径逻辑增强：当 `api_url` 以 `/v1` 结尾或包含常见供应商关键字时，自动拼接到 `.../chat/completions`，避免 404。（`app/admin.py:542-548`）
- 聊天后端容错与错误提示：保持 60s 超时、异常返回统一气泡提示。（`app/admin.py:553-560`）
- 前端消息气泡样式与上下文累积，用户与模型消息分色展示。（`templates/admin_ai.html:49-55`）

## 2025-12-04
- AI引擎管理新增启用/停用滑动开关，后端切换接口。（`app/admin.py:506-516`，`templates/admin_ai.html:23`）
- 数据库 `ai_models` 表新增 `enabled` 列，默认启用并自动迁移。（`app/db.py:130-216` 附近）
- 新增 AI 模型对话测试功能与后端接口，兼容多供应商 OpenAI/DeepSeek/SiliconFlow 规范，支持多轮上下文。（`app/admin.py:518-560`）
- 管理页集成 Layui 组件与按钮，统一操作入口：新增、编辑、删除、启用/停用、测试。（`templates/admin_ai.html:8-35`，`94-127`）
- UI 优化：卡片样式、徽章标识供应商、Key 模糊显示。（`templates/admin_ai.html:16-33`）

## 说明
- 管理端接口均需登录管理员权限（`app/admin.py:14-20`）。
- 供应商 `api_url` 建议使用基础地址，例如 `https://api.openai.com/v1`、`https://api.siliconflow.cn/v1`，后端会自动补齐聊天路径。
