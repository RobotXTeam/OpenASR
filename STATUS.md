# Speech2Text for GNOME - Installation Status

## 安装完成状态

### ✅ 已完成

| 组件 | 状态 | 位置 |
|------|------|------|
| D-Bus 服务 | ✅ 运行中 | `~/speech2text-gnome/dbus-service/service.py` |
| GNOME 扩展 | ✅ 已安装 | `~/.local/share/gnome-shell/extensions/speech2text@local/` |
| 扩展已启用 | ✅ 已启用 | `gsettings get org.gnome.shell enabled-extensions` |
| ASR 提供者层 | ✅ 已实现 | `~/speech2text-gnome/dbus-service/providers/` |
| Faster-Whisper 提供者 | ✅ 已实现 | `providers/faster_whisper_provider.py` |
| Whisper 提供者 | ✅ 已实现 | `providers/whisper_provider.py` |
| whisper.cpp 提供者 | ✅ 已实现 | `providers/whisper_cpp_provider.py` |
| Vosk 提供者 | ✅ 已实现 | `providers/vosk_provider.py` |
| 音频录制 | ✅ GStreamer | `dbus-service/audio_recorder.py` |
| systemd 服务 | ✅ 已启用 | `~/.config/systemd/user/speech2text.service` |
| D-Bus 接口 | ✅ 已定义 | `dbus-interfaces/org.speech2text.Service.xml` |
| GSettings Schema | ✅ 已编译 | `gnome-extension/schemas/` |
| 文档 | ✅ 已完成 | `README.md` |

### ⚠️ 需要手动完成

| 步骤 | 命令 | 原因 |
|------|------|------|
| 安装系统包 | `sudo apt install ydotool wl-clipboard` | 需要 sudo |
| 添加 input 组 | `sudo usermod -aG input $USER` | 需要 sudo |
| 下载 ASR 模型 | 见下方命令 | 需要网络 |
| 重启 GNOME Shell | 注销并重新登录 | Wayland 需要重新登录 |

### 下载 ASR 模型

```bash
# 当网络可用时运行
/usr/bin/python3.10 -c "
from faster_whisper import WhisperModel
print('Downloading model...')
model = WhisperModel('small', device='cpu', compute_type='int8')
print('Model downloaded!')
"
```

## 架构图

```
┌─────────────────────────────────────────────────────────┐
│                    用户操作层                              │
│                  按下 F2 快捷键                            │
└──────────────────────┬──────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────┐
│              GNOME Shell Extension                        │
│  ┌─────────┐  ┌──────────┐  ┌─────────────────────┐     │
│  │ F2 快捷键│  │ OSD 动画  │  │ D-Bus Proxy 客户端   │     │
│  └─────────┘  └──────────┘  └──────────┬──────────┘     │
└─────────────────────────────────────────┼────────────────┘
                                          │ D-Bus Session Bus
┌─────────────────────────────────────────▼────────────────┐
│              D-Bus Service (org.speech2text.Service)       │
│  ┌──────────────┐  ┌──────────────┐  ┌───────────────┐  │
│  │ State Machine │  │ Audio Record │  │ ASR Provider  │  │
│  │ idle/recording│  │  16kHz PCM   │  │   Registry    │  │
│  │ /transcribing │  │              │  │               │  │
│  └──────────────┘  └──────────────┘  └───────┬───────┘  │
└──────────────────────────────────────────────┼───────────┘
                                               │
┌──────────────────────────────────────────────▼───────────┐
│                ASR Provider Layer                          │
│  ┌──────────────┐ ┌──────────┐ ┌──────────┐ ┌────────┐  │
│  │Faster-Whisper │ │ Whisper  │ │whisper.cpp│ │  Vosk  │  │
│  │  (默认)      │ │(OpenAI)  │ │  (C++)   │ │(轻量级)│  │
│  └──────────────┘ └──────────┘ └──────────┘ └────────┘  │
└──────────────────────────────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────┐
│              Text Injection Layer                          │
│  ┌──────────────────────┐  ┌──────────────────────┐     │
│  │ Clutter VirtualDevice │  │ wl-clipboard fallback│     │
│  │  (compositor级注入)   │  │  (剪贴板+Ctrl+V)    │     │
│  └──────────────────────┘  └──────────────────────┘     │
└──────────────────────────────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────┐
│              当前焦点应用                                   │
│  Chrome / Firefox / VSCode / Telegram / WeChat / ...      │
└──────────────────────────────────────────────────────────┘
```

## 文件结构

```
speech2text-gnome/
├── README.md                          # 完整文档
├── STATUS.md                          # 本文件
├── gnome-extension/                   # GNOME Shell Extension
│   ├── metadata.json                  # 扩展元数据
│   ├── extension.js                   # 主扩展逻辑
│   ├── stylesheet.css                 # GNOME 原生风格样式
│   ├── prefs.js                       # 偏好设置
│   └── schemas/
│       └── *.gschema.xml              # GSettings 配置
├── dbus-service/                      # Python D-Bus 服务
│   ├── service.py                     # 主服务入口
│   ├── audio_recorder.py              # 音频录制
│   └── providers/                     # ASR 提供者层
│       ├── __init__.py
│       ├── base.py                    # BaseASRProvider 抽象接口
│       ├── registry.py                # 提供者注册与管理
│       ├── faster_whisper_provider.py # Faster-Whisper 实现
│       ├── whisper_provider.py        # OpenAI Whisper 实现
│       ├── whisper_cpp_provider.py    # whisper.cpp 实现
│       └── vosk_provider.py           # Vosk 实现
├── dbus-interfaces/                   # D-Bus 接口定义
│   ├── org.speech2text.Service.xml    # D-Bus 接口 XML
│   └── org.speech2text.service        # D-Bus 自启动服务文件
├── systemd/
│   └── speech2text.service            # systemd 用户服务
└── scripts/
    ├── install.sh                     # 安装脚本
    ├── uninstall.sh                   # 卸载脚本
    ├── setup-remaining.sh             # 完成剩余设置
    └── test.sh                        # 测试脚本
```

## D-Bus 接口

### 方法

| 方法 | 签名 | 说明 |
|------|------|------|
| ToggleRecording | → bs | 切换录音状态 |
| StartRecording | → bs | 开始录音 |
| StopRecording | → bs | 停止录音并转录 |
| CancelRecording | → b | 取消录音 |
| GetState | → s | 获取当前状态 |
| ListProviders | → as | 列出可用提供者 |
| GetProvider | → s | 获取当前提供者 |
| SetProvider | s → bs | 切换提供者 |
| ListModels | → as | 列出可用模型 |
| GetModel | → s | 获取当前模型 |
| SetModel | s → bs | 切换模型 |
| GetVersion | → s | 获取版本 |
| Ping | → b | 检查服务是否存活 |

### 信号

| 信号 | 签名 | 说明 |
|------|------|------|
| StateChanged | ss | 状态变化 |
| TranscriptionResult | ssdd | 转录结果 |
| Error | ss | 错误发生 |
| Log | ss | 日志消息 |

## 扩展新模型

添加新 ASR 提供者只需 3 步:

### 1. 创建提供者文件

在 `dbus-service/providers/` 目录下创建新文件:

```python
# providers/moonshine_provider.py
from .base import BaseASRProvider, ASRResult

class MoonshineProvider(BaseASRProvider):
    @property
    def name(self) -> str:
        return 'moonshine'

    @property
    def display_name(self) -> str:
        return 'Moonshine'

    @property
    def available_models(self) -> list[str]:
        return ['moonshine-tiny', 'moonshine-base']

    @property
    def current_model(self) -> str:
        return self._model_name or ''

    def initialize(self, model_name=None, **kwargs) -> bool:
        # 实现模型加载
        pass

    def transcribe(self, audio_data, sample_rate=16000, language=None) -> ASRResult:
        # 实现转录
        pass

    def is_ready(self) -> bool:
        return self._model is not None

    def cleanup(self) -> None:
        # 释放资源
        pass

PROVIDER_CLASS = MoonshineProvider
```

### 2. 注册提供者

在 `providers/registry.py` 的 `_PROVIDER_MODULES` 中添加:

```python
_PROVIDER_MODULES = {
    'faster-whisper': 'providers.faster_whisper_provider',
    'whisper': 'providers.whisper_provider',
    'moonshine': 'providers.moonshine_provider',  # 新增
}
```

### 3. 重启服务

```bash
systemctl --user restart speech2text.service
```

## 常用命令

```bash
# 服务管理
systemctl --user status speech2text.service
systemctl --user restart speech2text.service
journalctl --user -u speech2text.service -f

# 测试 D-Bus
bash scripts/test.sh

# 手动触发录音
gdbus call --session --dest org.speech2text.Service \
  --object-path /org/speech2text/Service \
  --method org.speech2text.Service.ToggleRecording

# 完成剩余设置
bash scripts/setup-remaining.sh

# 完全卸载
bash scripts/uninstall.sh
```

## 故障排查

### F2 按下无反应

1. 检查扩展是否启用: `gnome-extensions list --enabled | grep speech2text`
2. 检查快捷键冲突: `gsettings list-recursively org.gnome.shell.keybindings | grep F2`
3. 重启 GNOME Shell (Wayland: 注销重新登录)

### 服务无法启动

```bash
journalctl --user -u speech2text.service --no-pager -n 50
```

### 文本无法注入

1. 检查 ydotool: `systemctl --user status ydotoold.service`
2. 检查 input 组: `groups | grep input`
3. 扩展回退到 Clutter VirtualInputDevice

## 性能指标

| 模型 | 大小 | 内存占用 | 识别速度 (CPU) | 准确度 |
|------|------|----------|----------------|--------|
| tiny | ~75MB | ~300MB | ~0.3x 实时 | ★★☆☆☆ |
| base | ~150MB | ~500MB | ~0.5x 实时 | ★★★☆☆ |
| small | ~500MB | ~1GB | ~1x 实时 | ★★★★☆ |
| medium | ~1.5GB | ~2GB | ~2x 实时 | ★★★★★ |
| large-v3 | ~3GB | ~4GB | ~4x 实时 | ★★★★★ |

## 许可证

MIT License
