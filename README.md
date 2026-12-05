# OI Setup

Windows Edge / NOI Linux 2.0 x64 的离线竞赛环境安装器。安装阶段不联网，只有洛谷登录、订阅刷新等明确动作才需要网络。

## 下载

- **完整离线包** `oi-setup-offline.zip`：含 26 个本地资源，Windows / NOI Linux 解压即装。
- **轻量脚本包** `oi-setup-scripts.zip`：不含二进制资源，需先用系统 Python 3.8+ 执行 `python prepare.py --platform all` 联网补齐。
- 全部发布文件见 [Releases](https://github.com/username-wzy/oi-setup/releases)。

## 快速开始（完整离线包）

1. 解压 `oi-setup-offline.zip` 到可写目录（建议预留 10 GB），进入 `oi-setup/`。
2. 编辑 `config.json`，填写洛谷账号、密码、TOTP 原始密钥；把本地 Clash/Mihomo `config.yaml` 放到 `assets/proxy/`。也可用 `configure` 命令交互填写。
3. Windows 双击 `install-windows.cmd`；NOI Linux 执行 `bash setup-noilinux.sh install`。
4. 安装完成后使用桌面/应用菜单的 `VS Code OI`、`Luogu`、`OI Control` 等七个入口。

命令、报告与恢复说明见 `oi-setup/README.md`，验证范围见 `oi-setup/QA.md`。

## 仓库内容

- `oi-setup/`：安装器源码与文档（`setup.py`、`prepare.py`、`lib/`、`resources.lock.json`）
- `nb-clean-cpp23.code-profile`：可独立导入的精简 VS Code profile
- `nb-clean-cpp23-changes.md`：profile 修改记录
- `SHA256SUMS.txt` / `release-manifest.json`：发布文件的字节数与 SHA-256

## 注意

- 本仓库不包含账号、密码、TOTP 密钥、代理订阅或节点配置；`config.json`、`assets/proxy/config.yaml` 均由 `.gitignore` 排除。
- 直接使用 `oi-setup/` 目录时，`__pycache__/`、`.runtime/`、`assets/` 为本地可再生内容，可随时删除。
- 第三方资源遵循各自上游许可。
