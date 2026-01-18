import os
import sys
import requests
import getpass
import zipfile
import io
import re
import json
import time
from pathlib import Path
from dotenv import load_dotenv
from markdownify import markdownify as md

# 加载 .env
load_dotenv()

CONFIG_FILE = 'wiz_config.json'

class WizExporter:
    def __init__(self):
        self.base_url = "https://as.wiz.cn"
        self.output_dir = Path("wiz_export")
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'WizTools/1.0 (Macintosh; Intel Mac OS X 10_15_7)',
            'Accept': 'application/json'
        })
        self.token = None
        self.kb_guid = None
        self.kb_server_url = None
        self.user_id = None

    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                return None
        return None

    def save_config(self, data):
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)

    def login(self) -> bool:
        # 尝试复用 Token
        config = self.load_config()
        if config:
            self.token = config.get('token')
            self.kb_guid = config.get('kb_guid')
            self.kb_server_url = config.get('kb_server')
            self.user_id = config.get('user_id')
            
            if self.token and self.kb_guid and self.kb_server_url:
                print(f"尝试复用本地 Token ({self.user_id})...")
                # 验证 Token
                try:
                    test_url = f"{self.kb_server_url}/ks/category/all/{self.kb_guid}"
                    resp = self.session.get(test_url, params={'token': self.token}, timeout=5)
                    if resp.status_code == 200 and resp.json().get('returnCode') == 200:
                        print("Token 有效，跳过登录。")
                        return True
                    else:
                        print("Token 已失效。")
                except:
                    print("Token 验证异常。")

        # 重新登录
        user_id = os.environ.get('WIZ_USER')
        if not user_id:
            print("未在环境变量中找到 WIZ_USER，请手动输入。")
            user_id = input("请输入为知笔记账号 (Email): ")
        
        password = os.environ.get('WIZ_PASSWORD')
        if not password:
            print("未在环境变量中找到 WIZ_PASSWORD，请手动输入。")
            password = getpass.getpass("请输入为知笔记密码: ")
            
        login_url = f"{self.base_url}/as/user/login"
        payload = {
            'userId': user_id,
            'password': password
        }
        
        print(f"正在登录 `{login_url}` ...")
        
        try:
            resp = self.session.post(login_url, json=payload, timeout=15)
            data = resp.json()
            
            if data.get('returnCode') != 200:
                print(f"登录失败: {data.get('returnMessage')} (Code: {data.get('returnCode')})")
                return False
                
            result = data.get('result', {})
            self.token = result.get('token')
            self.kb_guid = result.get('kbGuid') # 个人知识库 GUID
            
            # 有时候 kbServer 可能会返回具体的服务器地址
            if 'kbServer' in result:
                self.kb_server_url = result['kbServer']
                print(f"知识库服务器: {self.kb_server_url}")
            else:
                self.kb_server_url = self.base_url

            print(f"登录成功！Token: {self.token[:8]}...")
            print(f"个人知识库 GUID: {self.kb_guid}")
            
            # 保存配置
            self.save_config({
                'token': self.token,
                'kb_guid': self.kb_guid,
                'kb_server': self.kb_server_url,
                'user_id': user_id
            })
            return True
            
        except Exception as e:
            print(f"登录异常: {e}")
            return False

    def get_all_folders(self):
        print("正在获取文件夹列表...")
        # API: /ks/category/all/{kbGuid}
        # 需要注意的是，如果不确定服务器，最好先用 base_url 试一下
        # 很多时候知识库服务 (ks) 和 账号服务 (as) 是同一个地址，或者有映射
        
        # 尝试使用 kb_server_url
        url = f"{self.kb_server_url}/ks/category/all/{self.kb_guid}"
        params = {
            'token': self.token
        }
        
        try:
            resp = self.session.get(url, params=params, timeout=15)
            data = resp.json()
            
            if data.get('returnCode') != 200:
                print(f"获取文件夹失败: {data.get('returnMessage')}")
                return []
            
            result = data.get('result', [])
            # if result:
            #     print(f"[DEBUG] 第一个文件夹示例: {result[0]}")
                
            # 执行一次 API 探测
            # self.probe_document_api()
            
            return result
        except Exception as e:
            print(f"获取文件夹异常: {e}")
            return []

    def get_documents_in_folder(self, folder_location):
        # 探测结果确认 API 路径: /ks/note/list/category/{kbGuid}
        # 参数: folder, start, count (必须提供 start 否则报错)
        
        url = f"{self.kb_server_url}/ks/note/list/category/{self.kb_guid}"
        params = {
            'token': self.token,
            'folder': folder_location,
            'start': 0,
            'count': 100,
            'orderBy': 'created',
            'ascending': 0,
            'category': folder_location # 双重保险，有的版本用 category
        }
        
        documents = []
        start = 0
        limit = 100
        
        while True:
            params['start'] = start
            params['count'] = limit
            
            try:
                resp = self.session.get(url, params=params, timeout=15)
                
                try:
                    data = resp.json()
                    if data.get('returnCode') == 200:
                        batch = data.get('result', [])
                        if not batch:
                            break
                        documents.extend(batch)
                        
                        if len(batch) < limit:
                            break # 取完了
                        
                        start += limit
                        continue
                        
                    # 如果不是 200
                    print(f"GET [{folder_location}] 返回错误: {data.get('returnMessage')} (Code: {data.get('returnCode')})")
                    break
                    
                except Exception:
                    print(f"GET [{folder_location}] 解析失败. Status: {resp.status_code}")
                    break
                    
            except Exception as e:
                print(f"GET [{folder_location}] 异常: {e}")
                break

        return documents

    def download_document(self, doc_guid, doc_title, folder_path, doc_info=None):
        # 检查文件是否已存在 (断点续传)
        safe_title = self.get_safe_title(doc_title)
        md_file_path = folder_path / f"{safe_title}.md"
        
        if md_file_path.exists():
            # 这里可以添加修改时间判断逻辑
            # 目前简单起见，如果文件存在且非空，则跳过
            if md_file_path.stat().st_size > 0:
                print(f"  [跳过] {doc_title} (文件已存在)")
                return

        # 尝试列表
        urls_to_try = [
            f"{self.kb_server_url}/ks/note/download/{self.kb_guid}/{doc_guid}",
            # f"{self.kb_server_url}/ks/document/download/{self.kb_guid}/{doc_guid}", # 已知 404
            # f"{self.kb_server_url}/ks/note/download/{doc_guid}", # 已知返回 info
            f"{self.kb_server_url}/ks/note/view/{self.kb_guid}/{doc_guid}",
            f"{self.kb_server_url}/as/user/keep/download/{doc_guid}",
        ]
        
        params = {
            'token': self.token,
            'downloadData': 1,
            'downloadInfo': 1
        }
        
        for url in urls_to_try:
            try:
                # print(f"[DEBUG] 尝试 URL: {url}")
                resp = self.session.get(url, params=params, timeout=30)
                
                if resp.status_code == 200:
                    content_type = resp.headers.get('Content-Type', '')
                    
                    # 1. 如果是 ZIP
                    if resp.content.startswith(b'PK'):
                        # print(f"  [成功] 获取到 ZIP 数据")
                        self.extract_zip_and_save(resp.content, doc_title, folder_path)
                        return

                    # 2. 如果是 JSON
                    try:
                        data = resp.json()
                        # print(f"  [DEBUG] 返回 JSON keys: {list(data.keys())}")
                        
                        if 'resources' in data:
                            resources = data['resources']
                            # if resources:
                            #     print(f"  [DEBUG] 发现 {len(resources)} 个资源")
                        
                        if 'html' in data:
                            # print(f"  [成功] 找到 HTML 内容")
                            self.save_html_content(data['html'], doc_title, folder_path, resources)
                            return
                        if 'body' in data:
                             # print(f"  [成功] 找到 Body 内容")
                             self.save_html_content(data['body'], doc_title, folder_path, resources)
                             return
                        # 检查 info 里的 objectId 或者是 dataMd5
                        # if 'info' in data:
                        #     info = data['info']
                        #     print(f"  [DEBUG] Info keys: {list(info.keys())}")
                    except:
                        pass
                    
                    # 3. 如果直接是 HTML
                    if 'text/html' in content_type or b'<html' in resp.content[:100].lower():
                        # print(f"  [成功] 直接获取到 HTML")
                        self.save_html_content(resp.content.decode('utf-8', errors='ignore'), doc_title, folder_path, [])
                        return

                    print(f"  [警告] URL {url} 返回 200 但无法识别内容类型: {content_type}")
                    
                elif resp.status_code != 404:
                    # print(f"  [DEBUG] URL {url} 返回 {resp.status_code}")
                    pass
                    
            except Exception as e:
                # print(f"  [DEBUG] URL {url} 异常: {e}")
                pass
        
        print(f"  [错误] 下载文档 {doc_title} 失败")

    def get_safe_title(self, title):
        # 1. 替换非法字符
        safe_title = re.sub(r'[\\/*?:"<>|]', "_", title)
        
        # 2. 按字节截断 (MacOS/Linux 文件名限制通常为 255 字节)
        # 中文通常 3 字节，英文 1 字节。预留 15 字节给后缀名等。
        max_bytes = 240
        encoded_title = safe_title.encode('utf-8')
        
        if len(encoded_title) > max_bytes:
            # 截取前 max_bytes 个字节，并使用 ignore 忽略截断处可能出现的半个字符
            safe_title = encoded_title[:max_bytes].decode('utf-8', errors='ignore')
            
        return safe_title

    def save_html_content(self, html_content, doc_title, folder_path, resources=None):
        try:
            # 资源目录名
            safe_title = self.get_safe_title(doc_title)
            assets_dir_name = f"{safe_title}_files"
            assets_dir = folder_path / assets_dir_name

            # 下载资源
            if resources:
                self.download_resources(resources, assets_dir)
                
                # 替换 HTML 中的资源路径
                # 假设 HTML 中引用的是 index_files/xxx.jpg
                # 我们需要替换为 assets_dir_name/xxx.jpg
                # 但是 markdownify 可能会改变路径，所以最好在 markdown 转换后替换，或者转换前替换
                # 这里简单处理：替换 "index_files/" 为 "assets_dir_name/"
                html_content = html_content.replace("index_files/", f"{assets_dir_name}/")
            
            # 转换 Markdown
            md_content = md(html_content)
            
            md_file_path = folder_path / f"{safe_title}.md"
            
            md_file_path.parent.mkdir(parents=True, exist_ok=True)
            with open(md_file_path, 'w', encoding='utf-8') as f:
                f.write(md_content)
            print(f"  [保存成功] {md_file_path}")
        except Exception as e:
            print(f"  [保存失败] {e}")

    def download_resources(self, resources, save_dir):
        if not resources:
            return
            
        save_dir.mkdir(parents=True, exist_ok=True)
        
        for res in resources:
            name = res.get('name')
            url = res.get('url')
            if not name or not url:
                continue
                
            try:
                # 检查文件是否已存在
                file_path = save_dir / name
                if file_path.exists():
                    continue
                    
                resp = self.session.get(url, timeout=30)
                if resp.status_code == 200:
                    with open(file_path, 'wb') as f:
                        f.write(resp.content)
            except Exception as e:
                print(f"  [警告] 下载资源 {name} 失败: {e}")

    def extract_zip_and_save(self, zip_data, doc_title, folder_path):
        try:
            # 检查是否是 ZIP 文件头
            if not zip_data.startswith(b'PK'):
                try:
                    content_str = zip_data[:200].decode('utf-8', errors='ignore')
                    print(f"  [错误] 返回内容不是 ZIP (前200字符): {content_str}")
                except:
                    print(f"  [错误] 返回内容不是 ZIP 且无法解码")
                return

            with zipfile.ZipFile(io.BytesIO(zip_data)) as z:
                # 寻找 HTML 文件
                html_filename = ""
                
                # 优先找 index.html
                if 'index.html' in z.namelist():
                    html_filename = 'index.html'
                else:
                    for name in z.namelist():
                        if name.endswith('.html') and not name.startswith('__'):
                            html_filename = name
                            break
                
                if html_filename:
                    html_content = z.read(html_filename).decode('utf-8', errors='ignore')
                    
                    # 转换 Markdown
                    md_content = md(html_content)
                    
                    # 处理图片资源
                    safe_title = self.get_safe_title(doc_title)
                    md_file_path = folder_path / f"{safe_title}.md"
                    
                    # 资源目录
                    assets_dir_name = f"{safe_title}_files"
                    assets_dir = folder_path / assets_dir_name
                    
                    # 解压资源文件
                    has_resources = False
                    for file in z.namelist():
                        if file != html_filename and not file.endswith('/'):
                            has_resources = True
                            target_path = assets_dir / file
                            target_path.parent.mkdir(parents=True, exist_ok=True)
                            with open(target_path, 'wb') as f:
                                f.write(z.read(file))
                    
                    # 如果有资源，尝试替换 markdown 中的引用
                    if has_resources:
                        md_content = md_content.replace("index_files/", f"{assets_dir_name}/index_files/")
                        
                    
                    # 保存 Markdown
                    md_file_path.parent.mkdir(parents=True, exist_ok=True)
                    with open(md_file_path, 'w', encoding='utf-8') as f:
                        f.write(md_content)
                    
                    print(f"  [成功] {doc_title}")
                else:
                    print(f"  [跳过] {doc_title} (未找到 HTML 内容)")

        except Exception as e:
            print(f"  [错误] 解析文档 {doc_title} 失败: {e}")

    def run(self):
        if not self.login():
            return
        
        # 创建输出根目录
        self.output_dir.mkdir(exist_ok=True)
        
        folders = self.get_all_folders()
        print(f"找到 {len(folders)} 个文件夹路径")
        
        # 先处理根目录 (Location 为 /)
        print("处理根目录...")
        root_docs = self.get_documents_in_folder("/")
        print(f"根目录下有 {len(root_docs)} 个文档")
        for doc in root_docs:
            self.download_document(doc['documentGuid'], doc['title'], self.output_dir, doc)

        # 处理其他文件夹
        for folder in folders:
            # location 可能不包含开头的 /
            location = folder
            
            # API 返回的 folder 列表通常是字符串数组，或者包含 location 的字典
            if isinstance(folder, dict):
                 location = folder.get('location', '')
            
            if not location or location == '/':
                continue
                
            print(f"处理文件夹: {location}")
            # 构建本地路径 (移除开头的 /)
            rel_path = location.strip('/')
            if not rel_path:
                continue
                
            local_path = self.output_dir / rel_path.replace('/', os.sep)
            local_path.mkdir(parents=True, exist_ok=True)
            
            docs = self.get_documents_in_folder(location)
            print(f"  {len(docs)} 个文档")
            
            # if docs:
            #     print(f"[DEBUG] 文档示例: {docs[0]}")

            for doc in docs:
                # 注意 REST API 返回的字段名可能与 XMLRPC 不同
                # 实际返回字段是 docGuid 而不是 documentGuid
                doc_guid = doc.get('docGuid')
                doc_title = doc.get('title')
                if doc_guid and doc_title:
                    self.download_document(doc_guid, doc_title, local_path)

if __name__ == "__main__":
    exporter = WizExporter()
    exporter.run()
