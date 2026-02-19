# 审计报告爬虫集合

## 1. 功能介绍

本仓库包含 3 个审计报告爬虫脚本：

- `code4rena_scraper.py`
  - 通过多种策略发现 Code4rena 报告 URL。
  - 提取正文并保存为 Markdown。
  - 使用 `code4rena_metadata.json` 做去重和断点续跑。
  - 日志输出到 `logs/code4rena_scraper.log`。

- `openzeppelin_scraper.py`
  - 抓取 OpenZeppelin Research 中安全审计相关页面。
  - 将内容转换为 Markdown，保存到 `openzepplin-report/`。
  - 使用 `openzeppelin_metadata.json` 做去重和断点续跑。
  - 日志输出到 `logs/openzeppelin_scraper.log`。

- `certora_scraper.py`
  - 抓取 Certora 报告页并提取 PDF 链接。
  - 直接下载 PDF 到 `certora-report/`。
  - 使用 `certora_metadata.json` 做去重和断点续跑。
  - 日志输出到 `logs/certora_scraper.log`。

## 2. 如何安装

### 环境要求

- Python 3.10+（建议）
- pip

### 安装依赖

```bash
pip install -r requirements.txt
```

### 安装 Playwright 浏览器（Certora 脚本需要）

```bash
python -m playwright install chromium
```

## 3. 如何使用

### Code4rena（Markdown）

```bash
python code4rena_scraper.py
```

输出：
- `code4rena-report/` 报告 Markdown
- `code4rena_metadata.json` 去重元数据
- `logs/code4rena_scraper.log` 运行日志

### OpenZeppelin（Markdown）

```bash
python openzeppelin_scraper.py
```

输出：
- `openzepplin-report/` 报告 Markdown
- `openzeppelin_metadata.json` 去重元数据
- `logs/openzeppelin_scraper.log` 运行日志

### Certora（PDF）

```bash
python certora_scraper.py
```

常用参数：
- `--download-dir` 默认：`certora-report`
- `--links-file` 默认：`certora-report/certora_pdf_links.txt`
- `--metadata-file` 默认：`certora_metadata.json`
- `--limit` 默认：`0`（处理全部）
- `--headed` 使用有界面浏览器

输出：
- `certora-report/` 下载的 PDF
- `certora-report/certora_pdf_links.txt` 发现的 PDF 链接
- `certora_metadata.json` 去重元数据
- `logs/certora_scraper.log` 运行日志
