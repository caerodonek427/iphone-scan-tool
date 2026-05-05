# iPhone 照片/视频扫描工具

跨 Windows / macOS / Linux 的扫描工具，找指定年月里用 iPhone 拍的照片和视频。

## 怎么判定"苹果手机拍的"

优先级从高到低：
1. **图片 EXIF**：`Make` 含 `apple` 或 `Model` 含 `iphone`
2. **视频元数据**（hachoir）：`Make=Apple` / `com.apple.*` / `.mov` 容器内有合理创建时间
3. **扩展名兜底**：后缀是 `.heic / .heif / .mov` 且 mtime 落在窗口内

匹配 + 时间窗口命中 → 报告。默认窗口：`YYYY-MM ±15 天`。

## 三种运行方式,按照"有没有 Python"选

### 方式 1:单文件可执行（零依赖,推荐给不想装 Python 的人）

文件位置：`dist/<os>-<arch>/scan_iphone_media(.exe)`

| 平台 | 文件 |
| --- | --- |
| Windows x64 | `dist/windows-AMD64/scan_iphone_media.exe` |
| macOS Intel | `dist/macos-x86_64/scan_iphone_media` |
| macOS Apple Silicon | `dist/macos-arm64/scan_iphone_media` |
| Linux x64 | `dist/linux-x86_64/scan_iphone_media` |

拿对应平台的那一个文件拷到目标机器,直接双击或命令行跑:

```bash
# Windows (在 cmd 里)
scan_iphone_media.exe --year-month 2024-12 --include-hidden

# macOS / Linux
chmod +x scan_iphone_media
./scan_iphone_media --year-month 2024-12 --include-hidden
```

**macOS 初次运行的 Gatekeeper 提示**:右键点 binary → 打开 → 允许执行;或者:
```bash
xattr -d com.apple.quarantine scan_iphone_media
```

**交叉编译限制**:PyInstaller 不能跨平台打包。每个平台的 binary 必须在对应 OS+CPU 上用 `build.sh` / `build.bat` 产出(见"开发者:自己打包"一节)。

### 方式 2:一键脚本(机器已经装了 Python)

拷整个 `iphone_scan_tool` 目录,在目标机器上:

```bash
# Windows
run.bat --year-month 2024-12 --include-hidden

# macOS / Linux
chmod +x run.sh
./run.sh --year-month 2024-12 --include-hidden
```

脚本会:
1. 检测 Python 是否存在,没有则提示怎么装
2. 首次运行自动 `pip install Pillow hachoir`
3. 调用 `scan_iphone_media.py`,报告落在**调用脚本时的目录**

### 方式 3:直接 python 跑(开发/调试)

```bash
python scan_iphone_media.py --year-month 2024-12 --include-hidden
# 依赖:Pillow + hachoir,缺了会降级但不会崩
```

## 命令行参数

| 参数 | 说明 | 默认 |
| --- | --- | --- |
| `--root DIR` | 扫描根目录,可重复多次 | Windows:所有固定盘符;mac/linux:`$HOME` |
| `--year-month YYYY-MM` | 目标年月 | `2018-04` |
| `--days-slack N` | 月份左右各扩 N 天 | `15` |
| `--include-hidden` | 扫描 `.` 开头的隐藏目录和文件 | `false`(跳过) |
| `--out-json PATH` | JSON 报告路径 | 当前目录带时间戳 |
| `--out-txt PATH` | TXT 报告路径 | 同上 |
| `--out-csv PATH` | CSV 报告路径 | 同上 |

### 关于 `--include-hidden`

**默认行为**(不加此参数):跳过所有 `.` 开头的目录和文件。适合绝大多数用户,因为 iPhone 照片一般不会被放在隐藏目录。

**加了 `--include-hidden`**:扫描 `.icloud-backup`、`.photos-export` 等隐藏目录。但以下"系统元数据"目录**永远跳过**(不含用户媒体,避免浪费时间或误报):

- macOS: `.Spotlight-V100` / `.fseventsd` / `.DocumentRevisions-V100` / `.TemporaryItems` / `.Trashes`
- Linux: `.cache` / `.config` / `.local`
- 通用: `.git` / `.svn` / `.hg` / `.venv` / `__pycache__` / `node_modules` / `build` / `dist` / `.idea` / `.vscode` 等

## 常用示例

```bash
# 扫 2023 年 6 月,前后各放 30 天
./scan_iphone_media --year-month 2023-06 --days-slack 30

# 严格只扫某个月,不放 slack
./scan_iphone_media --year-month 2024-12 --days-slack 0

# 扫外接盘 + 包含隐藏目录
./scan_iphone_media --root "/Volumes/Backup" --include-hidden --year-month 2023-06

# 只扫 Mac 照片图库
./scan_iphone_media --root "$HOME/Pictures" --year-month 2023-06

# 报告落到桌面
./scan_iphone_media --year-month 2023-06 \
    --out-json ~/Desktop/iphone.json \
    --out-txt ~/Desktop/iphone.txt
```

## 输出文件

运行结束在**当前工作目录**落三个文件,文件名带时间戳不会互相覆盖:

- `iphone_scan_<ym>_<stamp>.json` 完整结构化结果
- `iphone_scan_<ym>_<stamp>.txt` 人类可读
- `iphone_scan_<ym>_<stamp>.csv` Excel 直接能打开

TXT 报告示例:
```
iPhone photo/video scan report
============================================================
window: 2018-03-17 ~ 2018-05-15
roots : C:\, D:\

counters:
               scanned: 235421
                images: 201203
                videos:  11248
     window_candidates:   312
           apple_hits:    78
    apple_ext_fallback:   14
                errors:     3
               started: 1745311740.15
           elapsed_sec: 842.1

TOTAL hits: 92

- [        meta] image 2018-04-02T19:41:07  'Apple'   'iPhone 7'        C:\Users\foo\Pictures\2018\IMG_0001.JPG
- [ext-fallback] image 2018-04-07T...         ''        ''              D:\Backup\heic\photo_987.heic
```

`apple_match`:
- `meta` — EXIF / 视频元数据显式报 Apple
- `ext-fallback` — EXIF 缺失,靠 `.heic/.heif/.mov` + 时间窗口命中(可能有**少量误报**,别人发给你的 iPhone 照片也算)

## 性能与安全

- **只读**:不改动任何文件,只在报告输出目录写三个文件
- **不联网**:全本地运行
- **跳过的系统目录**:见 `SKIP_DIR_NAMES` 和 `HIDDEN_DIRS_ALWAYS_SKIP`
- **最大路径深度 25 级** + 路径长度 >240 字符自动跳过(Win `MAX_PATH` 兜底)
- **junction / symlink 不跟进**,避免死循环
- 每 5 秒或 2000 个文件打一行进度到 stderr,`python ... 2> scan.log` 可把进度重定向

## 开发者:自己打包 binary

PyInstaller 不支持跨平台打包。每个平台在对应机器上跑:

```bash
# Windows (cmd)
build.bat

# macOS / Linux (bash)
chmod +x build.sh
./build.sh
```

产物:`dist/<os>-<arch>/scan_iphone_media(.exe)` 单文件 ~15-30 MB,内嵌 Python 运行时。

## 常见问题

**Q: 没装 Python 怎么办?**
A: 用方式 1(单文件 exe/binary)。如果目标平台没有现成的 binary,在那台机器上先装一次 Python + `pip install pyinstaller Pillow hachoir`,跑一次 `build.sh` 就有了。

**Q: Mac 上扫 Photos Library 报 PermissionError?**
A: *系统设置 → 隐私与安全性 → 完全磁盘访问权限* 把终端(Terminal.app / iTerm)加进去再重试。

**Q: iCloud / OneDrive 同步的照片扫得到吗?**
A: 能,只要文件真实存在本地磁盘。"按需下载"占位符没 EXIF,只能走 ext-fallback。

**Q: 怎么看进度?**
A: 脚本每 5 秒往 stderr 打一行,例:
```
[scan]  142000 files (img 131022, vid 8102) -> hits 56 cur=C:\Users\foo\Pictures\2018\...
```

**Q: 默认窗口为什么 ±15 天?**
A: 防相机时钟漂移/时区差导致月末月初照片漏掉。严格只看某月用 `--days-slack 0`。

**Q: 能扫其他手机品牌吗?**
A: 能,改 `is_apple_by_meta` 函数或 `APPLE_STRONG_EXTS`。结构已经抽好,加一个 `_HUAWEI_HINTS = ("huawei","honor","p20")` 就能扩。
