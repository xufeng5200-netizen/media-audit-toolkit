# media-audit-toolkit

Batch-audit video files on Windows, macOS and Linux. Point it at a folder and
it recursively probes every video with FFprobe, reports codecs, resolution,
frame rate, bitrate and duration, flags files with a missing audio track,
abnormal resolution/fps or unreadable/corrupt content, finds duplicates, and
exports CSV + JSON reports. It also checks whether FFmpeg/FFprobe are
installed correctly and whether NVIDIA NVENC encoding **actually runs** on
your machine — not just whether the encoder exists in the FFmpeg build.

- Python 3.10+, **standard library only** (no pip dependencies, hence no
  `requirements.txt`). FFmpeg/FFprobe are the only external tools.
- Designed with Windows 10/11 users in mind (CSV is written as UTF-8 with BOM
  so Excel displays non-ASCII paths correctly).

## Features

- Recursive scan of common video extensions (mp4, mkv, mov, avi, webm, ts, …)
- Per file: video/audio codec, resolution, fps (handles 30000/1001-style
  rates), bitrate, duration, container, size
- Issue detection: `missing_audio`, `unreadable`, `no_video_stream`,
  `abnormal_resolution`, `odd_dimensions`, `abnormal_fps`, `unknown_fps`,
  `zero_duration`
- Duplicate detection: group by size, then hash. `full` mode hashes whole
  files (authoritative); `partial` mode hashes size + first/last 1 MiB
  (fast on huge files, but treat matches as candidates — confirm with
  `full` before deleting anything)
- `doctor` command: FFmpeg/FFprobe presence + versions, NVENC encoder
  presence **vs.** a real 0.1-second test encode, reported separately
  (`encoder_missing` / `present_not_tested` / `runtime_ok` / `runtime_failed`)
- CSV and JSON report export; `--fail-on-issues` for CI/scripts

## Install

1. Install FFmpeg (includes ffprobe) and make sure it is on your PATH:
   - Windows: download a build from <https://ffmpeg.org/download.html> or
     `winget install Gyan.FFmpeg`, then open a new terminal.
   - macOS: `brew install ffmpeg` · Linux: `sudo apt install ffmpeg`
2. Install this tool:

```bash
git clone https://github.com/xufeng5200-netizen/media-audit-toolkit.git
cd media-audit-toolkit
pip install .
```

No installation is also fine: run it straight from the source tree with
`PYTHONPATH=src python -m media_audit_toolkit ...` (on Windows PowerShell:
`$env:PYTHONPATH="src"; python -m media_audit_toolkit ...`).

## Usage

```bash
# Check your FFmpeg / NVENC setup first
media-audit doctor
media-audit doctor --json

# Scan a folder recursively, write media-audit-report.json + .csv
media-audit scan "D:\Videos"

# JSON only, custom output name, include duplicate detection
media-audit scan "D:\Videos" --format json --output audit --duplicates

# Top-level only, fail (exit 1) if anything has issues — handy in scripts
media-audit scan . --no-recursive --fail-on-issues

# Duplicates only (fast partial hashing for very large files)
media-audit duplicates "D:\Videos" --hash-mode partial
```

Example output:

```text
Scanned 128 file(s): 126 readable, 2 unreadable, 9 with issues (5 missing audio).
Issues: missing_audio=5, odd_dimensions=2, unreadable=2
Duplicate groups: 3 (7 files).
Report written: media-audit-report.json
Report written: media-audit-report.csv
```

A runnable Python-API example lives in
[`examples/example_scan.py`](examples/example_scan.py):
`python examples/example_scan.py [folder]`.

## Configuration

There is no config file. Options are CLI flags; run
`media-audit scan --help` for the full list. If ffprobe is not on your PATH,
pass its location explicitly: `media-audit scan . --ffprobe "C:\ffmpeg\bin\ffprobe.exe"`.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `ffprobe not found` / doctor shows `[miss]` | Install FFmpeg and reopen the terminal so PATH updates; or pass `--ffprobe <path>`. |
| NVENC `encoder_missing` | Your FFmpeg build lacks NVENC. On Windows use a full build (e.g. Gyan.dev "full") instead of a minimal one. |
| NVENC `runtime_failed` but encoder present | Usually driver/GPU: update the NVIDIA driver, check the GPU supports NVENC, and note consumer cards limit concurrent NVENC sessions. The doctor output includes FFmpeg's error line. |
| Many files `unreadable` | They may be corrupt, zero-byte, or not really videos despite the extension. The JSON report's `error` field has FFprobe's message per file. |
| CSV shows garbled paths in Excel | The CSV is UTF-8-BOM, which Excel handles; if you converted it elsewhere, re-export instead of re-saving. |
| Scan is slow on huge libraries | Probing is one ffprobe call per file. Use `--no-recursive` per subfolder, and `--hash-mode partial` for duplicates. |

## Development

```bash
python -m unittest discover -s tests -v
```

Tests mock FFprobe output, so they pass without FFmpeg installed. CI runs
them on Ubuntu and Windows with Python 3.10 and 3.12.

## License

MIT — see [LICENSE](LICENSE).

---

# 中文使用说明

**media-audit-toolkit** 是一个跨平台的视频文件批量检测工具，重点面向
Windows 10/11 用户。它会递归扫描文件夹里的视频，用 FFprobe 读取视频/音频
编码、分辨率、帧率、码率和时长，检测缺少音轨、分辨率/帧率异常、文件损坏
无法读取等问题，识别重复文件，并导出 CSV 和 JSON 报告。它还能检查
FFmpeg/FFprobe 是否正确安装，以及 NVENC 编码器是"仅仅存在于 FFmpeg
构建里"还是"真的能跑起来"（会实际编码一段 0.1 秒的测试视频验证）。

## 安装

1. 先装 FFmpeg（自带 ffprobe），并确认在 PATH 里。Windows 可用
   `winget install Gyan.FFmpeg`，或到 <https://ffmpeg.org/download.html>
   下载；装完重开终端。
2. 再装本工具：`pip install .`（在项目目录里执行）。
   本项目只用 Python 标准库，没有第三方依赖，所以没有 requirements.txt。

## 使用

```bash
media-audit doctor                      # 检查 FFmpeg / NVENC 环境
media-audit scan "D:\Videos"            # 递归扫描，生成 JSON + CSV 报告
media-audit scan "D:\Videos" --duplicates --format json --output audit
media-audit duplicates "D:\Videos" --hash-mode partial   # 只查重复文件
media-audit scan . --no-recursive --fail-on-issues       # 有问题时退出码为 1
```

- 重复检测两种模式：`full` 全文件哈希，结果可靠；`partial` 只哈希文件
  大小 + 头尾各 1 MiB，速度快但可能误报，删除前请用 `full` 复核。
- ffprobe 不在 PATH 时，用 `--ffprobe "C:\ffmpeg\bin\ffprobe.exe"` 指定路径。
- 常见问题（NVENC 报错、文件 unreadable、CSV 乱码等）见上文
  Troubleshooting 表格。
- 运行测试：`python -m unittest discover -s tests -v`（测试用模拟的
  FFprobe 输出，不装 FFmpeg 也能通过）。
- Python 调用示例见 `examples/example_scan.py`。
