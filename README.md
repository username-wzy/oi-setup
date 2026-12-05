# 正式交付入口

使用 oi-setup-offline.zip，解压后阅读 oi-setup/README.md；也可直接使用当前 oi-setup 文件夹。

## 快速开始

1. 解压 `oi-setup-offline.zip` 到可写目录（建议预留 10 GB），进入 `oi-setup/`。
2. 编辑 `config.json`，填写洛谷账号、密码、TOTP 原始密钥；把本地 Clash/Mihomo `config.yaml` 放到 `assets/proxy/`。也可用 `configure` 命令交互填写。
3. Windows 双击 `install-windows.cmd`；NOI Linux 执行 `bash setup-noilinux.sh install`。
4. 安装完成后使用桌面/应用菜单的 `VS Code OI`、`Luogu`、`OI Control` 等七个入口。命令、报告与恢复见 `oi-setup/README.md`，验证范围见 `oi-setup/QA.md`。

## 正式交付文件

- oi-setup-offline.zip：完整离线资源包，Windows Edge / NOI Linux。
- oi-setup-scripts.zip：轻量脚本包，需自行联网准备资源。
- oi-setup/README.md：安装、配置、PATH、代理控制、更新与恢复说明。
- oi-setup/QA.md：已验证范围及实机限制。
- nb-clean-cpp23.code-profile：可独立导入的最终精简 profile。
- nb-clean-cpp23-changes.md：profile 修改记录。
- SHA256SUMS.txt：交付文件摘要。
- release-manifest.json：交付文件字节数与 SHA-256。

## 历史阶段文件（不参与正式安装）

以下文件仅保留用于追溯，请勿用其中的脚本或清单安装：

`nb-profile-and-companion-local.zip`、`local-setup.example.json`、`browser-addon/`、`resource-integrity.json`。

`resource-integrity.json` 是早期 profile / 浏览器扩展阶段的完整性清单，已按当前文件重新生成哈希，但不覆盖正式交付包。正式校验请用 `SHA256SUMS.txt` 与 `release-manifest.json`；安装器内部使用 `oi-setup/resources.lock.json` 核对 26 个本地资源。

直接复制 `oi-setup/` 文件夹使用时，目录内的 `__pycache__/` 与 `.runtime/` 是本机运行产生的可再生缓存，可随时删除；两个 ZIP 均已排除它们，`config.json` 也不纳入版本控制以防凭据外泄。
