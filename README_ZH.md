# hermes-monid-websearch

> Hermes Agent 插件，通过 Monid/TinyFish 实现网页搜索和抓取。

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![npm version](https://img.shields.io/npm/v/hermes-monid-websearch.svg)](https://www.npmjs.com/package/hermes-monid-websearch)
[![GitHub stars](https://img.shields.io/github/stars/0xrumha/hermes-monid-websearch.svg)](https://github.com/0xrumha/hermes-monid-websearch/stargazers)
[![GitHub issues](https://img.shields.io/github/issues/0xrumha/hermes-monid-websearch.svg)](https://github.com/0xrumha/hermes-monid-websearch/issues)

> [English](README.md) | [Bahasa Indonesia](README_ID.md)

## 这是什么？

[Hermes Agent](https://hermes-agent.nousresearch.com/docs/user-guide/features/plugins) 插件，将 `web_search` 和 `web_extract` 工具调用路由到 [Monid](https://monid.ai/docs/api/overview) API，由 [TinyFish](https://monid.ai/blog/tinyfish) 提供支持。

TinyFish 官方文档目前声称搜索和抓取免费（$0/次）。本插件**没有运行时价格保护**，且在编写本文时未建立公开的配额或 SLA 保证。在生产使用前请核实 TinyFish 的定价和条款。

## 为什么选择它？

| 提供商 | 搜索费用 | 抓取费用 |
|--------|---------|---------|
| SerpAPI | $25/1K 次 | — |
| Tavily | $8/1K 次 | $0.008/credit |
| Exa | $7/1K 次 | $1/1K 页 |
| Brave | $5/1K 次 | — |
| **TinyFish (本插件)** | **目前 $0** | **目前 $0** |

- **网页搜索** — 包含标题、URL和摘要的结构化网页结果
- **网页抓取** — 获取页面，在需要时渲染JavaScript密集型页面，并返回所请求格式的干净提取内容
- **抓取缓存** — 通过 `fetch_ttl` 控制缓存（省略为 TinyFish 默认值，0 为抓取实时内容）

## 安装

### 1. 获取 Monid API 密钥

1. 在 [app.monid.ai](https://app.monid.ai) 创建账户
2. 前往 [API Keys](https://app.monid.ai/access/api-keys) 生成密钥
3. 复制密钥（仅显示一次）

### 2. 安装插件

```bash
hermes plugins install 0xrumha/hermes-monid-websearch --enable
```

### 3. 配置 Hermes

通过运行 `hermes tools` 并按照提示配置 `MONID_API_KEY`，或将密钥添加到 `hermes config env-path` 打印的 env 文件中。不要在 shell `echo` 命令中粘贴 API 密钥。

设置按能力的后端：

```bash
hermes config set web.search_backend monid
hermes config set web.extract_backend monid
```

建议按能力配置后端；如果您有意为两种能力使用同一后端，`web.backend` 可作为共享回退选项。

如果 Hermes 网关正在运行，请重启以应用更改：

```bash
hermes gateway restart
```

## 使用

配置完成后，Hermes 中的所有 `web_search` 和 `web_extract` 调用将通过 TinyFish 路由：

```
你：搜索关于 AI agent 的最新新闻
Hermes：[通过 TinyFish 使用 web_search]
```

```
你：抓取 https://example.com 的内容
Hermes：[通过 TinyFish 使用 web_extract]
```

## 配置

`~/.hermes/config.yaml` 中的可选设置：

```yaml
web:
  monid:
    base_url: "https://api.monid.ai"  # Monid API 端点
    timeout: 60                       # 请求超时（秒）
    max_fetch_urls: 5                 # 每次抓取的最大 URL 数 (1-10)
    fetch_ttl: 0                      # 抓取缓存提示（见下文）
```

### fetch_ttl

`fetch_ttl` 选项控制 TinyFish 抓取缓存：

- **省略** — 使用 TinyFish 的默认缓存行为。
- **0** — 请求实时抓取，绕过缓存。
- **正整数** — 接受比该秒数更年轻的缓存条目。

## 信任与隐私

- **查询文本和抓取的 URL 会离开本机**，发送到 Monid/TinyFish。请勿通过本插件发送密钥、令牌化数据或私有 URL。
- **返回的内容是第三方不受信任的内容。** 搜索结果和抓取的页面可能包含提示注入、误导性文本或恶意标记。将所有输出视为不受信任。
- **TinyFish 可能默认缓存抓取结果。** 当需要实时内容时，请使用 `fetch_ttl: 0`。

## 故障行为

当 Monid 调用失败时（网络错误、无效 API 密钥、上游超时等），错误会传递给调用者。**Hermes 不会静默回退到另一个后端。** 如果需要回退行为，请手动配置其他后端。

## 费用

- TinyFish `/search`：目前 $0/次，参见 [TinyFish 文档](https://docs.tinyfish.ai/search-api)
- TinyFish `/fetch`：目前 $0/次，参见 [TinyFish 文档](https://docs.tinyfish.ai/fetch-api)

**本插件没有运行时价格保护。** 在编写本文时未建立公开的配额或 SLA 保证。在生产使用前，请在 [TinyFish Search](https://docs.tinyfish.ai/search-api) 和 [TinyFish Fetch](https://docs.tinyfish.ai/fetch-api) 核实 TinyFish 的定价和条款。

## 兼容性和测试

在本地运行 provider 单元测试：

```bash
python -m unittest -v test_provider_extract.py
```

Dispatcher 集成测试需要已安装的 `hermes-agent` 或 `HERMES_AGENT_PATH` 环境变量：

```bash
python -m unittest -v test_hermes_dispatcher.py
```

Dispatcher 集成测试针对 CI 中固定的 hermes-agent 版本（当前为 0.19.0）进行验证，其他 Hermes 版本可能需要调整。

## 故障排除

### "MONID_API_KEY environment variable not set"

将密钥添加到 `hermes config env-path` 打印的 env 文件中：

```
MONID_API_KEY=[REDACTED]
```

### "Monid web search returned HTTP 401"

API 密钥无效或已过期。在 [app.monid.ai/access/api-keys](https://app.monid.ai/access/api-keys) 生成新密钥。

### 插件未加载

1. 确认插件已安装：`hermes plugins list --plain --no-bundled | grep monid`
2. 确认已启用：`hermes plugins enable web-monid`
3. 重启网关：`hermes gateway restart`

## 许可证

MIT © Adam Suchi Hafizullah

由 [0xrumha](https://github.com/0xrumha) 维护
