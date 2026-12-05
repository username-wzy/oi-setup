# nb profile 修改记录

原始桌面文件未修改。最终文件：nb-clean-cpp23.code-profile，名称 nb-clean-cpp23。

| 项目 | 原始 | 最终 |
|---|---:|---:|
| 文件字节数 | 66,616 | 20,643 |
| 设置条目 | 83 | 40 |
| 全局状态键 | 57 | 26 |
| 扩展 | 18 | 5 |
| 快捷键条目 | 4 | 2 |

编辑器与终端默认 SF Mono，字体取自指定仓库 https://github.com/supercomputra/SF-Mono-Font。C/C++ 与 CPH-NG 统一 C++23；安装器把 g++ 替换为本机工具链绝对路径。保留两个原始 C++ 片段、Light Modern、Material 文件图标与终端焦点快捷键。

删除未安装扩展的失效设置、旧 CPH 配置项、主题缓存、历史记录、孤立布局以及 Vim 快捷键。按本地配置要求关闭 VS Code/扩展后台更新、Git 自动拉取、遥测和内置 AI 功能，并固定 Companion 端口 27121。

剩余扩展：C/C++、CPH-NG、简体中文、Material Icon Theme、Office Viewer。

删除的扩展：

- `ms-vscode.js-debug-companion`
- `charliermarsh.ruff`
- `davidbwaters.macos-modern-theme`
- `github.github-vscode-theme`
- `martinortiz.codex-stats`
- `ms-python.debugpy`
- `ms-python.python`
- `ms-python.vscode-pylance`
- `ms-python.vscode-python-envs`
- `openai.chatgpt`
- `openai.codex-audio`
- `panxiaoan.themes-falcon-vscode`
- `vizards.deepseek-v4-for-copilot`

已实际用本地 VSIX 导入隔离 VS Code 用户目录，验证设置、编译和运行。字体名称表已检查；实际字体注册和日常 GUI 布局尚未在目标机验证。完整检查见 oi-setup/QA.md。

原始 SHA-256：`f7362a65dc0b17d64b84776f11bc70fcce600d1543e99459ac743f794e42b5a5`

最终 SHA-256：`cb4b35d5bbe3a4dff19225da14fcfec58f075c8a4dd1367275fcb1dc96b8de39`
