# OI 本地竞赛环境（Windows x64）

Windows 离线竞赛环境安装器（仅支持 Windows x64，不再包含其他平台功能）。使用系统已有的 Edge；安装阶段不下载缺失资源，只有洛谷登录、访问网站、明确执行订阅刷新或确认同步更新时才联网。

## 安装内容

| 项目 | 内容 |
|---|---|
| VS Code | 官方稳定版 1.142.0 |
| C++23 | WinLibs GCC 16.2.0 UCRT |
| 代理 | FlClash 0.9.1，helper 服务 + TUN |
| 浏览器 | 系统 Edge，独立配置目录 |
| 浏览器扩展 | Competitive Companion 2.65.0，本地加载 |
| 字体 | SF Mono 全套，JetBrains Mono / JetBrainsMono Nerd Font 常规字重 |
| Python | 包内私有 Python 3.12.10，仅用于运行安装脚本 |

安装按组件进行，可在运行后勾选需要的部分，不再强制一次性全部安装。

## 可选配置（ui）

`config.json` 的 `ui` 段决定界面与扩展；`configure` 命令会逐项询问并保存，也可先用离线网页工具 `config-builder.html` 点选并导出。

| 键 | 可选值 | 默认 | 说明 |
|---|---|---|---|
| `theme` | `light-modern`、`dark-modern`、`light`、`dark`、`after-dark`、`tokyo-night`、`github-light`、`github-dark` | `after-dark` | 颜色主题；After Dark / Tokyo Night / GitHub Theme 会随包附带对应扩展 |
| `editor_font` | `sf-mono`、`jetbrains`、`nerd-font` | `sf-mono` | 编辑器字体 |
| `terminal_font` | `sf-mono`、`jetbrains`、`nerd-font` | `nerd-font` | 终端字体 |
| `solver` | `cph-ng`（洛谷）、`cph`（经典版） | `cph-ng` | 刷题插件，二选一；分别写入 `cph-ng.*` 或 `cph.language.cpp.*` 设置 |
| `icon_theme` | `material`、`atom-material`、`none` | `atom-material` | 文件图标主题 |
| `locale` | `zh-cn`、`en` | `zh-cn` | 界面语言，同时影响启动参数 `--locale` |
| `language_server` | `clangd` | `clangd` | C++ 语言服务器；`fallbackFlags` 显式指向包内 MinGW 头文件并锁定 mingw 目标，无 `compile_commands.json` 时也能解析 `bits/stdc++.h` 万能头 |
| `format_style` | `webkit`、`llvm`、`google`、`chromium`、`mozilla`、`gnu`、`microsoft`、`file` | `webkit` | C/C++ clang-format 默认格式 |
| `cpp_standard` | `c++23`、`c++20`、`c++17`、`c++14`、`c++11` | `c++23` | C++ 语言标准；统一写入 `C_Cpp.default.cppStandard`、clangd `fallbackFlags`、CPH/CPH-NG 编译参数与编译器验证 |
| `bold_font` | `true`、`false` | `true` | 是否加粗编辑器字体；写入 `editor.fontWeight`（`bold` / `normal`） |

不论选择哪项，C/C++ 扩展与 Office Viewer 都会安装；编译器统一指向包内 `compiler/bin/g++.exe`，C++ 标准默认 `c++23`（可按 `cpp_standard` 切换），快捷方式与 Companion 使用 27121 端口。

VS Code / 扩展后台更新、Git 自动拉取、遥测和内置 AI 功能默认关闭。当前账号步骤为洛谷网页登录，没有 GitHub 登录步骤。

## 网页配置工具（config-builder.html）

包内自带离线网页 `config-builder.html`，双击用 Edge 打开即可，不联网、不上传、不保存数据。页面分四个选项卡，覆盖 `config.json` 的全部字段：

- **界面与编辑器**：颜色主题（含 Tokyo Night）、编辑器 / 终端字体、字体加粗、刷题插件、图标主题、界面语言、C++ 语言标准、clangd 与 clang-format 格式。
- **账号登录**：洛谷（用户名、UID、密码、TOTP、超时；高级：登录页 / 主页 URL、允许 origin、CSS 选择器）与 VJudge（用户名、密码、超时及同样的高级项）。
- **代理**：本地 YAML、订阅地址、FlClash 数据目录、混合端口、测试网址、是否测试连通性。
- **路径与高级**：安装目录、profile 文件、资源清单、Edge 路径、Companion 端口。
- 右侧实时预览 VS Code 界面、代码字体 / 加粗效果与终端（配色为示意，实际以主题扩展为准）；下方实时生成完整 `config.json`，可复制 `ui` 段、复制全部或下载。
- 留空的 URL、origin 列表、路径、端口会回退为默认值；非法 JSON 选择器会回退为 `{}`；若填写了账号、密码、TOTP 或订阅地址，下载文件即含敏感信息，请妥善保管。

选好后把下载的 `config.json` 放到包目录（或替换已有文件），重新运行安装器并只装 `profile` 步骤即可应用界面配置与扩展。

## 开始安装

1. 将完整包解压到可写目录，不要在 ZIP 内运行，建议预留至少 10 GB 空间。需要系统已有较新的 Edge。
2. 用 `config-builder.html` 设置界面、账号、代理与路径（也可跳过，使用默认值），下载并覆盖本目录 `config.json`；或编辑 `config.json`、运行 `configure` 交互填写。也可直接把本地 Clash/Mihomo 配置放到 `assets/proxy/config.yaml`（连同文件型 providers）。
3. 双击 `install-windows.cmd`。脚本会：
   - 交互列出 9 个可安装组件（`software`、`compiler`、`profile`、`fonts`、`browser`、`shortcuts`、`proxy`、`login`、`vjudge-login`），输入编号用逗号分隔选择，**直接回车 = 全部安装**，输入 `0` 或 `n` 取消；不选 `proxy`、`login`、`vjudge-login` 时不会启动代理或尝试登录。
   - 在安装前联网**检查软件更新**：仅查询上游版本号；检查失败（离线）或没有新版本时不会下载任何东西，直接按本地版本安装；只有发现新版本时才询问是否联网同步更新，默认 `N`。
   - 若这是轻量脚本包且本地资源缺失，安装前会先列出缺失项并询问是否按固定清单联网下载，默认 `N`；拒绝下载或下载失败会明确报告缺失并退出，不会在安装过程中隐式下载。
   - 随后按所选组件顺序执行；普通步骤使用当前用户，代理服务和 TUN 会要求管理员（UAC）。
4. 完成后从桌面 `VS Code OI` 打开编辑器；代理、登录、菜单由 `OI Control` 等快捷方式管理。

交付包的账号、密码、TOTP 密钥、订阅地址为空；填写后按本地私密文件保存，脚本会收紧权限。不要把填好凭据的包发送给他人。

## 命令

在解压目录打开 PowerShell。入口使用包内 Python，无需全局安装 Python。

```powershell
# 本地资源校验（按当前 ui 选项核对所需资源）
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup-windows.ps1 -Action check
# 交互填写本地配置（账号、密码、TOTP、订阅，以及 ui 选项）
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup-windows.ps1 -Action configure
# 明确联网获取订阅；已有本地 YAML 时省略
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup-windows.ps1 -Action refresh
# 完整安装（交互选择组件 + 检查更新）
.\install-windows.cmd
# 非交互：只安装或重做指定组件（跳过选择与更新询问）
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup-windows.ps1 -Action install -Steps software,profile
# 切换 ui 选项后只重做 profile 步骤（先退出 VS Code）
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup-windows.ps1 -Action install -Steps profile
# 检查并同步软件资源（仅发现新版本时询问；也可在 OI Control 菜单第 8 项）
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup-windows.ps1 -Action update
# 重试未通过步骤
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup-windows.ps1 -Action resume
```

## 本地配置

路径支持相对本目录的路径；支持 `%LOCALAPPDATA%` 等环境变量，可使用正斜杠。

| 字段 | 用途 |
|---|---|
| `root` | 安装位置，默认 `%LOCALAPPDATA%/OI-Setup` |
| `profile` | profile 文件，默认 `profile.code-profile` |
| `ui.*` | 可选界面与扩展，见上表 |
| `luogu.username` | 登录名：用户名、UID、手机或邮箱 |
| `luogu.uid` | 建议填写，用来核对实际账号；使用登录别名时应填写 |
| `luogu.password` | 洛谷密码 |
| `luogu.totp_secret` | Base32 原始密钥或完整 `otpauth://` 地址，不是临时六位验证码 |
| `luogu.timeout_seconds` | 手工验证码与登录等待时间，默认 300 秒 |
| `luogu.selectors` | 页面变化时可配置 `username`、`username_submit`、`password`、`submit`、`otp`、`otp_submit` CSS 选择器 |
| `vjudge.username` | VJudge 登录用户名 |
| `vjudge.password` | VJudge 登录密码 |
| `vjudge.login_url` / `home_url` | VJudge 登录页和主页，默认官方站点 |
| `vjudge.allowed_origins` | VJudge 登录允许的来源域名 |
| `browser.edge_executable` | Edge 不在标准位置时填写本地程序路径 |
| `proxy.local_yaml` | 本地 YAML，默认 `assets/proxy/config.yaml` |
| `proxy.subscription_url` | 仅在明确执行 `refresh` 时使用 |
| `proxy.test_connectivity` | 默认 true，启动后经代理访问测试网站；断网安装可设 false，仅核对 TUN、网卡和路由 |
| `proxy.test_url` | 联网代理测试网址，默认洛谷主页 |

登录会填写用户名、点击下一步、填写密码并自动计算 TOTP。图形验证码等待手工完成，密码和 TOTP 不会无限重复提交。系统时间须准确。登录状态保存在独立浏览器目录，成功后以同一目录正常打开浏览器。

## 代理、PATH 和日常使用

YAML 必须包含 `proxies` 或 `proxy-providers`。离线安装拒绝未缓存的 HTTP provider，需先执行 `refresh` 或提供文件型 provider。刷新会缓存订阅和远程 providers；GeoIP、GeoSite、MMDB、ASN 数据库均已备好。运行中的代理需停止后再启动，才能应用刷新结果。

混合代理端口默认 17890。控制接口只绑定 `127.0.0.1:9090`，随机控制密钥保存在安装目录。启动检查 TUN 开关、实际网卡与路由；联网测试开启时，还检查测试网站是否能经本地代理访问，失败会尝试停止本次启动。

未选择 `proxy` 组件时不会启动代理或要求管理员权限。选择后安装时启动代理，之后通过菜单或快捷方式手动控制。未配置随操作系统开机启动；helper 为手动启动。

FlClash 使用真实支持目录 `%APPDATA%/com.follow/clash`。配置与数据库修改前备份，其他订阅条目保留。请先退出已有 FlClash 窗口；已存在的 helper 属于其他安装路径时会报告冲突并保留原服务。普通安装请保持 `proxy.flclash_data` 默认值。

安装器自动将安装目录的 `compiler/bin`、`vscode/bin` 加入**当前用户 PATH**，保留已有内容并去重，修改前保存 `path-before.json`。重新打开终端后可使用 `g++` 和 `code`；C/C++ 与刷题插件会写入编译器绝对路径。

字体安装到当前用户目录。SF Mono 来自指定的 [supercomputra/SF-Mono-Font](https://github.com/supercomputra/SF-Mono-Font)，固定提交记录在清单中。

桌面提供 `VS Code OI`、`Luogu`、`Proxy Start`、`Proxy Stop`、`Proxy Status`、`Luogu Login`、`OI Control` 七个快捷方式。快捷方式所需控制脚本复制到安装目录的 `control/`，并复制私有 Python；安装后可移走原安装包，此后修改 `control/config.json`。升级和补装仍需完整资源包。

Edge 的 Companion 每次由 `Luogu` 专用快捷方式加载本地扩展目录，请使用该快捷方式。当前 Edge 155 已验证连续两次启动均启用。浏览器策略或未来版本阻止此方式时，脚本会报错；可在专用窗口 `edge://extensions` 开启开发者模式，加载安装目录的 `competitive-companion` 文件夹。

刷题插件与 Companion 使用 27121 端口。先从 `VS Code OI` 打开本地代码目录，再在题目页面点击绿色加号。已验证扩展安装与端口配置，真实题目导入的完整链路仍需在目标机确认。

## 更新资源和“最新版”

本包 VS Code 1.142.0 是准备时官方稳定通道返回的版本。离线安装固定版本；之后发布更新时，先联网更新资源，再离线安装。`prepare` 会查询上游最新稳定版；FlClash 固定 v0.9.1、私有 Python 固定 3.12.10、Edge 扩展 CRX 使用固定 `prodversion=155.0.0.0`，这三项为兼容适配而锁定，不会随 `prepare` 升级。

**运行安装脚本时的自动检查**：`install`（交互模式）开始前会调用 `prepare.py --check-updates` 只查询版本。检查失败或没有新版本时不下载、不更新；发现新版本时列出变更并询问 `是否联网同步更新以上项目？[y/N]`，选 `y` 才下载。确认更新后会复用刚才检查得到的下载元数据（`prepare.py --from-specs`），不再二次查询上游 API，避免重复消耗 GitHub 匿名配额（60 次/小时）；`python prepare.py --check-updates --with-specs` 可查看这份计划。`-Steps` 非交互模式跳过该询问。

**GitHub 匿名配额（60 次/小时，按出口 IP 计算）**：
- 对 `api.github.com` 的查询会记住 `ETag` 并存在 `.cache/upstream-etags.json`（本地缓存，不打包、不入库）。下次检查带 `If-None-Match` 发送，上游返回 `304 Not Modified` 时复用上次内容，**这类请求不消耗配额**；所以同一台机器首次检查后，重复检查基本不再占额度。
- 配额真的用尽时不再整体失败：`--check-updates` 的 JSON 多出 `skipped` 字段，列出未检查的资源、原因（`rate_limit` / `network` / `error`）与配额重置时间；VS Code、Marketplace 扩展、PyPI 等不依赖 GitHub API 的项目照常检查并正常提示更新。
- 安装器会打印 `未检查 xxx：GitHub 匿名 API 配额已用尽（60 次/小时，按出口 IP 计算），预计 HH:MM 重置`，未检查的项目继续使用本地版本，稍后重试即可。宿主机与虚拟机经 NAT 共用出口 IP，因而共享这 60 次额度。
轻量脚本包在交互安装前另行检测缺失资源；缺失时询问是否执行 `prepare.py --repair` 按固定清单补齐资源，拒绝或下载失败会退出，不会隐式下载或继续伪装为完整离线包。

下列命令需要完整包自带的私有 Python；轻量脚本包缺少该资源时，`setup-windows.ps1` 会自动回退到系统 Python 3，也可直接执行 `python prepare.py`（或 `py -3 prepare.py`）。

```powershell
# 仅更新 VS Code 稳定版
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup-windows.ps1 -Action prepare -VSCodeOnly
# 联网更新全部资源
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup-windows.ps1 -Action prepare
# 按固定清单修复，不查询新版本
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup-windows.ps1 -Action prepare -Repair
# 单独检查是否有更新（输出 JSON，不下载）
python prepare.py --check-updates
```

清单记录来源、版本、大小、SHA-256。优先使用上游公布的摘要；上游未公布摘要时，以本次下载摘要核对后续文件完整性。GitHub API 限流时可使用 `--repair`，它复用包内已锁定的资源元数据；Clangd Windows 包已固定官方 URL 和 SHA-256，修复时无需查询 GitHub Release API。只更新 VS Code 不依赖 GitHub API。

轻量脚本包不含二进制资源，需先用系统 Python 3.8+ 执行 `python prepare.py` 补齐资源。`setup-windows.ps1 -Action prepare` 在缺少私有 Python 时会自动回退系统 Python 3；`install`、`resume` 等安装动作仍需完整资源。完整离线包可直接安装。

## 打包发布（维护者）

仓库只跟踪脚本和清单，`assets/` 与打包产物不入库。维护者机器上 `assets/` 已备齐后，在仓库根目录执行：

```powershell
python package.py                         # 同时生成两种包，输出到 dist/
python package.py --output D:/oi-release  # 指定输出目录
python package.py --offline-only          # 只生成 oi-setup-offline.zip
python package.py --scripts-only          # 只生成 oi-setup-scripts.zip
```

脚本先按 `resources.lock.json` 逐个核对本地资源的大小与 SHA-256，再收集文件、写入 ZIP，最后检查压缩包 CRC、条目清单与 `config.example.json` 凭据为空；任一步失败直接退出，不会覆盖旧包。

- `oi-setup-offline.zip`：安装器、文档与全部 `assets/`；`oi-setup-scripts.zip`：不含二进制资源，另附 `assets/proxy/README.md`；输出目录同时写入 `SHA256SUMS.txt`。
- 相同输入重复打包得到逐字节相同的 ZIP 与哈希（固定时间戳与权限、条目排序、`assets/` 原样存储不压缩）。
- **不会**打包 `config.json`、`assets/proxy/config.yaml`、`assets/proxy/providers/`、`.git`、`.github/`、`tests/`、`__pycache__/`、`.runtime/`、`control/`、报告与备份文件，以及 `package.py` 自身。
- 打包前做 Python 语法检查；装有 Node.js 时同时用 `node --check` 校验 `config-builder.html` 的内联脚本。

## 报告与恢复

每步结果写入安装目录 `setup-report.json`，状态为 `passed` / `needs_attention`。组件顺序为 `software,profile,fonts,browser,compiler,shortcuts,proxy,login`；配合 `-Steps` 可任意勾选执行，独立步骤失败后继续其他步骤，最终有失败时返回非零退出码。

`resume` 跳过已通过步骤。已通过步骤的配置发生变化时，用 `install --steps 步骤名` 强制重做。修改 profile、升级或重做浏览器配置前，先退出对应专用窗口。

文件和数据库修改前生成 `.before-oi-时间戳` 备份；受本工具管理的程序升级时保留旧目录。恢复备份前请退出程序。脚本没有自动卸载命令。

验证范围见 [QA.md](QA.md)。真实洛谷账号、真实订阅和 TUN 提权启动尚未实测，不能将脚本生成或测试数据库检查理解为这些步骤已经成功。

上游：[VS Code](https://code.visualstudio.com/Download)、[WinLibs](https://github.com/brechtsanders/winlibs_mingw)、[FlClash](https://github.com/chen08209/FlClash)、[Competitive Companion](https://github.com/jmerle/competitive-companion)、[JetBrains Mono](https://github.com/JetBrains/JetBrainsMono)、[Nerd Fonts](https://github.com/ryanoasis/nerd-fonts)。第三方许可适用各自上游条款，资源包保留原始包内许可证。
