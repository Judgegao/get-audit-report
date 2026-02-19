#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Code4rena 报告爬虫 - 优化版本
功能包括：
- 多种URL发现策略
- 元数据管理和断点续传
- 详细日志记录
- 防封策略
- 智能内容提取
"""

import requests
import time
import os
import re
import json
import random
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse, parse_qs
import html2text
from datetime import datetime
import logging

class Code4renaAdvancedScraper:
    def __init__(self):
        self.base_url = "https://code4rena.com"
        self.reports_url = "https://code4rena.com/reports"
        
        # 设置会话
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
        })
        
        # 创建输出目录
        self.output_dir = "code4rena-report"
        os.makedirs(self.output_dir, exist_ok=True)
        
        # 元数据文件
        self.metadata_dir = "metadata"
        os.makedirs(self.metadata_dir, exist_ok=True)
        self.metadata_file = os.path.join(self.metadata_dir, "code4rena_metadata.json")
        self.metadata = self.load_metadata()
        
        # 设置日志
        self.logs_dir = "logs"
        os.makedirs(self.logs_dir, exist_ok=True)
        self.setup_logging()
        
        # HTML转Markdown配置
        self.h = html2text.HTML2Text()
        self.h.ignore_links = False
        self.h.ignore_images = False
        self.h.body_width = 0
        self.h.unicode_snob = True
        
    def setup_logging(self):
        """设置日志记录"""
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(os.path.join(self.logs_dir, 'code4rena_scraper.log'), encoding='utf-8'),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(__name__)
        
    def load_metadata(self):
        """加载元数据"""
        if os.path.exists(self.metadata_file):
            try:
                with open(self.metadata_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                self.logger.warning(f"Failed to load metadata: {e}")
        
        return {
            'reports': {},
            'last_update': None,
            'total_processed': 0
        }
    
    def save_metadata(self):
        """保存元数据"""
        try:
            self.metadata['last_update'] = datetime.now().isoformat()
            with open(self.metadata_file, 'w', encoding='utf-8') as f:
                json.dump(self.metadata, f, ensure_ascii=False, indent=2)
        except Exception as e:
            self.logger.error(f"Failed to save metadata: {e}")
    
    def discover_report_urls(self):
        """使用多种策略发现报告URL"""
        self.logger.info("Starting report URL discovery...")
        all_urls = set()
        
        # 策略1: 主页面扫描
        urls_from_main = self.get_urls_from_main_page()
        all_urls.update(urls_from_main)
        self.logger.info(f"Main page discovered {len(urls_from_main)} URLs")
        
        # 策略2: 分页获取
        urls_from_pagination = self.get_urls_from_pagination()
        all_urls.update(urls_from_pagination)
        self.logger.info(f"Pagination discovered {len(urls_from_pagination - all_urls)} new URLs")
        
        # 策略3: 尝试API端点
        urls_from_api = self.get_urls_from_api()
        all_urls.update(urls_from_api)
        self.logger.info(f"API discovered {len(urls_from_api - all_urls)} new URLs")
        
        self.logger.info(f"Discovered {len(all_urls)} unique report URLs in total")
        return list(all_urls)
    
    def get_urls_from_main_page(self):
        """从主页面获取报告URL"""
        urls = set()
        try:
            response = self.session.get(self.reports_url, timeout=30)
            response.raise_for_status()
            
            content = response.text
            
            # 基于实际观察到的数据格式，处理转义字符
            # 在HTML中JSON被转义，所以我们需要匹配转义后的格式
            pattern = r'\\\"alt_url\\\":[^,]*,\\\"contest\\\":\d+,\\\"date\\\":\\\"([^\\\"]*)\\\",\\\"findings\\\":\\\"([^\\\"]*)\\\",\\\"slug\\\":\\\"([^\\\"]+)\\\",\\\"sponsor\\\":\\\"([^\\\"]+)\\\",\\\"title\\\":\\\"([^\\\"]+)\\\",\\\"uid\\\":\\\"[^\\\"]*\\\"'
            
            matches = re.findall(pattern, content)
            self.logger.info(f"Found {len(matches)} report entries on the main page")
            
            for date, findings, slug, sponsor, title in matches:
                # 过滤有效的报告
                if slug and len(slug) > 5 and not slug.startswith('$'):
                    full_url = f"{self.base_url}/reports/{slug}"
                    urls.add(full_url)
                    
                    # 保存元数据
                    if slug not in self.metadata:
                        self.metadata[slug] = {
                            'title': title,
                            'sponsor': sponsor,
                            'date': date,
                            'findings': findings if findings else f"https://github.com/code-423n4/{slug}-findings/issues",
                            'url': full_url,
                            'status': 'discovered'
                        }
            
            self.logger.info(f"Collected {len(urls)} valid report URLs from main page")
            
        except Exception as e:
            self.logger.error(f"Failed to fetch URLs from main page: {e}")
            
        return urls
    
    def get_urls_from_pagination(self):
        """通过分页获取更多URL"""
        urls = set()
        page = 1
        max_pages = 10  # 限制最大页数
        
        while page <= max_pages:
            try:
                # 尝试不同的分页URL格式
                page_urls = [
                    f"{self.reports_url}?page={page}",
                    f"{self.reports_url}/page/{page}",
                    f"{self.base_url}/api/reports?page={page}"
                ]
                
                found_new_urls = False
                
                for page_url in page_urls:
                    try:
                        response = self.session.get(page_url, timeout=30)
                        if response.status_code == 200:
                            soup = BeautifulSoup(response.content, 'html.parser')
                            
                            page_report_urls = set()
                            for link in soup.find_all('a', href=True):
                                href = link['href']
                                if '/reports/' in href and href != '/reports':
                                    full_url = urljoin(self.base_url, href)
                                    page_report_urls.add(full_url)
                            
                            if page_report_urls and not page_report_urls.issubset(urls):
                                urls.update(page_report_urls)
                                found_new_urls = True
                                self.logger.info(f"Page {page} discovered {len(page_report_urls)} URLs")
                                break
                    
                    except Exception:
                        continue
                
                if not found_new_urls:
                    break
                
                page += 1
                time.sleep(random.uniform(1, 2))
                
            except Exception as e:
                self.logger.error(f"Failed to fetch page {page}: {e}")
                break
        
        return urls
    
    def get_urls_from_api(self):
        """尝试从API获取URL"""
        urls = set()
        
        api_endpoints = [
            "/api/reports",
            "/api/contests",
            "/api/audits"
        ]
        
        for endpoint in api_endpoints:
            try:
                api_url = urljoin(self.base_url, endpoint)
                response = self.session.get(api_url, timeout=30)
                
                if response.status_code == 200:
                    try:
                        data = response.json()
                        # 处理不同的JSON结构
                        self.extract_urls_from_json(data, urls)
                    except json.JSONDecodeError:
                        # 如果不是JSON，尝试解析HTML
                        soup = BeautifulSoup(response.content, 'html.parser')
                        for link in soup.find_all('a', href=True):
                            href = link['href']
                            if '/reports/' in href:
                                full_url = urljoin(self.base_url, href)
                                urls.add(full_url)
                
            except Exception as e:
                self.logger.debug(f"Failed to fetch API endpoint {endpoint}: {e}")
        
        return urls
    
    def extract_urls_from_json(self, data, urls):
        """从JSON数据中提取URL"""
        if isinstance(data, dict):
            for key, value in data.items():
                if isinstance(value, str) and '/reports/' in value:
                    full_url = urljoin(self.base_url, value)
                    urls.add(full_url)
                elif isinstance(value, (dict, list)):
                    self.extract_urls_from_json(value, urls)
                    
        elif isinstance(data, list):
            for item in data:
                self.extract_urls_from_json(item, urls)
    
    def extract_report_metadata(self, soup, url):
        """提取报告元数据"""
        metadata = {
            'url': url,
            'title': '',
            'date': '',
            'project_name': '',
            'contest_type': '',
            'prize_pool': '',
            'findings_count': 0
        }
        
        try:
            # 提取标题
            title_selectors = ['h1', '.title', '.report-title', 'title']
            for selector in title_selectors:
                title_elem = soup.select_one(selector)
                if title_elem:
                    metadata['title'] = title_elem.get_text().strip()
                    break
            
            # 提取项目名称（从URL或标题）
            parsed_url = urlparse(url)
            path_parts = parsed_url.path.strip('/').split('/')
            if len(path_parts) >= 2:
                metadata['project_name'] = path_parts[-1].replace('-', ' ').title()
            
            # 提取日期
            date_patterns = [
                r'\b(\d{4}-\d{2}-\d{2})\b',
                r'\b(\w+ \d{1,2}, \d{4})\b',
                r'\b(\d{1,2}/\d{1,2}/\d{4})\b'
            ]
            
            text_content = soup.get_text()
            for pattern in date_patterns:
                match = re.search(pattern, text_content)
                if match:
                    metadata['date'] = match.group(1)
                    break
            
            # 提取发现数量
            findings_patterns = [
                r'(\d+)\s*findings?',
                r'(\d+)\s*vulnerabilit',
                r'(\d+)\s*issues?'
            ]
            
            for pattern in findings_patterns:
                match = re.search(pattern, text_content, re.IGNORECASE)
                if match:
                    metadata['findings_count'] = int(match.group(1))
                    break
            
        except Exception as e:
            self.logger.warning(f"Failed to extract metadata for {url}: {e}")
        
        return metadata
    
    def extract_report_content(self, url):
        """提取报告内容"""
        try:
            self.logger.info(f"Processing: {url}")
            
            # 检查是否已处理过
            if url in self.metadata['reports']:
                self.logger.info(f"Skipping already processed report: {url}")
                return None
            
            response = self.session.get(url, timeout=30)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # 提取元数据
            metadata = self.extract_report_metadata(soup, url)
            
            # 智能内容选择
            main_content = self.select_main_content(soup)
            
            if not main_content:
                self.logger.warning(f"Could not find main content: {url}")
                return None
            
            # 清理内容
            self.clean_content(main_content)
            
            # 转换为markdown
            markdown_content = self.h.handle(str(main_content))
            
            # 后处理markdown
            markdown_content = self.post_process_markdown(markdown_content)
            
            report_data = {
                'metadata': metadata,
                'content': markdown_content,
                'extracted_at': datetime.now().isoformat(),
                'content_length': len(markdown_content)
            }
            
            return report_data
            
        except Exception as e:
            self.logger.error(f"Failed to process report {url}: {e}")
            return None
    
    def select_main_content(self, soup):
        """智能选择主要内容"""
        # 按优先级尝试不同的选择器
        content_selectors = [
            'main',
            '[role="main"]',
            '.main-content',
            '.content',
            '.report-content',
            '.markdown-body',
            'article',
            '.container .content',
            '#content',
            '.audit-report'
        ]
        
        for selector in content_selectors:
            content = soup.select_one(selector)
            if content:
                return content
        
        # 如果没有找到，尝试找到最大的内容区域
        body = soup.body if soup.body else soup
        
        # 移除头部和尾部
        for tag in body.find_all(['header', 'nav', 'footer']):
            tag.decompose()
        
        return body
    
    def clean_content(self, content):
        """清理内容"""
        # 移除不需要的元素
        unwanted_selectors = [
            'script', 'style', 'nav', 'header', 'footer',
            '.nav', '.navigation', '.breadcrumb',
            '.sidebar', '.menu', '.ads', '.advertisement',
            '[aria-hidden="true"]'
        ]
        
        for selector in unwanted_selectors:
            for element in content.select(selector):
                element.decompose()
        
        # 移除空的div和span
        for tag in content.find_all(['div', 'span']):
            if not tag.get_text().strip() and not tag.find_all():
                tag.decompose()
    
    def post_process_markdown(self, markdown):
        """后处理markdown内容"""
        # 清理多余的空行
        markdown = re.sub(r'\n\s*\n\s*\n', '\n\n', markdown)
        
        # 修复链接格式
        markdown = re.sub(r'\]\s*\(\s*/', '](https://code4rena.com/', markdown)
        
        # 清理开头和结尾的空白
        markdown = markdown.strip()
        
        return markdown
    
    def sanitize_filename(self, filename):
        """清理文件名"""
        # 移除或替换非法字符
        filename = re.sub(r'[<>:"/\\|?*]', '_', filename)
        filename = re.sub(r'\s+', '_', filename)
        filename = re.sub(r'_+', '_', filename)
        filename = filename.strip('_')
        
        # 限制长度
        if len(filename) > 100:
            filename = filename[:100]
        
        return filename
    
    def save_report(self, report_data):
        """保存报告"""
        if not report_data:
            return False
        
        try:
            metadata = report_data['metadata']
            
            # 生成文件名
            if metadata.get('project_name'):
                filename = self.sanitize_filename(metadata['project_name'])
            else:
                parsed_url = urlparse(metadata['url'])
                path_parts = parsed_url.path.strip('/').split('/')
                filename = self.sanitize_filename(path_parts[-1]) if path_parts else 'unknown_report'
            
            filepath = os.path.join(self.output_dir, f"{filename}.md")
            
            # 避免文件名冲突
            counter = 1
            original_filepath = filepath
            while os.path.exists(filepath):
                name, ext = os.path.splitext(original_filepath)
                filepath = f"{name}_{counter}{ext}"
                counter += 1
            
            # 准备markdown内容
            markdown_output = self.format_report_markdown(report_data)
            
            # 保存文件
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(markdown_output)
            
            # 更新元数据
            self.metadata['reports'][metadata['url']] = {
                'title': metadata.get('title', ''),
                'filename': os.path.basename(filepath),
                'processed_at': report_data['extracted_at'],
                'content_length': report_data['content_length']
            }
            self.metadata['total_processed'] += 1
            
            self.logger.info(f"Saved: {filepath}")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to save report: {e}")
            return False
    
    def format_report_markdown(self, report_data):
        """格式化报告markdown"""
        metadata = report_data['metadata']
        
        # 构建头部信息
        header = f"# {metadata.get('title', '未知报告')}\n\n"
        
        # 添加元数据表格
        header += "## 报告信息\n\n"
        header += "| 字段 | 值 |\n"
        header += "|------|----|\n"
        header += f"| 报告URL | {metadata['url']} |\n"
        
        if metadata.get('project_name'):
            header += f"| 项目名称 | {metadata['project_name']} |\n"
        if metadata.get('date'):
            header += f"| 日期 | {metadata['date']} |\n"
        if metadata.get('findings_count'):
            header += f"| 发现数量 | {metadata['findings_count']} |\n"
        
        header += f"| 提取时间 | {report_data['extracted_at']} |\n"
        header += f"| 内容长度 | {report_data['content_length']} 字符 |\n\n"
        header += "---\n\n"
        
        return header + report_data['content']
    
    def run(self):
        """运行爬虫"""
        self.logger.info("Starting Code4rena report scraping task...")
        
        try:
            # 发现报告URL
            report_urls = self.discover_report_urls()
            
            if not report_urls:
                self.logger.error("No report URLs found")
                return
            
            # 过滤已处理的URL
            new_urls = [url for url in report_urls if url not in self.metadata['reports']]
            self.logger.info(f"Discovered {len(report_urls)} URLs, {len(new_urls)} unprocessed")
            
            if not new_urls:
                self.logger.info("All reports are already processed")
                return
            
            # 处理报告
            successful_downloads = 0
            failed_downloads = 0
            
            for i, url in enumerate(new_urls, 1):
                self.logger.info(f"Progress: {i}/{len(new_urls)}")
                
                try:
                    # 提取报告内容
                    report_data = self.extract_report_content(url)
                    
                    # 保存报告
                    if self.save_report(report_data):
                        successful_downloads += 1
                    else:
                        failed_downloads += 1
                    
                    # 定期保存元数据
                    if i % 5 == 0:
                        self.save_metadata()
                    
                    # 随机延迟
                    delay = random.uniform(2, 5)
                    time.sleep(delay)
                    
                except Exception as e:
                    self.logger.error(f"Failed to process URL {url}: {e}")
                    failed_downloads += 1
                    continue
            
            # 最终保存元数据
            self.save_metadata()
            
            self.logger.info(f"Task completed. Success: {successful_downloads}, Failed: {failed_downloads}")
            self.logger.info(f"Reports saved in: {os.path.abspath(self.output_dir)}")
            
        except KeyboardInterrupt:
            self.save_metadata()
            self.logger.info("Task interrupted by user, metadata has been saved")
        except Exception as e:
            self.logger.error(f"Runtime error: {e}")
            self.save_metadata()

def main():
    scraper = Code4renaAdvancedScraper()
    scraper.run()

if __name__ == "__main__":
    main() 
