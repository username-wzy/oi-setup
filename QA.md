# 验证记录

最近复验：2026-12-26（v2.0.0，仅 Windows x64）。实际运行使用隔离目录与临时配置；未在真实桌面执行完整安装、未修改用户 PATH、未注册系统字体、未安装 helper 服务或启动真实 TUN。

## 已验证

| 检查 | 结果 |
|---|---|
| 本地资源 | 23 项 SHA-256 与大小逐项核对通过；默认 `ui` 的 `setup.py check` 通过 20 项引用资源 |
| 仅 Windows | 全仓库脚本、配置、文档不再包含其他平台的代码路径、资源键或启动脚本；`prepare.py` 只处理 Windows 资源 |
| 组件选择 | `select_steps` 实测：回车=8 项全部；`1,3`=software,profile；忽略顺序按固定顺序执行；`0`/`n` 取消；非法编号明确报错 |
| 更新检查 | `prepare.py --check-updates` 实测联网成功一次，识别出 VS Code 1.142.0→1.151.1、WinLibs、C/C++、CPH-NG、中文语言包、Material 图标、Office Viewer、PyYAML 等可更新项；未下载任何文件。GitHub API 无认证限流或离线时返回非零，安装器提示“无法检查更新”，不询问、不下载 |
| 更新比较逻辑 | 用构造的上游规格单测：版本变化、上游摘要变化、新增资源均能识别；仅记录旧版本号的 CRX 不再误报；无变化返回空列表 |
| 网页配置工具 | `config-builder.html` 离线单文件；预览页实际渲染检查通过；与 `config.example.json` 的 `ui` 键、默认值及完整配置结构一致 |
| Python 语法 | 7 个模块通过语法编译（setup、prepare、common、environment、proxy、browser、cdp） |
| PowerShell 语法 | 6 个 `.ps1` 的 AST 解析 0 错误 |
| 压缩包 | 重新打包并核对 CRC、逐文件与源目录一致；包内无 `config.json`、`config.yaml`、`providers/`、缓存与旧平台文件；模板凭据为空 |
| 发布 | GitHub Release v2.0.0 的 offline / scripts 两个资产已上传，远端摘要与本地一致；旧 v1.0.0 已删除 |

## 尚待目标机实测

- 未使用真实账号、密码、TOTP 原始密钥，未验证真实洛谷登录及重启后会话。
- 未使用真实订阅，未验证节点访问、管理员 helper 安装、TUN 路由接管。
- 未在真实桌面写入 profile/扩展、注册字体、创建快捷方式，未验证真实题目导入 CPH-NG 全流程。
- 未实测“确认更新后完整下载并安装”的端到端流程（版本查询与下载逻辑分别验证）。

安装器会在目标机检查这些步骤并记录失败，不会预先报告成功。真实情况下若 GitHub API 匿名限额耗尽，检查更新只跳过依赖 GitHub API 的资源并提示配额重置时间，其余上游（VS Code、Marketplace、PyPI）照常检查，未检查项继续使用本地版本。

## 历史范围

- 2026-10-17：完成初始资源准备与隔离环境验证（当时含双平台，现已移除另一平台的全部代码与资源）。
- 2026-11-06：修复轻量脚本包 Python 回退、代理 YAML 路径与 Firefox 重复下载等问题（涉及 Firefox 的部分已随该平台移除）。
- 2026-12-26：改为仅 Windows x64，基于新版 `nb.code-profile` 精简 profile，新增可选 `ui` 选项与 4 个可选 VSIX；`check` 按选项核对资源。
- 2026-12-26（v2.0.0）：彻底移除另一平台代码；安装改为交互选择组件；安装前检查更新（仅发现新版时询问）；新增离线网页配置工具 `config-builder.html`。
- 2027-01-01（v2.1.0）：新增 clangd 与格式风格配置、VJudge 登录和 Windows CI；仅发布轻量 `oi-setup-scripts.zip`，不发布新的 offline 包。v2.0.0 Release 保持不变。
- 2027-01-01（v2.1.0 修订）：轻量脚本包交互安装前检测缺失资源，可明确选择按固定清单联网修复；更新菜单也支持修复缺失资源。Clangd Windows 使用官方固定 URL 与 SHA-256，缺失 VSIX 使用 Marketplace 固定 latest 下载 URL，修复不再查询上游 metadata API。拒绝或下载失败均明确报错退出，不会隐式下载。

## 2027-01-01（v2.2 开发项：#6 #4 #3 #1 网页全量配置）

- `ui.cpp_standard`：可选 `c++23`（默认）/`c++20`/`c++17`/`c++14`/`c++11`，统一写入 `C_Cpp.default.cppStandard`、clangd `fallbackFlags`、CPH/CPH-NG 编译参数；`verify_compiler` 按所选标准编译并运行（`__cplusplus` 下限校验 C++23 用 202100L 兼容 GCC 13–16）。
- `ui.bold_font`：可选 `true`（默认）/`false`，写入 `editor.fontWeight` 为 `bold` / `normal`；修正 `ui_options` 对 `False` 的默认值回退。
- `ui.theme` 新增 `tokyo-night`（Tokyo Night，`enkia.tokyo-night` 1.1.2）；同步更新 `resources.lock.json`、`prepare.py` 扩展列表与网页预览配色；本地补入 `clangd_windows` 23.1.0、`vsix_vscode-clangd_universal` 0.6.0、`vsix_tokyo-night_universal` 1.1.2 资源（26 项哈希全部核对通过）。
- `config-builder.html` 扩展为四个选项卡，覆盖 `config.json` 全部字段（界面 10 项、洛谷、VJudge、代理、路径与浏览器）；默认输出与 `config.example.json` 完全一致，用无头 Edge 通过 CDP 实测默认值、全部字段填写、选项卡切换、重置及非法 JSON 回退。
- 验证：13 项单元测试通过；Python 全部模块编译通过；`node --check` 网页脚本通过；默认配置与 `tokyo-night + c++17 + 不加粗` 配置的 `setup.py check` 各通过 22 项资源。
- 未实测：真实 `import_profile` 写入 VS Code、真实编译运行所选标准、真实登录与代理，范围同上。

## 2027-01-01（虚拟机实测修复）

- 修复 `import_profile` 把 `keybindings` 当 JSON 解析导致 `JSONDecodeError`、profile 步骤中止（settings 未写入、扩展未安装）的问题：`keybindings.json` 为 JSONC（含 `//` 注释），现按导出文本原样写入；settings 与 snippets 仅在内容变化时备份重写。
- 更新流程复用 `--check-updates --with-specs` 解析出的下载元数据（`prepare.py --from-specs`），避免确认更新时二次查询上游 API 触发 GitHub `403 rate limit exceeded`。
- 虚拟机实测（Windows 10 x64，修复后的安装包）：`-Action install -Steps profile` 通过，写入 52 项 settings、`keybindings.json`（含注释的 JSONC）与 `cpp.json`，安装所选 6 个扩展（cpptools、vscode-office、vscode-clangd、CPH 经典版、Atom Material Icons、After Dark）；打开 `VS Code OI` 显示 After Dark 主题。`--from-specs` 在不查询上游的情况下成功复用已校验资源。单元测试 17 项通过。
- 仍未实测/未解释：该次虚拟机安装的 `login` 步骤报 `ConnectionAbortedError`（同机 VJudge 登录通过、洛谷页面可访问），需重试确认是否偶发；其余未实测范围同上。

## 2027-01-01（更新检查配额优化：ETag 缓存 + 降级提示）

- 问题：GitHub 匿名 API 仅 60 次/小时且按出口 IP 计（宿主机与 NAT 虚拟机共享），一次 `--check-updates` 需 6 次 GitHub API（WinLibs、clangd、FlClash、SF-Mono、JetBrains Mono、Nerd Fonts），多轮测试即耗尽配额并以 `403 rate limit exceeded` 整体失败。
- ETag 条件请求缓存：`prepare.fetch` 对 `api.github.com` 记住响应 `ETag`（存 `.cache/upstream-etags.json`，`BASE/.cache` 已加入 `.gitignore` 与打包排除目录，不入库、不进包）；再次查询发送 `If-None-Match`，收到 `304` 复用缓存正文。`304` 不计入 GitHub 配额。
- 降级处理：`prepare.py --check-updates` 改用 `specifications_partial()`，单个上游失败不再取消其余任务；新增 `RateLimited`（识别 `403/429` 且 `x-ratelimit-remaining: 0` 或 `retry-after`，解析 `x-ratelimit-reset` 得到本地重置时间）。输出 JSON 新增 `skipped: [{resources, reason: rate_limit|network|error, message, reset_local?, reset_at_utc?}]`，仅含资源键与错误类型，不含 URL 或凭据。
- 安装器展示：`setup.py` 的 `offer_update` 与 `update_command` 打印 `未检查 xxx：GitHub 匿名 API 配额已用尽（60 次/小时，按出口 IP 计算），预计 HH:MM 重置`；有更新项照常询问，没有更新项时说明“已检查的项目均为最新；未检查的项目继续使用本地版本”；`update` 命令返回值新增 `skipped`。
- 验证：21 项单元测试通过（新增 4 项：304 复用缓存正文并发送 `If-None-Match`、`403` 限流识别、限流上游仅跳过不中止、`--check-updates` 输出 `skipped`）。本机实测：连续检查两次后缓存 6 条；带缓存再查 6 个 GitHub API 中 5 个返回 `304`、1 个因出口 IP 轮换触发 `403`，结果 `skipped` 只列出 `flclash` 与重置时间，其余 25 项（含全部 Marketplace 扩展、VS Code、PyPI）照常比较并报告更新。
- 说明：本方案不引入任何 token；首次检查（无缓存）仍消耗 6 次配额，若同一出口 IP 已耗尽需等重置后再查。

## 2027-01-01（clangd 解析万能头修复）

- 现象：WinLibs 自带 `bits/stdc++.h`（g++ 直接编译通过），但编辑器里 clangd 报 `'bits/stdc++.h' file not found` 及大量未定义符号。
- 根因：没有 `compile_commands.json` 时 clangd 用内置回退命令（普通 clang、默认 MSVC 目标），`--query-driver` 只对真实编译命令生效，因此完全看不到 MinGW 头文件目录；且回退命令也不知道 `-std=c++23`。
- 修复：`lib/environment.py` 新增 `clangd_include_dirs()`（扫描包内编译器 `include/c++/<版本>`、`lib/gcc/x86_64-w64-mingw32/<版本>/include(+include-fixed)`、`x86_64-w64-mingw32/include`，仅取最新版本目录，编译器未安装时返回空）与 `clangd_fallback_flags()`：`clangd.fallbackFlags = ['-std=<标准>', '--target=x86_64-w64-mingw32', '-isystem', <目录>, ...]`。`--query-driver=*` 保留，用于 CPH-NG 等生成真实编译命令的场景。
- 虚拟机实测：`clangd --check` 用回退模拟（clang 驱动 + 上述 flags）对 `#include <bits/stdc++.h>` 解析 0 错误、目标三元组变为 `x86_64-w64-windows-gnu`；不加 flags 复现 4 错误。编辑器需重启 clangd（`clangd: Restart language server`）或重开 VS Code 生效。
- 验证：22 项单元测试通过（新增 `clangd.fallbackFlags` 含 `--target` 与 `-isystem` 目录清单的断言）。已知限制：若日后升级 GCC 大版本，`include/c++/<版本>` 路径变化，需重新执行 profile 步骤刷新 settings。
