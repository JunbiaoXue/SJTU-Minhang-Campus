# FPV 番外篇 · 后期合成说明 (`post.py` / `post_utils_fpv.py`)

上海交通大学闵行校区立体沙盘 · **穿行交大 / FPV DRONE CUT** — 独立于主成片 `motion/post.py` 的全新后期合成脚本。
全画幅 1920×1080、24 fps、**540 帧 = 22.5 s**，**无电影黑边**。只写入本目录（`video/fpv/`），未改主成片、`motion/`、`renders/`（主 agent 渲染输出）、`endcard_frames/`（另一 agent 输出）、`telemetry.json` 或项目其他目录。

## 1. 文件

| 路径（均在 `SJTU-Minhang-Campus/video/fpv/`） | 内容 |
|---|---|
| `post.py` | 主程序：CLI、`--check`、预检/缺帧报错、telemetry 读取、多进程、断点续跑、`post_preview/`、`post_contact.jpg` |
| `post_utils_fpv.py` | 字体/文字层、开场片头与章节字幕层、FPV 调色 Look、HUD/OSD、telemetry 装载与字段级回退、占位片尾、预设预览帧 |
| `post_preview/` | 23 张 mock 预览样帧 `preview_*.jpg`（真实 `previews/` 960×540 提升后合成；片尾用真实 `endcard_frames`）+ 3 张真实渲染样帧 `render_00000/00005/00006_s01_xuanhuai.jpg` |
| `post_contact.jpg` | 1920×1382 总览，4×4 16 格（真实 `endcard_frames` + FPV 预览画面样帧；`--render` 完成后运行 `--contact` 会优先切到 composed 成片帧） |
| `fpv_post_notes.md` | 本说明 |
| `mock_plates/` | 仅用于 `--preview` 的兜底占位图（主片抽帧）。**`--render` 完全不读它** |

最终输出：`SJTU-Minhang-Campus/video/fpv/composed/{fpv_frame:05d}.jpg`（00000–00539，1920×1080，JPEG **q95**，**4:4:4 `subsampling=0`**）。

## 2. 运行命令

```bash
cd SJTU-Minhang-Campus/video/fpv

# 主 agent 在 renders/ 0–449 全部齐全后执行的最终命令：
python3 post.py --render --workers 6 --strict

# 就绪检查（renders 450、endcard 90、telemetry 450 帧齐全且字体 OK 时 exit 0；否则 exit 1）
python3 post.py --check

# 预览（不依赖 renders/；若某帧真实 renders 已存在则优先用真实帧，否则取 previews/ 最近帧）
python3 post.py --preview                 # 23 个预设 look-dev 帧 -> post_preview/preview_xxxxx_<shot>.jpg
python3 post.py --preview 26,108,318,455  # 指定帧（也支持区间 0-30,90；all；reps）
python3 post.py --frames 26,108,318       # 等价于 --preview 26,108,318
python3 post.py --render --frames 318     # 真实输入子集 -> post_preview/render_0318_<shot>.jpg
python3 post.py --contact                 # 重建 post_contact.jpg（优先 composed > render_* > preview_*）
python3 post.py --preview all --out-dir /tmp/fpv_all --workers 6   # 可选全量 mock 压力测试
```

- `--render`（默认全 540 帧）输出 `composed/xxxxx.jpg`；`--frames` 子集或 `--preview` 输出 `post_preview/{render|preview}_xxxxx_<shot>.jpg`，`--out-dir DIR` 可改为规范数字名。
- `--workers` 默认 **6**（最大 8，`1` 为单进程）。`--force` 覆盖已有输出；默认存在即跳过（断点续跑）；临时文件 + `os.replace` 原子写入。
- 缺输入：`--strict` 在动手前列出缺失范围并 exit 2、不写任何文件；非 strict 只合成可合成帧并在结尾 exit 2。缺帧会打印如 `[MISSING] FPV renders (N): 0–449 -> .../renders`、`[MISSING] end-card frames local (...): ...`。
- 缺 `telemetry.json`（或不可解析）：`--render` 下视为输入缺失（0–449 帧不可合成，同上）；`--preview` 则自动使用程序化 fallback 数值。若 telemetry 存在但**个别字段缺失/非数值**，逐字段回退（heading/pitch/roll/speed/altitude/battery 用合理模拟值，timecode 由 `frame@24fps` 推算），不报错、不中断。
- 退出码：0 成功；1 个别帧异常；2 参数/字体/输入缺失（含 full run 后 composed 不齐）。

### 输入/输出约定（已核对）
- `renders/{fpv_frame:05d}.png`，`fpv_frame` **00000–00449**，1920×1080 RGB。读取后校验尺寸，尺寸不符会报出文件名与实际尺寸。
- `endcard_frames/{local:05d}.png`，`local` **00000–00089** ↔ 成片帧 **450–539**。**直接原样转存 JPEG q95 4:4:4：不加 HUD、不加黑边、不调色、不裁切**（仅 JPEG 量化）。`--render` 下文件缺失/尺寸不符清晰报错；`--preview` 下缺失才用带 PLACEHOLDER 标注的占位图（已验证真实 `endcard_frames` 90/90 存在，现有预览片尾帧直接来自它）。
- `telemetry.json`：`{"fps":24,"frames":[...]}`，覆盖 0–449。当前文件 450 条、字段完整（`frame`, `shot`, `heading_deg`, `pitch_deg`, `roll_deg`, `speed_kmh`, `altitude_m`, `battery_pct`, `timecode` 等）。脚本只读取 `frame` 索引与展示字段，`shot`/`pos` 等不依赖。
- 片段 450–539 的 HUD 不出现；HUD 只画在 0–449 的真实 FPV 画面上。

## 3. 设计说明

### 3.1 全画幅 / 切点
- 3D 原始 1920×1080 全幅直接作为画布，**无上下黑边**，无裁切。
- 镜头切点：0 / 90 / 180 / 300 / 450（`s01_xuanhuai` 0–89、`s02_arch_lake` 90–179、`s03_dorm_canyon` 180–299、`s04_tower_ascent` 300–449、`endcard` 450–539）。
- **不做 cross-dissolve**。在内部切点 90 / 180 / 300 的整帧叠加一层极轻的暖金 speed pulse（单帧 screen，`amp=0.115`，径向光晕 + 极淡水平拉丝；见 `Look.add_cut_flash`），不遮运动；切点不改变帧时序。0 与 450 不闪。

### 3.2 FPV 调色（与主片同族、略更硬朗）
全部基于 1920×1080 RGB，用预生成 LUT + PIL C 级操作（`post_utils_fpv.Look`）：
- S 曲线对比 c=**0.19**（主片 0.16），端点保持；通道 LUT 同时完成暖高光 / 青墨阴影分调与轻白平衡（R×1.014、B×0.982）。
- 饱和度 ×**1.12**（主片 1.10）。
- 极淡 bloom：高光软阈值 0.62→0.82（γ1.2），1/4 分辨率高斯 σ=4.8，screen 后按 0.30 混合（比主片 0.35 更克制一点，保留清晰）。
- 椭圆 vignette `1−0.185·r^2.1`（比主片略强），另加静态 HUD shade（上/下/左右边角墨色渐变，给 HUD 可读性，不会像黑边）。
- 非常细的固定种子颗粒（σ=1.55，12 张 tile，`frame%12` 逐帧换），int16 加在调色后的原画上；只给 3D 区域，HUD 保持锐利。
- 原画颜色和模型清晰度保留：仅轻对比/饱和，无 LUT 纹理化、无重噪声。

### 3.3 常驻 FPV HUD / OSD（遥测实时驱动）

安全边距 54–64 px，四角细取景角标（38 px 内缩的 22 px L 形拐角）+ 四边极轻的墨色渐变。所有文字/图形略透明、暖白 `#F7F0DE` / 金 `#E6C586` / 浅青 `#96DADB` / 红 `#E75C4F`，字体 Avenir Next Regular/Medium/Demi（数字）+ Hiragino/Songti（中文标题）。HUD 布局（全局坐标 1920×1080）：

- **左上**：闪烁红点（`frame%24<12` 亮 26 px 红点；否则 20% 暗）+ `REC`（Avenir Demi 17，字距 2.4）+ 时间码（Avenir Medium 22，取自 telemetry `timecode`；缺失则由帧号推算）；第二行微字 `AIR 01 · MINHANG CAMPUS · 5.8 GHz`（12px，金色 66%）。
- **右上**：信号 5 格（浅青小柱）+ `FPV · MANUAL`（Demi 15，字距 2.5）；第二行 `BAT` 小标 + 电池图标（按 `battery_pct` 实时填充，≤20% 变红）+ `NN%`（Demi 21）。
- **顶部居中航向带**：`HDG NNN°`（Demi 12 金 + 17 暖白）与尺带（±50° 可见，每 5° 短刻度、15° 长刻度、30° 数字标签 0–330，按 `heading_deg` 连续滚动，头尾渐隐 + 指针金色倒三角；`heading_deg` 回绕 0/360 平滑处理）。下方有 660×132 的极淡墨色柔衬底，确保刻度在亮场景也清晰。
- **画面中心**：细圆环准星（半径 27，四段断弧）+ 上下左右小刻度 + 斜点 + 金色中心 2px 圆点，带暗描边，整体约 42–58% 不透明度，不挡主体。
- **左下**：`SPD` 小金字标（字距 3.2）+ 大数字 `000`（Avenir Demi 46，三位，按 `speed_kmh` 四舍五入）+ `KM/H` 单位 + 12 段速度条（0–80 km/h 线性映射；已点亮暖金，未点亮 18% 白）。
- **右下**：`ALT` 金标 + 大数字 `00.0`（Demi 46，`altitude_m` 一位小数）+ `M`；下方右对齐 `PIT ±00.0°   ROLL ±00.0°`（Medium 13，1.35 字距）与极简 roll 小刻度——即倾角/方位度数指示。
- **底部居中微字**：`AIR 01 · 4K UHD / 24 FPS · SJTU MINHANG`（12px，字距 2.5，约 52% 白）。
- 所有 HUD 文本的位置固定、数值列对齐（等宽数字布局，不抖动）。HUD 始终在 0–449 画面四角，不进入中央主体；450–539 完全无 HUD。

遥测字段与 HUD 映射：`heading_deg→航向带+HDG`、`pitch_deg/roll_deg→PIT/ROLL`、`speed_kmh→SPD 三位数+速度条`、`altitude_m→ALT`、`battery_pct→电池+%`、`timecode→REC`（缺失时按 `frame@24fps` 生成 `HH:MM:SS:FF`）。每帧实时读取，非静态示意值。

### 3.4 标题 / 章节字幕层次

- **开场大片头（仅镜头 1）**：**F5–F52**。透明度：F5 起 14 帧 smoothstep 淡入（到 F18 全显），F19–38 保持，F39–52 14 帧淡出，F53 起为 0；同时记录 18px 上滑 ease-out。左对齐块位于左上（x=112, 约 y=214–470），不占满屏：
  - 小金字 `番外篇 · FPV DRONE CUT`（Avenir Demi 20 + Hiragino W6 19，tracking 3.6，金色渐变）
  - 大宋体 **`穿行交大`**（Songti Black **86 px**，tracking 5，暖白→暖金渐变 + 柔影）
  - 金色细线 + 菱形（make_rule 72×8）
  - 副文 `换一双眼睛，贴地飞过方寸校园`（Hiragino W3 27，暖白）
  - 英文 `LOW-ALTITUDE FLIGHT THROUGH SJTU`（Avenir Medium 13，tracking 4，淡金）
  - 配左侧 1280×620 墨色柔和 scrim（随标题淡入淡出）。
- **分镜章节字幕（每镜头前段）**：每个镜头 **local 6–35**（30 帧 = 1.25s）：local 6 起 10 帧淡入（6–15），16–25 保持，26–35 淡出（10 帧），local 36 起为 0。左下、SPD 上方（x=112，y≈770–900）；12px 上滑；配左下 1560×560 的 soft scrim。样式：主线（数字/斜杠 Avenir Demi 44 + 中文 Songti Black 50，暖白渐变）、英文小号加宽字距（Avenir Demi 15 / Hiragino W6 15，tracking 3.2，金色）、金色细线菱形、中文副文（Hiragino W3 24，暖白）。四段文案：

| 镜头 | 章节主行 | 英文行 | 副文 |
|---|---|---|---|
| S1 `s01_xuanhuai` 0–89 | `01 / 宣怀大道` | `XUANHUAI AVENUE · TREE-LINED CORRIDOR` | 从东大门内侧起飞，沿着林荫中轴线低空切入校园 |
| S2 `s02_arch_lake` 90–179 | `02 / 思源门 → 思源湖` | `UNDER THE ARCH · LAKE SKIM` | 从双弧白拱下一钻而过，贴着湖面掠过白帆 |
| S3 `s03_dorm_canyon` 180–299 | `03 / 宿舍楼宇峡谷` | `RESIDENTIAL CANYONS` | 在暖黄与陶土红的楼群之间穿梭 |
| S4 `s04_tower_ascent` 300–449 | `04 / 绕塔攀升` | `TOWER ASCENT` | 贴着玻璃中庭塔盘旋拉升，把校园尽收眼底 |

  说明：S1 的 opening 大片头（F5–52）与章节字幕（local 6–35，即 F6–F35）在前 1.25 s 同屏分居左上 / 左下，随后章节先退、大片头到 F52 才退；F53 起 S1 只剩 HUD。S2–S4 章节分别在 F96–125、F186–215、F306–335 显示，之后只剩 HUD。S2 的 `→` 使用 Songti 中文字体（避免 Avenir 缺箭头字形）。
- **片尾卡 450–539**：不叠任何 HUD / 字幕 / 闪白 / scrim，原样读取 `endcard_frames/{local:05d}.png` 转 JPEG。

所有 title 层都带双层高斯柔影（8.5px 60% + 2px 45% 深墨底）并随透明度同步缩放；文字位置与字号在 1920×1080 内已逐帧检查无溢出、无截断、无豆腐块。

## 4. 测试记录（接手时真实 renders 尚在生成，使用现有预览 + 起始真实帧验证）

- **`--check`**：`fonts OK`、`endcard frames 90/90`、`telemetry OK (450/450 frames present)`。检查时 `renders` 仍在写入（若干帧起）；script 对缺失 renders 的预检正确 listing 缺失区间并 exit 1。
- **预设 mock 预览 23 张**（`post_preview/preview_*.jpg`，均 1920×1080 JPEG q95）：
  `10, 26, 45, 70, 96, 108, 130, 165, 186, 198, 240, 280, 306, 318, 345, 400, 438, 90, 180, 300, 455, 500, 539`
  - 覆盖：开场淡入/全显/保持/HUD only、四段章节淡入-全显-中段、三个内部切点、结尾三个时点。
  - 预览背景优先用真实 `fpv/previews/*.jpg`（960×540 提高至 1080p；主渲染团队生成，44 张）；真实 `renders` 若存在优先；`mock_plates/` 仅最后兜底。片尾 455/500/539 已来自真实 `endcard_frames`。
  - 图像检查：调色、HUD、中英文标题、`→`、`「」`、数字等均正常；顶部航向带加了柔衬底后亮场景可读；`post_contact.jpg` 1920×1382 已从 16 格样帧生成（13 个 3D 预览格 + 3 个真实 endcard 格）。
- **真实渲染样帧 3 张**：`post_preview/render_00000_s01_xuanhuai.jpg`、`render_00005_...`、`render_00006_...`（由 `python3 post.py --render --frames 0,5,6` 从当时新出现的真实 1920×1080 renders 合成，exit 0）。已开图检查：真实帧调色清晰、HUD 正常；F6 的片头 scrim 与标题淡入正常。`--render` 的尺寸校验、真实帧读取通过。
- **全量 540 帧 dry run（mock 路径，`--preview all --out-dir /tmp/fpv_all --workers 6`）**：**29.5 s**，18.4 f/s，540/540 完成、0 错误；全部 1920×1080。用真实 renders 预计同量级或略慢（当前 6 workers 足够 **≤1 分钟**，满足要求；主 agent 可用 `--workers 6`）。所有 450–539 在 `--render` 下直接 copy `endcard_frames`，已单独验证 `--render --frames 500` 输出存在（exit 0）。
- 时序自检：opening 非零帧 F5–F52（峰值 1.0 在 F19–F38）；四个 shot 的 chapter 非零 local 6–35（峰值 local16–25）；切点 90/180/300 只闪 1 帧。
- 缺输入路径测试：`--render --frames 26 --strict` 在 renders 尚缺时 exit 2、不写文件；`--render --frames 26,500` 非 strict 时仅合成 `00500.jpg`、exit 2 并列出 missing；`--preview` 无 renders 也可完整工作。
- 续跑：同一 `--out-dir` 再跑会跳过已存在帧（`skipping ...` / pre-skipped）；`--force` 覆盖；原子写入。
- 已通过 `python3 -m py_compile post.py post_utils_fpv.py`；字体：Songti/Hiragino/Avenir Next 三套系统字体均 OK。

## 5. 接手注意 / 待主 agent 收尾

1. 等 `renders/` 达到 **450/450**（`--check` 显示 `READY for --render`，exit 0）后运行：
   ```bash
   cd .../SJTU-Minhang-Campus/video/fpv
   python3 post.py --render --workers 6 --strict
   ```
   脚本默认全 540 帧写入 `composed/`；完成后可看日志 `errors=0` 并 `ls composed | wc -l` = 540。如果中途中断，重复上述命令即可断点续跑。`renders/` 尚缺时 `--strict` 会立刻列出缺失区间并 exit 2，不会产生半成品。
2. 全部完成后建议运行 `python3 post.py --contact`，总览将自动切到 composed 成片帧（当前总览为 preview mock + 真实 `endcard_frames` 样帧）。`composed/` 全部生成后 `--check` 显示 composed 540/540，`--contact` 自动读 `composed/{frame:05d}.jpg`。
3. 450–539 的 `endcard_frames` 已存在（90/90，1920×1080）；脚本原样转存且无任何 HUD。`telemetry.json` 当前 450/450 可用；若个别字段空值脚本逐字段回退。
4. 本目录只新增/改写了自己的 `post.py`、`post_utils_fpv.py`、`post_preview/`、`post_contact.jpg`、`fpv_post_notes.md`、`mock_plates/`；`renders/`、`endcard_frames/`、`previews/`、`preview_selected.jpg`、`render_fpv.py`、`build_paths.py`、`telemetry.json`、`paths.json`、`clearance_report.json` 等主/他 agent 文件均未改动。
5. 当前（交付时）真实 renders 仍在渲染中（主 agent 启动于 ~14:00，约 3 s/帧）；因此 `composed/` 尚未由我生成，等待主 agent 在所有真实帧齐全后运行上条 `--render` 命令。预览样帧中 `render_*` 仅 0/5/6 三帧为真实帧，其余 preview 背景来自主渲染团队的 `previews/` 960×540 静帧（decoded plate，mock 用途）。
