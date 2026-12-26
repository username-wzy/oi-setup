# 验证记录

日期：2026-10-17。实际运行使用隔离目录、专用浏览器与测试数据库。未修改日常 VS Code/浏览器配置、未修改用户 PATH、未注册系统字体、未安装 helper 服务或启动真实 TUN。

| 检查 | 结果 |
|---|---|
| 26 个本地资源 | 下载完成，按平台逐个核对 SHA-256 |
| Windows 包内 Python 3.12.10 入口 | 实际运行资源检查通过 |
| WinLibs GCC 16.2.0 | 实际以 C++23 编译运行，输入 19 输出 42 |
| 官方 VS Code + 5 个本地 VSIX | 实际导入隔离用户目录与扩展目录，C++23 / SF Mono 配置正确 |
| Edge 155 + Companion | 连续两次实际启动均启用 2.65.0 |
| 洛谷公开登录页 | 已读取，当前为用户名“下一步”流程；未提交账号 |
| 登录逻辑 | Edge 本地页面测试用户名下一步、隐藏密码过滤、图形验证码等待、TOTP 填入通过 |
| TOTP | RFC 6238 标准测试向量通过 |
| FlClash 适配 | 测试数据库与偏好文件通过，保留原订阅，验证文件 provider 的实际缓存路径 |
| 移走原安装包后的控制文件 | 隔离目录验证私有 Python 和自定义路径 provider 已复制到安装目录 |
| SF Mono | 解析字体名称表，确认常规、粗体等字重 |
| 文件保护 | 拒绝目录穿越和未知目录覆盖；升级保留旧目录；缺资源不隐式下载 |
| 静态检查 | 8 个 Python 模块通过 Python 3.8 语法检查；所有 PowerShell 脚本语法通过 |
| Linux GCC | ELF 依赖检查：g++ 最高 GLIBC 2.17，cc1plus 2.25，低于 Ubuntu 20.04 的 2.31；未运行 |

尚待目标机实测：

- 当前主机无可用 WSL 发行版，未实测 NOI Linux 软件、字体、Firefox 扩展和 systemd 服务。
- 未使用真实账号、密码、TOTP 原始密钥，未验证真实登录及重启后会话。
- 未使用真实订阅，未验证节点访问、管理员 helper 安装、TUN 路由接管。
- 未在日常桌面实际创建快捷方式或注册字体，未验证真实题目导入 CPH-NG 全流程。

安装器会在目标机检查这些步骤并记录失败，不会预先报告成功。

## 2026-11-06 维护复验

修复了轻量脚本包在 Windows 上无法执行 `prepare`、Linux `code-open`／菜单不加载本地环境、`prepare` 每次重复下载 Firefox，以及交付目录中过期完整性清单的问题；仓库根目录 `README.md` 已区分正式交付与历史阶段文件。本次复验重新核对 26 个本地资源的 SHA-256、两端 `check`、Python 与 PowerShell 语法、两个 ZIP 与源目录逐字节一致性及包内凭据为空。上文「尚待目标机实测」的范围不变。

## 2026-12-26 Windows-only 与可选配置

- 包改为仅 Windows x64：删除 `assets/linux`、Firefox XPI、Linux 版 cpptools、`setup-noilinux.sh`，`prepare.py` 的 `--platform` 只接受 `windows`。`resources.lock.json` 由 26 项改为 23 项（Windows 基础 19 项 + 4 项可选扩展）。
- 新增 `config.json` 的 `ui` 段：`theme`、`editor_font`、`terminal_font`、`solver`、`icon_theme`、`locale`。`configure` 交互选择；`import profile` 按选项写入 VS Code 设置（主题、编辑器/终端字体、图标、`cph-ng.*` 或 `cph.language.cpp.*`）并只安装对应 VSIX；`check` 按选项核对所需资源。
- 新增可选扩展：CPH（经典版）2026.11.1795106943、After Dark 1.6.4、GitHub Theme 6.8.0、Atom Material Icons 2.0.1；均从 Marketplace 取回并核对 SHA-256，清单记录真实 VSIX 直链与上游摘要。
- `profile.code-profile` 基于新版 `nb.code-profile` 精简：6 个默认扩展、50 条设置、26 个 globalState 键；清理旧 CPH、trae、copilot、inlineChat、C_Cpp.intelliSenseEngine=disabled 等失效设置，补回关闭更新/遥测/AI 与 `git.autofetch=false`。
- 复验：8 个 Python 模块语法通过；默认 `ui` 的 `check` 通过 20 项资源；20 个单选项取值逐一 `check` 全通过，组合选项通过，非法 `ui` 值明确报错；PowerShell 语法通过。
- `prepare` 覆盖全部 9 个扩展（含 4 个新增），使其可联网重建可选资源。
- 未实测：真实安装（`import profile` 实际写入 VS Code）、真实洛谷账号登录、真实订阅、TUN 提权与真实题目导入，范围同上文。
