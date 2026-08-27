# hermes-monid-websearch

> Hermes Agent 插件，通过 Monid/TinyFish 实现免费网页搜索和抓取。

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![npm version](https://img.shields.io/npm/v/hermes-monid-websearch.svg)](https://www.npmjs.com/package/hermes-monid-websearch)
[![GitHub stars](https://img.shields.io/github/stars/ashafizullah/hermes-monid-websearch.svg)](https://github.com/ashafizullah/hermes-monid-websearch/stargazers)
[![GitHub issues](https://img.shields.io/github/issues/ashafizullah/hermes-monid-websearch.svg)](https://github.com/ashafizullah/hermes-monid-websearch/issues)

> 🇺🇸 [English](README.md) | 🇮🇩 [Bahasa Indonesia](README_ID.md)

## 这是什么？

[Hermes Agent](https://hermes-agent.nousresearch.com) 插件，将 `web_search` 和 `web_extract` 工具调用路由到 [Monid](https://monid.ai) API，由 [TinyFish](https://monid.ai/blog/tinyfish) 提供支持。

**TinyFish 100% 免费** — 搜索和抓取均为 $0/次。无需订阅，无隐藏费用。

## 为什么选择它？

| 提供商 | 搜索费用 | 抓取费用 |
|--------|---------|---------|
| SerpAPI | $25/1K 次 | — |
| Tavily | $8/1K 次 | $0.008/credit |
| Exa | $7/1K 次 | $1/1K 页 |
| Brave | $5/1K 次 | — |
| **TinyFish (本插件)** | **$0** | **$0** |

- **免费搜索** — 浏览器渲染的实时网页结果，非缓存
- **免费抓取** — 在真实浏览器中渲染任意 URL，返回干净 Markdown
- **无 LLM 参与** — TinyFish 是确定性的，返回真实网页内容
- **结果新鲜** — 可设置新鲜度窗口，最短至 60 分钟

## 安装

### 1. 获取 Monid API 密钥

1. 在 [app.monid.ai](https://app.monid.ai) 创建免费账户
2. 前往 [API Keys](https://app.monid.ai/access/api-keys) 生成密钥
3. 复制密钥（仅显示一次）

### 2. 安装插件

**选项 A：npm（推荐）**

```bash
npm install -g hermes-monid-websearch
cp -r node_modules/hermes-monid-websearch ~/.hermes/plugins/web/monid
```

**选项 B：手动安装**

```bash
git clone https://github.com/ashafizullah/hermes-monid-websearch.git
cp -r hermes-monid-websearch ~/.hermes/plugins/web/monid
```

### 3. 配置 Hermes

```bash
# 添加 Monid API 密钥
echo "MONID_API_KEY=monid_live_..." >> ~/.hermes/.env

# 启用插件
hermes plugins enable web/monid

# 设为默认后端
hermes config set web.search_backend monid
hermes config set web.extract_backend monid
hermes config set web.backend monid
```

### 4. 重启网关

```bash
hermes gateway restart
```

## 使用

配置完成后，Hermes 中的所有 `web_search` 和 `web_extract` 调用将自动通过 TinyFish 路由：

```
你：搜索最新 AI agent 信息
Hermes：[通过 TinyFish 使用 web_search — 免费]
```

```
你：抓取 https://example.com 的内容
Hermes：[通过 TinyFish 使用 web_extract — 免费]
```

## 配置

`~/.hermes/config.yaml` 中的可选设置：

```yaml
web:
  monid:
    base_url: "https://api.monid.ai"  # Monid API 端点
    timeout: 60                       # 请求超时（秒）
    max_fetch_urls: 5                 # 每次抓取的最大 URL 数 (1-10)
```

## 信任模型

TinyFish 返回**真实网页内容** — URL 是真实的，标题和摘要从实际页面提取。与基于 LLM 的搜索提供商（DeepSeek、xAI）不同，没有模型生成摘要或选择 URL。对于不受信任的输入更安全。

## API 费用

- TinyFish `/search`: **$0/次**
- TinyFish `/fetch`: **$0/次**
- Monid 账户: **免费**

您只需要一个 Monid 账户即可获取 API 密钥。密钥本身免费，TinyFish 调用不收费。

## 故障排除

### "MONID_API_KEY environment variable not set"

将密钥添加到 `~/.hermes/.env`：
```
MONID_API_KEY=monid_live_...
```

### "Monid web search returned HTTP 401"

API 密钥无效或已过期。在 [app.monid.ai/access/api-keys](https://app.monid.ai/access/api-keys) 生成新密钥。

### 插件未加载

1. 检查插件文件存在：`~/.hermes/plugins/web/monid/`
2. 检查已启用：`hermes plugins list | grep monid`
3. 清除缓存：`rm -rf ~/.hermes/plugins/web/monid/__pycache__`
4. 从单独的 shell 重启网关：`hermes gateway restart`

## 许可证

MIT © Adam Suchi Hafizullah
