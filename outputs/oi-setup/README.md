# Windows / NOI Linux 本地竞赛环境

完整包已包含 26 个本地安装资源。Windows 使用系统已有的 Edge，NOI Linux 2.0 x64 使用包内 Firefox。安装阶段不下载缺失资源；洛谷登录、访问网站、明确执行订阅刷新时需要联网。

## 安装内容

| 项目 | Windows x64 | NOI Linux 2.0 x64 |
|---|---|---|
| VS Code | 官方稳定版 1.142.0 | 官方稳定版 1.142.0 |
| C++23 | WinLibs GCC 16.2.0 UCRT | 独立 xPack GCC 15.2.0 |
| 代理 | FlClash 0.9.1，helper 服务 + TUN | Mihomo 1.19.32，systemd + TUN |
| 浏览器 | 已有 Edge，独立配置目录 | Firefox 158.0，独立配置目录 |
| 浏览器扩展 | Competitive Companion 2.65.0，本地加载 | Competitive Companion 2.65.0，Mozilla 签名 XPI |
| 字体 | SF Mono 全套，JetBrains Mono / Nerd Font 常规字重后备 | 同左 |

VS Code 仅保留 C/C++、CPH-NG、简体中文、Material Icon Theme、Office Viewer 五个扩展。编辑器和终端默认 SF Mono，统一 `-std=c++23`；保留两个原始 C++ 片段，使用 Light Modern 和默认产品图标。

DeepSeek、Codex 系列、GitHub Theme、Falcon、MacOS Modern、Python 系列、Ruff 已从 profile 删除。VS Code/扩展后台更新、Git 自动拉取、遥测和内置 AI 功能已关闭。包内私有 Python 用于运行安装脚本，不会安装 Python 编辑器扩展。当前账号步骤为洛谷网页登录，没有 GitHub 登录步骤。

## 开始安装

1. 将完整包解压到可写目录，不要在 ZIP 内运行，建议预留至少 10 GB 空间。Windows 应已有较新的 Edge；缺少时先用本地 Edge 安装包安装。Linux 需要系统 Python 3.8+、图形桌面、systemd、sudo。
2. 编辑本目录 `config.json`，填写洛谷账号、密码、TOTP 原始密钥，也可用 `configure` 命令交互填写。
3. 将本地 Clash/Mihomo 配置放到 `assets/proxy/config.yaml`，连同文件型 providers 一起携带。使用订阅链接时，先填写 `proxy.subscription_url` 并联网执行一次 `refresh`，再把整个包带到目标机。
4. Windows 双击 `install-windows.cmd`。Linux 执行 `bash setup-noilinux.sh install`。普通步骤使用当前用户，代理服务和 TUN 会要求 Windows UAC 或 Linux sudo。

交付包的账号、密码、TOTP 密钥、订阅地址为空。填写后按本地私密文件保存，脚本会收紧权限。不要把填好凭据的包发送给他人。

## Windows 命令

在解压目录打开 PowerShell。Windows 入口使用包内 Python，无需全局安装 Python。

```powershell
# 本地资源校验
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup-windows.ps1 -Action check
# 交互填写本地配置
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup-windows.ps1 -Action configure
# 明确联网获取订阅；已有本地 YAML 时省略
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup-windows.ps1 -Action refresh
# 完整安装
.\install-windows.cmd
# 重试未通过步骤
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup-windows.ps1 -Action resume
# 强制重做指定步骤
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup-windows.ps1 -Action install -Steps proxy,login
```

## Linux 命令

```bash
bash setup-noilinux.sh check
bash setup-noilinux.sh configure
bash setup-noilinux.sh refresh       # 联网刷新；已有本地 YAML 时省略
bash setup-noilinux.sh install
bash setup-noilinux.sh resume
bash setup-noilinux.sh install --steps proxy,login
```

不要用 sudo 运行整个安装器，以免安装进 root 家目录。脚本只在必要步骤调用 sudo。Linux 会检查共享库；缺库时，将适配 Ubuntu 20.04 x64 的 `.deb` 及全部依赖放入 `assets/linux/debs/`，再重做 `software` 步骤。安装器使用 `apt-get --no-download`，不联网补包。本包未附加其他发行版的通用系统运行库。

## 本地配置

路径支持相对本目录的路径。Windows 支持 `%LOCALAPPDATA%` 等变量，可使用正斜杠；Linux 支持 `~`。

| 字段 | 用途 |
|---|---|
| `root.windows` / `root.linux` | 安装位置，默认当前用户的 OI-Setup 目录 |
| `luogu.username` | 登录名：用户名、UID、手机或邮箱 |
| `luogu.uid` | 建议填写，用来核对实际账号；使用登录别名时应填写 |
| `luogu.password` | 洛谷密码 |
| `luogu.totp_secret` | Base32 原始密钥或完整 `otpauth://` 地址，不是临时六位验证码 |
| `luogu.timeout_seconds` | 手工验证码与登录等待时间，默认 300 秒 |
| `luogu.selectors` | 页面变化时可配置 `username`、`username_submit`、`password`、`submit`、`otp`、`otp_submit` CSS 选择器 |
| `browser.edge_executable` | Edge 不在标准位置时填写本地程序路径 |
| `proxy.local_yaml` | 本地 YAML，默认 `assets/proxy/config.yaml` |
| `proxy.subscription_url` | 仅在明确执行 `refresh` 时使用 |
| `proxy.test_connectivity` | 默认 true，启动后经代理访问测试网站；断网安装可设 false，仅核对 TUN、网卡和路由 |
| `proxy.test_url` | 联网代理测试网址，默认洛谷主页 |

登录会填写用户名、点击下一步、填写密码并自动计算 TOTP。图形验证码等待手工完成，密码和 TOTP 不会无限重复提交。系统时间须准确。登录状态保存在独立浏览器目录，成功后以同一目录正常打开浏览器。

## 代理、PATH 和日常使用

YAML 必须包含 `proxies` 或 `proxy-providers`。离线安装拒绝未缓存的 HTTP provider，需先执行 `refresh` 或提供文件型 provider。刷新会缓存订阅和远程 providers；GeoIP、GeoSite、MMDB、ASN 数据库均已备好。运行中的代理需停止后再启动，才能应用刷新结果。

混合代理端口默认 17890。控制接口只绑定回环地址，Windows 为 `127.0.0.1:9090`，Linux 为 `127.0.0.1:19090`，随机控制密钥保存在安装目录。启动检查 TUN 开关、实际网卡与路由；联网测试开启时，还检查测试网站是否能经本地代理访问，失败会尝试停止本次启动。

安装时启动代理，之后通过菜单或快捷方式手动控制。未配置随操作系统开机启动；Windows helper 为手动启动，Linux 不执行 `systemctl enable`。

Windows FlClash 使用真实支持目录 `%APPDATA%/com.follow/clash`。配置与数据库修改前备份，其他订阅条目保留。请先退出已有 FlClash 窗口；已存在的 helper 属于其他安装路径时会报告冲突并保留原服务。普通安装请保持 `proxy.flclash_data` 默认值。

Windows 自动将安装目录的 `compiler/bin`、`vscode/bin` 加入**当前用户 PATH**，保留已有内容并去重，修改前保存 `path-before.json`。重新打开终端后可使用 `g++` 和 `code`；C/C++ 和 CPH-NG 还会写入编译器绝对路径。

Linux 不替换 `/usr/bin/g++`，通过本地 `env.sh` 和 `~/.profile` 标记块加入环境变量。`VS Code OI` 启动器、`code-open` 命令和 OI Control 菜单第 5 项都会加载本地环境；尚未生成快捷方式时，安装器会显式补齐 PATH 与 LD_LIBRARY_PATH。当前终端可执行 `. ~/.local/share/oi-setup/env.sh`。

字体安装到当前用户目录。SF Mono 来自指定的 [supercomputra/SF-Mono-Font](https://github.com/supercomputra/SF-Mono-Font)，固定提交记录在清单中。

Windows 桌面 / Linux 应用菜单提供 `VS Code OI`、`Luogu`、`Proxy Start`、`Proxy Stop`、`Proxy Status`、`Luogu Login`、`OI Control` 七个入口。快捷方式所需控制脚本复制到安装目录的 `control/`，Windows 还复制私有 Python；安装后可移走原安装包，此后修改 `control/config.json`。升级和补装仍需完整资源包。

Edge 的 Companion 每次由 `Luogu` 专用快捷方式加载本地扩展目录，请使用该快捷方式。当前 Edge 155 已验证连续两次启动均启用。浏览器策略或未来版本阻止此方式时，脚本会报错；可在专用窗口 `edge://extensions` 开启开发者模式，加载安装目录的 `competitive-companion` 文件夹。

CPH-NG / Companion 使用 27121 端口。先从 `VS Code OI` 打开本地代码目录，再在题目页面点击绿色加号。本次已验证扩展安装与端口配置，真实题目导入 CPH-NG 的完整链路仍需在目标机确认。

## 更新资源和“最新版”

本包 VS Code 1.142.0 是准备时官方稳定通道返回的版本。离线安装固定版本；之后发布更新时，先联网更新资源，再离线安装。`prepare` 会查询上游最新稳定版，但 FlClash 固定 v0.9.1、Windows 私有 Python 固定 3.12.10、Edge 扩展 CRX 使用固定 `prodversion=155.0.0.0`，这三项为兼容适配而锁定，不会随 `prepare` 升级。

下列命令需要完整包自带的私有 Python；轻量脚本包缺少该资源时，`setup-windows.ps1` 会自动回退到系统 Python 3，也可直接执行 `python prepare.py --platform all`（或 `py -3 prepare.py --platform all`）。

```powershell
# 仅更新两端 VS Code 稳定版
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup-windows.ps1 -Action prepare -VSCodeOnly
# 联网更新全部资源
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup-windows.ps1 -Action prepare
# 按固定清单修复，不查询新版本
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup-windows.ps1 -Action prepare -Repair
```

```bash
bash setup-noilinux.sh prepare --platform all --vscode-only
bash setup-noilinux.sh prepare --platform all
bash setup-noilinux.sh prepare --platform all --repair
```

清单记录来源、版本、大小、SHA-256。优先使用上游公布的摘要；上游未公布摘要时，以本次下载摘要核对后续文件完整性。GitHub API 限流时等待恢复，或使用 `--repair`；只更新 VS Code 不依赖 GitHub API。

轻量脚本包不含二进制资源，需先用系统 Python 3.8+ 执行 `python prepare.py --platform all` 补齐资源（Windows 可用 `py -3`）。`setup-windows.ps1 -Action prepare` 在缺少私有 Python 时会自动回退系统 Python 3，因此两种包都能用同一入口；`install`、`resume` 等安装动作仍需完整资源。完整离线包可直接安装。

## 报告与恢复

每步结果写入安装目录 `setup-report.json`，状态为 `passed` / `needs_attention`。步骤顺序为 `software,profile,fonts,browser,compiler,shortcuts,proxy,login`；独立步骤失败后继续其他步骤，最终有失败时返回非零退出码。

`resume` 跳过已通过步骤。已通过步骤的配置发生变化时，用 `install --steps 步骤名` 强制重做。修改 profile、升级或重做浏览器配置前，先退出对应专用窗口。

文件和数据库修改前生成 `.before-oi-时间戳` 备份；受本工具管理的程序升级时保留旧目录。恢复备份前请退出程序。脚本没有自动卸载命令。

验证范围见 [QA.md](QA.md)。NOI 实机、真实洛谷账号、真实订阅和 TUN 提权启动尚未实测，不能将脚本生成或测试数据库检查理解为这些步骤已经成功。

上游：[VS Code](https://code.visualstudio.com/Download)、[WinLibs](https://github.com/brechtsanders/winlibs_mingw)、[xPack GCC](https://github.com/xpack-dev-tools/gcc-xpack)、[FlClash](https://github.com/chen08209/FlClash)、[Mihomo](https://github.com/MetaCubeX/mihomo)、[Competitive Companion](https://github.com/jmerle/competitive-companion)、[JetBrains Mono](https://github.com/JetBrains/JetBrainsMono)、[Nerd Fonts](https://github.com/ryanoasis/nerd-fonts)。第三方许可适用各自上游条款，资源包保留原始包内许可证。
