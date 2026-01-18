# Wiz Exporter

这是一个用于导出为知笔记（WizNote）数据的 Python 脚本。它可以将笔记导出为 Markdown 格式，并保留图片等附件。

## 功能特点

- 支持自动登录和 Token 复用
- 导出笔记为 Markdown 格式
- 自动下载并处理笔记中的图片资源
- 保持原有的文件夹结构
- 支持断点续传（跳过已存在的文件）

## 快速开始

### 1. 安装依赖

确保你已经安装了 Python 3。然后安装所需的依赖库：

```bash
pip install -r requirements.txt
```

### 2. 配置账号

复制 `.env.example` 文件为 `.env`：

```bash
cp .env.example .env
```

编辑 `.env` 文件，填入你的为知笔记账号和密码：

```ini
WIZ_USER=your_email@example.com
WIZ_PASSWORD=your_password
```

或者，你也可以直接运行脚本，脚本会提示你输入账号和密码。

### 3. 运行导出

```bash
python wiz_exporter.py
```

### 4. 查看结果

导出完成后，所有笔记将保存在 `wiz_export` 目录下。

## 文件结构

- `wiz_exporter.py`: 主程序脚本
- `requirements.txt`: 依赖列表
- `.env`: 配置文件（包含敏感信息，请勿提交到版本控制）
- `wiz_config.json`: 自动生成的登录状态文件（用于 Token 复用）
- `wiz_export/`: 导出的笔记存放目录

## 注意事项

- 首次运行时需要联网登录。
- 登录成功后，Token 会保存在 `wiz_config.json` 中，下次运行会优先尝试使用 Token 登录。
- 如果 Token 失效，脚本会自动提示重新登录。
