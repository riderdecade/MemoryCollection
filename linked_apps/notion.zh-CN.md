# Notion 接入

## 这个 connector 做什么

Notion connector 可以收集：

- Notion search 返回的页面
- 数据库和最近的数据库行
- token 有权限读取的页面 block 内容

这些内容都会被标准化后写入本地 Memory Library 记录。

## 推荐凭证

把 Notion API token 写到：

```env
NOTION_API_TOKEN=<your-token>
```

MemoryCollection 接受两类 Notion token：

- Notion personal access token（用户身份）
- internal connection installation token（workspace 机器人身份）

## 该选哪一种

两种都能用，按场景选：

1. personal access token：最适合个人脚本、CLI workflow 或可信本地工具，token 直接使用你自己的 Notion 权限。
2. internal connection token：更适合把 MemoryCollection 当成 workspace 内的独立 bot，用显式共享的页面和数据库来控制范围。

只要 token 对目标内容有读取权限，MemoryCollection 就能使用。

## 如何创建

### 方案 A：personal access token

适合希望 token 直接以你本人权限访问 Notion 的场景。

官方文档：

- https://developers.notion.com/guides/get-started/personal-access-tokens

### 方案 B：internal connection

适合希望使用 workspace 级 bot token 的场景。

1. 打开 Notion developer portal。
2. 进入 `Internal connections`。
3. 创建新的 connection。
4. 打开它的 `Configuration`。
5. 复制 installation access token。
6. 在开始收集前，把目标页面或数据库授权给这个 connection。

官方文档：

- https://developers.notion.com/guides/get-started/internal-integrations
- https://developers.notion.com/guides/get-started/authorization

## 一个关键访问规则

只有 token 还不够。

- personal access token：只能读取你本来就有权限访问的内容。
- internal connection：必须显式授予相关页面或数据库访问权，可以在 developer portal 或页面的 `Connections` 菜单里完成。

如果 token 没有内容访问权，API 可能会报错，或者只能返回空结果。

## 本地保存位置

仓库本地方案：

1. 打开 `local.env`。
2. 添加 `NOTION_API_TOKEN=<your-token>`。
3. 不要提交 `local.env`。

通过现有 API 本地写入：

- `PUT /api/integrations/notion/link`

## 用 MemoryCollection 验证

```powershell
python -m memorycollection.cli probe-integration --connector notion
python -m memorycollection.cli collect-integration --connector notion --query memory --save
python -m memorycollection.cli collect-integration --connector notion --query 申请季 --save
```

建议先用项目名、workspace 名或主题关键词做定向 query。无 query 的宽泛抓取可能明显更慢，因为 connector 会读取多个最近页面和数据库的 block 内容。

预期行为：

- `probe-integration` 会报告本地是否配置了 token，以及 Notion API 是否接受该 token。
- `collect-integration` 会把标准化记录保存到 `data/integration_memory_store.json`。

## 常见失败

- `not_configured`：没有找到 `NOTION_API_TOKEN`。
- `auth_error`：token 无效、已撤销或格式不对。
- 搜索为空：token 能认证，但页面或数据库没有共享给它，或者 query 没命中。
- 内容不完整：connector 只能读取 token 被授权访问的页面、数据库和 block。
- 运行很慢：先缩小 query，再尝试更宽的最近内容抓取。

## 相关文件与命令

- `local.env.example`
- `src/memorycollection/integrations/notion.py`
- `python -m memorycollection.cli integrations`
- `python -m memorycollection.cli probe-integration --connector notion`
- `python -m memorycollection.cli collect-integration --connector notion --query memory --save`
