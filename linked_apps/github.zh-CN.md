# GitHub 接入

## 这个 connector 做什么

GitHub connector 可以收集：

- 当前仓库 checkout 的本地 git 上下文
- 已认证账号上下文
- 匹配仓库的搜索结果、README 文本和最近 commit

没有 token 时，MemoryCollection 仍然可以在仓库目录里读取本地 git metadata。需要账号上下文或你可访问仓库的搜索结果时，建议配置 token。

## 推荐凭证

推荐使用 GitHub personal access token，并写入：

```env
GITHUB_PERSONAL_ACCESS_TOKEN=<your-token>
```

MemoryCollection 当前优先读取 `GITHUB_PERSONAL_ACCESS_TOKEN`，也兼容 `GITHUB_TOKEN`。

## 如何创建

推荐路径：fine-grained personal access token。

1. 打开 GitHub `Settings`。
2. 进入 `Developer settings`。
3. 进入 `Personal access tokens`。
4. 进入 `Fine-grained tokens`。
5. 点击 `Generate new token`。
6. 按最小权限原则选择 resource owner、repositories、expiration 和只读权限。

classic token 仍然存在，但 GitHub 官方更推荐 fine-grained token。

官方文档：

- https://docs.github.com/en/github/authenticating-to-github/creating-a-personal-access-token
- https://docs.github.com/en/rest/authentication/permissions-required-for-fine-grained-personal-access-tokens

## 最小可用权限建议

- 只读 public repository 的场景通常可以不配 token。
- 需要 private repository 记忆时，只勾选你希望 MemoryCollection 读取的仓库。
- 权限保持只读；如果不确定，先从 metadata 和 contents 所需的最小读取权限开始，不够再按 GitHub 的报错放宽。
- 如果 resource owner 是组织，token 可能需要组织审批，审批前通常只能读取 public 资源。

## 本地保存位置

仓库本地方案：

1. 打开 `local.env`。
2. 添加 `GITHUB_PERSONAL_ACCESS_TOKEN=<your-token>`。
3. 不要提交 `local.env`。

通过现有 API 本地写入：

- `PUT /api/integrations/github/link`

## 用 MemoryCollection 验证

```powershell
python -m memorycollection.cli probe-integration --connector github
python -m memorycollection.cli collect-integration --connector github --query memory --save
python -m memorycollection.cli collect-integration --connector github --query finchat --save
```

预期行为：

- `probe-integration` 会显示 connector 状态，以及是否检测到 auth token。
- `collect-integration` 会把标准化记录保存到 `data/integration_memory_store.json`。

## 常见失败

- `configured=false`：`local.env` 或当前环境里没有找到 token。
- 只能看到 public 结果：token 可能缺少组织审批或目标仓库访问权。
- 搜索为空：query 可能没有命中仓库名、描述或 README。
- 认证报错：token 可能已过期、被撤销，或缺少必要的只读 repo 访问。

## 相关文件与命令

- `local.env.example`
- `src/memorycollection/integrations/github.py`
- `python -m memorycollection.cli integrations`
- `python -m memorycollection.cli probe-integration --connector github`
- `python -m memorycollection.cli collect-integration --connector github --query memory --save`
