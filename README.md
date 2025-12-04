# 项目更新日志

记录本项目的开发历程与关键改动，保持持续更新。

## 2025-12-04

- 初始化项目框架：Flask 应用工厂、SQLite、Layui 前端结构
- 完成登录页面并严格对齐 `loginui.png` 原型，增加“记住我”
- 引入并配置会话管理：`Flask-Login`，支持持久登录
- 数据库迁移：为 `users` 表新增 `password_hash`、`role` 字段
- 初始化默认账户：普通用户 `Neon/123`，管理员 `admin/admin123` 与 `gm/123`
- 系统设置：支持 `app_name` 与 `logo_url`，注入模板上下文展示
- 管理后台：新增“用户管理”“系统设置”页面（Layui 表单/表格）
- 普通用户入口：新增“数据报表”“最新报告”页面占位
- 采集模块：
  - 新增 `app/crawler.py`，按关键字请求百度搜索并解析结果
  - 支持可选 `百度Cookie` 提升稳定性（后台系统设置可配置）
  - 新增接口 `GET /api/collect` 返回结构化数据（title/summary/cover/url/source）
  - 新增接口 `POST /api/save_reports` 批量保存采集结果
  - 新增 `reports` 数据表存储采集结果
  - 新增前端页面 `collect.html`，支持搜索与一键保存，侧栏增加“采集”入口
  - 增加采集数据清洗：当 `原始URL/封面/来源/标题/概要` 任一项为无效（例如为空、`未知来源`、`无标题`、非 http/https 链接）即认定为脏数据并过滤，避免落库与返回
  - 增加采集节流：每次对百度请求前强制等待 3 秒，降低被防御风险
  - 增强补全：若摘要或封面缺失，尝试获取目标页 `meta[name=description]/og:description/twitter:description` 与 `og:image/twitter:image` 进行补全

### 关键文件定位

- 采集逻辑：`app/crawler.py:25`
- 采集接口：`app/routes.py:29`
- 保存接口：`app/routes.py:40`
- 采集页面：`templates/collect.html:1`
- 菜单入口：`templates/base.html:41–49`
- 数据表创建：`app/db.py:115`
- 登录逻辑：`app/auth.py:9`
- 用户模型：`app/models.py:20`
- 管理后台：`app/admin.py:1`

### 后续规划

- 报表页接入真实数据源并分页展示，支持关键字筛选与导出
- 系统设置支持 LOGO 文件上传与预览
- 采集结果质量提升：新闻场景定制解析规则与容错增强
