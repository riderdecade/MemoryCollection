# Linked App 接入指南

这个目录是 MemoryCollection 面向用户和挂载 agent 的公共接入说明入口，专门放 token 类和账号类 connector 的配置方法。

当前指南：

- `linked_apps/github.zh-CN.md`：如何创建和配置 GitHub personal access token，用于仓库记忆收集。
- `linked_apps/notion.zh-CN.md`：如何创建和配置 Notion API token，用于页面和数据库记忆收集。

预留扩展位：

- `linked_apps/_template.zh-CN.md`：新增 connector 指南时先复制这个模板。
- 后续每个 app 统一新增 `<connector_id>.md` 和 `<connector_id>.zh-CN.md`

规则：

1. setup 步骤必须和真实 env key、CLI/API 命令保持一致。
2. token 创建和权限细节要链接到厂商官方文档。
3. secret 只能放到 `local.env` 或现有 link API，本目录不允许指导用户把 secret 发到聊天里。
