# llama.cpp for Hanafubuki

[中文](#中文) · [Download the extension](https://github.com/licyk/hanafubuki-ext-llama-cpp/releases/latest) · [llama.cpp builds](https://github.com/ggml-org/llama.cpp/releases)

Manage local GGUF models and llama-server in Hanafubuki. Install the ZIP from **Settings → Extensions**, then choose **llama.cpp** on the home page. Requires Hanafubuki 0.5.3 or newer (v2 extensions). The host prepares the Python dependencies and provides the server process, task progress, terminal and embedded chat page.

## Install and maintain a server

Leave both **Version** and **Build** on Automatic for the first install. The extension uses the host's sd-webui-all-in-one GPU detector. No PyTorch installation is required.

| Version | Build | What gets installed |
| --- | --- | --- |
| Automatic | Automatic | The most recent complete compatible accelerated build, or the CPU package when acceleration is unavailable |
| Automatic | Selected | The newest complete release for that build on this platform |
| Selected | Automatic | A compatible build within that release |
| Selected | Selected | Exactly this combination. If a file is missing, choose another combination |

The numbered `b…` releases can be marked as previews upstream. The catalogue checks the actual files, including matching CUDA runtime archives from the same release. It skips drafts and incomplete uploads. For NVIDIA it checks driver support and compute capability. AMD with HIP, Intel and Apple Silicon can use ROCm, SYCL and Metal when matching packages exist. You can also select other published builds manually.

- **Import** accepts an existing server without a version record. The extension leaves its build unknown and does not launch it to guess. Selecting a version replaces the server files and records the build for subsequent checks.
- **Overview** shows the installed build, device, GGUF count and service state. **Versions** lists releases, including older pages. Pinning a release pauses automatic updates. Restore tracking to follow the newest compatible release. Stop the server before switching.
- **Hardware and builds** explains the recommendation, shows the installed files, and lets you change or unpin a build. An existing CPU choice is preserved. Review the host confirmation before a reinstall. An update is offered only for a higher release number.
- **Models** browses the model component, which can point to an existing external directory. Choose directory routing, a local GGUF file, or a Hugging Face repo and filename. For a sharded model, specify its first shard. The installer reuses complete files. The server program lives separately in `core`.
- **Launch** edits the command line directly or opens a searchable argument editor. Managed builds record `llama-server --help` during installation. Older or imported builds without a record show common options. The editor flags unknown arguments and checks values. Set `--host` to `127.0.0.1`, `localhost` or `0.0.0.0` and set `--port` to a fixed port or omit it for automatic allocation. Changes apply on the next start. The instance terminal adds the build to `PATH` and points `LLAMA_CACHE` to the model directory.

The v2 backend uses the released Host Bridge for current instance paths and configuration and reads the GitHub API directly, respecting the host proxy mode. The catalogue caches each page or tag for ten minutes. If a normal read falls back to a stale copy, refresh manually to retry. In extension settings choose when to try GitHub archive and Hugging Face model mirrors. The install task downloads the chosen files, checks available SHA-256 digests, runs the staged server's version check and records the installed build in `core/.hanafubuki-llama.json`. A replacement failure rolls back the program files. A missing or unreadable record leaves user files intact.

### Models

Stop the server and open **Models** to list GGUF files, sizes and modification times. Enter a Hugging Face repository and file path to download all shards with SHA-256 verification. Check Task Center and refresh the list when done. A conflicting file is kept. Confirming deletion permanently removes one file, even in an external folder. Change a deleted startup model before launching again. Directory mode rescans on restart.

## 中文

在 **设置 → 扩展** 安装 [Release 中的 ZIP](https://github.com/licyk/hanafubuki-ext-llama-cpp/releases/latest)，从首页创建 llama.cpp 实例。支持 0.5.3 或更高版本宿主。主程序、模型和扩展分开更新。

- **版本**和**构建**默认留空。宿主提供的 sd-webui-all-in-one 检测硬件，扩展按平台、架构和真实发布文件选择构建，无需安装 PyTorch。NVIDIA 优先选择驱动支持的 CUDA 主包和同一发布内的匹配运行库，其他设备可按条件选择 ROCm、SYCL、Metal 或 CPU。
- **导入**已有的 llama-server 时，如果缺少可用的安装记录，版本会显示为未记录。扩展不会为了识别版本运行该程序。手动选择版本会替换程序文件并生成之后检查更新所需的记录。
- **版本**页可刷新、加载更早版本。上游的预发布标记不影响编号发布。固定发布号后暂停更新提醒，恢复跟踪后才跟随更高的适用编号。自动发布也可以搭配手选构建。
- **硬件与构建**页显示检测依据、实际文件、推荐构建和配套运行库。原有 CPU 选择会保留，点击“恢复自动选型”即可重新判断。手选组合缺少文件时请换一个组合。先停服，再通过宿主确认切换。
- **模型**页可浏览独立模型目录，支持使用外部文件夹。可用目录路由、本地 GGUF 文件，或填写 Hugging Face 仓库及文件名，分片模型填第一片。构建切换保留模型。
- **启动**页可直接编辑命令行，也可打开二级参数编辑器搜索和配置参数。托管安装会记录当前构建的 `llama-server --help`，旧版或导入的构建没有记录时显示常用项。编辑器会提示未知参数并校验参数值。`--host` 可填 `127.0.0.1`、`localhost` 或 `0.0.0.0`，`--port` 可指定端口，省略时自动分配。修改在下次启动时生效。
- 扩展设置可调整 GitHub 和 Hugging Face 镜像策略。目录缓存十分钟，离线时可查看已有信息。若安装记录损坏，请保留模型目录，并在维护页重新安装主程序。

### 模型

停止服务后，在**模型**页查看 GGUF 文件、大小和修改时间。填写 Hugging Face 仓库及文件路径即可自动下载各分片并校验 SHA-256，遇到同名冲突会保留原文件。在任务中心查看进度，完成后刷新列表。确认删除会永久移除单个文件，外部目录中的原文件也会删除。若删除了启动模型，下次启动前需更改模型来源或文件。目录模式重启后自动刷新。

## Development

The v2 HTTP entry is `backend/main.py`. The native HTTP provider registers the localized descriptor `backend/descriptor.json` with the host and serves the released lifecycle and operation hooks over a random loopback capability. Management queries use separate bearer-authenticated RPC and native Vue sections, not iframe frames. The original `hanafubuki_llama/` domain and `scripts/install.py` remain the installer. Model removal uses the host-exclusive provider operation with instance identity, revision and component path guards, and can be cancelled before the atomic unlink. Model downloads may take hours; Hanafubuki 0.5.3 has a 120-second synchronous provider HTTP timeout, so downloads retain the supervised parent-pipe child and separate authenticated job tracked in Task Center, with instance guards and local install/launch-plan exclusion rather than an incorrectly released host lease. Cancel unfinished downloads from Models; verified completed shards are preserved and unfinished staging files are removed. Stop the instance before managing models.

Use Python 3.11+ and a sibling `../sd-webui-all-in-one` checkout with its dependencies. Set `SD_WEBUI_ALL_IN_ONE` to override its location in the installer tests. Use a separate environment outside the extension directory. A development link must contain no symlinks.

```sh
python -m pip install -r requirements.txt pytest ruff jsonschema requests tqdm zstandard py7zr rarfile
python -m ruff format --check backend hanafubuki_llama scripts tests
python -m ruff check backend hanafubuki_llama scripts tests
cd web
npm ci
bun run typecheck
bun run test
bun run build
bun run test:bundle
cd ..
python -m pytest --ignore=tests/test_real.py
python scripts/package.py
```

The **Extension tests and release** workflow runs the local HTTP and backend tests on Windows, Linux and macOS. The Windows fixture uses the .NET Framework C# compiler to produce a temporary executable. Unix fixtures use the system shell. No GPU or downloaded model is needed.

Run `LLAMA_CPP_REAL_TEST=1 python -m pytest tests/test_real.py` for a networked CPU installation and inference. Also set `LLAMA_CPP_CUDA_MODEL` to a local GGUF on an NVIDIA machine to exercise automatic CUDA selection and layer offload. These tests use temporary directories.

A matching stable `v<version>` tag triggers CI tests, then automatically publishes the archive and `latest.json` together. Manual dispatch runs tests only. The host reads the [update index](https://github.com/licyk/hanafubuki-ext-llama-cpp/releases/latest/download/latest.json) for installed packages. Development links are updated from their source directories.

## License

[GPL-3.0-only](LICENSE). The extension archive includes no models or llama.cpp binaries.
