# comfyui_jas_nodes

[English](README.md) | [中文](README.zh-CN.md)

这是一个用于 ComfyUI 的自定义节点项目，提供直接调用 OpenAI、Gemini、OpenRouter 的文生图与图生图节点。

## 目录

- [为什么做这个项目](#为什么做这个项目)
- [项目功能](#项目功能)
- [当前包含的节点](#当前包含的节点)
- [当前支持的提供方与模型](#当前支持的提供方与模型)
- [依赖要求](#依赖要求)
- [Quick Start](#quick-start)
- [安装方式](#安装方式)
- [API Key 配置](#api-key-配置)
- [Windows 下的环境变量配置](#windows-下的环境变量配置)
- [macOS / Linux 下的环境变量配置](#macos--linux-下的环境变量配置)
- [Base URL 支持](#base-url-支持)
- [OpenRouter 图生图尺寸说明](#openrouter-图生图尺寸说明)
- [示例 workflow](#示例-workflow)
- [日常开发和更新方式](#日常开发和更新方式)
- [普通用户的标准使用方式](#普通用户的标准使用方式)
- [调试说明](#调试说明)
- [其他说明](#其他说明)
- [安全提醒](#安全提醒)
- [License](#license)

## 为什么做这个项目

目前能找到的一些现成节点，包括部分官方节点或带平台封装的节点，经常需要额外注册、登录、绑定平台账户，或者必须走某个中间服务。

这个项目的目标很简单：只要你已经有对应平台的 API Key，就可以直接在 ComfyUI 里使用，不需要再额外登录其他平台账号。

## 项目功能

- 直接调用 OpenAI 的文生图节点
- 直接调用 OpenAI 的图生图节点
- 直接调用 Gemini / Nano Banana 的文生图节点
- 直接调用 Gemini / Nano Banana 的图生图节点
- 通过 OpenRouter 的文生图节点
- 通过 OpenRouter 的图生图节点
- 每类能力都附带示例 workflow

## 当前包含的节点

- `JAS OpenAI Text to Image [set OPENAI_API_KEY]`
- `JAS OpenAI Image Edit [set OPENAI_API_KEY]`
- `JAS Nano Banana Text to Image [set GEMINI_API_KEY]`
- `JAS Nano Banana Image Edit [set GEMINI_API_KEY]`
- `JAS OpenRouter Text to Image [set OPENROUTER_API_KEY]`
- `JAS OpenRouter Image Edit [set OPENROUTER_API_KEY]`

## 当前支持的提供方与模型

- `OpenAI`：直接调用官方图片接口
- `Gemini`：直接调用 Gemini 图片生成 / 编辑接口
- `OpenRouter`：当前支持 `openai/gpt-5.4-image-2` 与 `google/gemini-3.1-flash-image-preview`

## 依赖要求

- ComfyUI
- ComfyUI 当前使用的 Python 环境
- `requests`
- 你准备使用的提供方对应的有效 API Key

安装依赖：

```bash
python -m pip install -r requirements.txt
```

## Quick Start

1. 把本仓库 clone 到 `ComfyUI/custom_nodes/comfyui_jas_nodes`
2. 使用 `python -m pip install -r requirements.txt` 安装依赖
3. 配置你要使用的 API Key，例如 `OPENAI_API_KEY`、`GEMINI_API_KEY` 或 `OPENROUTER_API_KEY`
4. 重启 ComfyUI
5. 在节点菜单里搜索 `JAS`，或者直接导入示例 workflow

## 安装方式

### 推荐的通用安装方式

把这个项目放到 ComfyUI 的自定义节点目录里：

```text
ComfyUI/custom_nodes/comfyui_jas_nodes
```

然后重启 ComfyUI。

如果你是本地开发者，也可以自己使用 loader、软链接或其他方式把源码放在 ComfyUI 目录之外，但这只是可选方案，普通用户不需要这样做。

## API Key 配置

### OpenAI

需要环境变量：

```text
OPENAI_API_KEY
```

### Gemini

需要环境变量：

```text
GEMINI_API_KEY
```

也兼容：

```text
GOOGLE_API_KEY
```

### OpenRouter

需要环境变量：

```text
OPENROUTER_API_KEY
```

## Windows 下的环境变量配置

当前 PowerShell 会话：

```powershell
$env:OPENAI_API_KEY = "sk-..."
$env:GEMINI_API_KEY = "your-gemini-key"
$env:OPENROUTER_API_KEY = "your-openrouter-key"
```

当前 CMD 会话：

```bat
set OPENAI_API_KEY=sk-...
set GEMINI_API_KEY=your-gemini-key
set OPENROUTER_API_KEY=your-openrouter-key
```

持久写入当前 Windows 用户环境变量：

```powershell
[Environment]::SetEnvironmentVariable("OPENAI_API_KEY", "sk-...", "User")
[Environment]::SetEnvironmentVariable("GEMINI_API_KEY", "your-gemini-key", "User")
[Environment]::SetEnvironmentVariable("OPENROUTER_API_KEY", "your-openrouter-key", "User")
```

说明：

- `User` 表示写入当前用户环境变量，不是整台机器的系统级环境变量
- 通常可以在 Windows 的环境变量界面中看到这些值出现在“用户变量”里
- 修改后需要彻底重启 ComfyUI
- 已经打开的终端不会自动读取到新保存的环境变量

## macOS / Linux 下的环境变量配置

当前 shell 会话临时生效：

```bash
export OPENAI_API_KEY="sk-..."
export GEMINI_API_KEY="your-gemini-key"
export OPENROUTER_API_KEY="your-openrouter-key"
```

写入 `bash`：

```bash
echo 'export OPENAI_API_KEY="sk-..."' >> ~/.bashrc
echo 'export GEMINI_API_KEY="your-gemini-key"' >> ~/.bashrc
echo 'export OPENROUTER_API_KEY="your-openrouter-key"' >> ~/.bashrc
source ~/.bashrc
```

写入 `zsh`：

```bash
echo 'export OPENAI_API_KEY="sk-..."' >> ~/.zshrc
echo 'export GEMINI_API_KEY="your-gemini-key"' >> ~/.zshrc
echo 'export OPENROUTER_API_KEY="your-openrouter-key"' >> ~/.zshrc
source ~/.zshrc
```

然后从带这些环境变量的终端里启动 ComfyUI。

## Base URL 支持

这些节点都支持自定义 `base_url`：

- OpenAI 节点默认 `https://api.openai.com/v1`
- Gemini 节点默认 `https://generativelanguage.googleapis.com/v1beta/models`
- OpenRouter 节点默认 `https://openrouter.ai/api/v1/chat/completions`

这样你可以在兼容时接入不同的上游地址。

## OpenRouter 图生图尺寸说明

OpenRouter 图生图节点支持：

- `aspect_ratio=source`
- `preserve_source_size=true`

开启后，节点会从输入图自动推导原始宽高比例，并把原图的 `WIDTHxHEIGHT` 作为 `image_config.size` 一并传给上游接口。

需要注意：这只是向上游提出请求，最终返回尺寸仍然取决于具体模型和服务端是否真正遵守这些参数。

## 示例 workflow

- `example/text_to_image_example.json`
- `example/image_edit_example.json`
- `example/nanobanana_text_to_image_example.json`
- `example/nanobanana_image_edit_example.json`
- `example/openrouter_text_to_image_example.json`
- `example/openrouter_image_edit_example.json`

图生图示例默认需要你在 ComfyUI 的 input 目录里准备一张类似 `example_input.png` 的图片；如果导入后你改了文件名，也可以直接改节点里的输入文件名。

## 日常开发和更新方式

如果你修改了 `nodes.py`：

1. 保存文件
2. 完全重启 ComfyUI
3. 再次测试节点

在当前这个项目结构下，绝大多数功能修改都只需要改 `nodes.py`。通常不需要改 `__init__.py`，除非你调整了模块导出方式或者加载方式。

## 普通用户的标准使用方式

对于普通用户，不需要额外准备仓库外部的 loader 文件。

标准安装方式就是：

1. 把本仓库 clone 到 `ComfyUI/custom_nodes/comfyui_jas_nodes`
2. 配置所需 API Key
3. 重启 ComfyUI

之所以这样就够了，是因为本仓库自己的 `__init__.py` 已经会导出节点映射。

## 调试说明

- 最好从终端启动 ComfyUI，这样 Python 导入错误和 API 错误都能直接看到
- 如果节点没有出现，先看启动日志里是否有 `comfyui_jas_nodes` 的加载异常
- 如果上游接口报错，节点会尽量抛出 HTTP 状态码和返回内容
- 如果 OpenRouter 返回的是文本而不是图片，通常表示模型拒绝生成，或者这次只返回了文本结果
- OpenAI 的图生图节点支持可选 `MASK` 输入；如果使用 `MASK`，必须是单张输入图

## 其他说明

- OpenAI 直连节点里的 `seed` 主要是为了工作流兼容，不保证严格可复现
- Gemini 图片生成即使上游接受了 `seed`，也不保证严格可复现
- 当前直连 OpenAI 节点里，`Custom` 分辨率只对 `gpt-image-2` 做了校验
- 当前直连 OpenAI 节点里，为了匹配接口限制，`gpt-image-2` 禁用了透明背景

## 安全提醒

- 建议把 API Key 放在环境变量里，不要直接写进工作流或源码
- 不要提交真实 key、`.env` 文件或私有配置文件

## License

本项目使用 MIT License，详见 `LICENSE`。
