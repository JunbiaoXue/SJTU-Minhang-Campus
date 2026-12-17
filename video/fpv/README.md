# 穿行交大 · FPV 无人机穿行番外篇
### A CAMPUS IN MINIATURE · FPV DRONE CUT

成片：[SJTU_Minhang_Campus_FPV_1080p.mp4](https://github.com/JunbiaoXue/SJTU-Minhang-Campus/releases/download/v1.0.0/SJTU_Minhang_Campus_FPV_1080p.mp4)
规格：1920×1080 全画幅 16:9 · 24 fps · 540 帧 · 22.5 秒 · H.264 High / yuv420p / BT.709 · AAC-LC 48 kHz 立体声。

正片《方寸交大》偏建筑电影式环绕与滑轨；这支番外篇专门补上 **贴地、低空、穿行的 FPV 无人机视角**：16–18.5 mm 超广角、高速前冲、真实倾斜转弯（bank）、轻微的运动模糊与实时飞控 HUD，让观众像坐在一架穿越微缩校园的 Cinewhoop 上。

![片尾卡 hero](endcard_contact.jpg)

## 1. 四段航线

总长 22.5 秒，直接取原创配乐最后 22.5 秒（原曲 36.25 → 58.75 s）：
- 局部帧 000–089（3.75 s）：`s00_xuanhuai` — **宣怀大道**。从东大门内侧上空俯冲，贴近树冠沿中轴林荫道向西掠过，最后拉起、右转到新图书馆玻璃中庭塔前。镜头 18.5 mm，固定光圈、无景深效果。
- 局部帧 090–179（3.75 s）：`s01_arch_lake` — **思源门 → 思源湖**。从西南侧外广场俯冲，穿过双弧白拱下方（相机以约 0.46 模型单位高度通过净宽约 0.4 的拱心），越过大树、从岛东侧俯冲到湖面高度，贴着水面与白帆擦身而过，最后拉起，以包玉刚图书馆、湖面、「04」编号牌与远处新图书馆塔收尾。镜头 17 mm。
- 局部帧 180–299（5.00 s）：`s02_dorm_canyon` — **宿舍楼宇峡谷**。从南端高空俯冲进入文俊路，在两侧暖黄宿舍、红白楼房与「涵泽湖」水岸之间仅数模型单位的窄道里贴楼穿行；出楼群后在一排宿舍与草坪上方压坡度右转。镜头 18 mm。
- 局部帧 300–449（6.25 s）：`s03_tower_spiral` — **绕塔攀升**。从东南高空俯冲到新图书馆塔旁，以近半径 1.5 模型单位、约 350° 的螺旋上升绕塔盘旋（token 最大横滚约 23°），镜头从仰视塔身逐渐变成俯瞰整片校园。镜头 17.5 mm。
- 局部帧 450–539（3.75 s）：片尾卡「**穿行交大 / FPV DRONE CUT**」。真实校园线稿上绘出青/金发光航迹、5 个航点、四旋翼光标与遥测装饰，落版配乐 Fmaj9 解决、渐静谧。

镜头时间点（局部帧 / 秒）：0 / 0.00、90 / 3.75、180 / 7.50、300 / 12.50、450 / 18.75、540 / 22.50。它们恰好对应原曲 S08–END 的拍点 58 / 64 / 70 / 78 / 88 / 94，也对应原配乐 36.25 / 40.0 / 43.75 / 48.75 / 55.0 / 58.75 s 的编曲换和弦/鼓点；画面硬切与 impact/whoosh 对齐，内部三个切换点仅叠 1 帧极轻速度脉冲。

## 2. 这不是一段“随便穿模”的相机

所有航线先用 `build_paths.py` 用 PCHIP 样条生成，再对每一帧做自动净空审计，之后才交给 Blender 渲染：
- 障碍库：266 栋普通建筑的多边形轮廓 + 世界高度、949 棵树的树冠包络（按 kind/size 估半径与树顶）、新图书馆、包玉刚图书馆、思源湖白帆等手工地标的保守外包围盒、以及 **实体编号牌**（例如思源湖上那枚直径约 0.26 模型单位的「04」珐琅圆牌）。
- 相机姿态：位置、注视点分轨；依据相机偏航角速度自动计算横滚坡度并做高斯平滑，限制最大 bank（12°–23°）；叠加轻微有机抖动。宽幅比例 2:1 航线位置与高度在 `paths.json`，每帧 HUD 数据在 `telemetry.json`。
- 最终审计（`clearance_report.json`，阈值：普通建筑/地标横向净距 ≥ 0.065、树冠 ≥ 0.045、编号牌/雕塑 ≥ 0.055；z 高于障碍顶也可通过）：
  - `s00_xuanhuai`：0 命中；最小建筑净距 0.428；相机高于所有树冠。
  - `s01_arch_lake`：0 命中；最小建筑净距 0.075，最小树冠净距 0.328，最小地标/编号牌净距 0.094。
  - `s02_dorm_canyon`：0 命中；最小建筑净距 0.066（贴楼飞行，相机近裁剪面 0.008）；高于所有树冠。
  - `s03_tower_spiral`：0 命中；相机始终高于周围屋顶/地标外包围，最小地标净距 1.235。
- 余量说明：这些是几何近似审计（建模所用数据、树冠用球/椭球上界、地标用外包围盒），用来保证构图上不穿帮，不是物理无人机碰撞仿真。模型本身是风格化建筑沙盘，非测绘。

![FPV 航线总览（红/金/蓝/紫）](fpv_routes_map.jpg)

## 3. FPV HUD 与字体

- 全套 HUD 画在 1920×1080 原始渲染上，全画幅无电影黑边：左上 `REC` 闪烁点 + 递增时间码 + `AIR 01 · MINHANG CAMPUS · 5.8 GHZ`；顶部中央航向带（随 `heading_deg` 移动，显示度数）；右上信号格、`FPV · MANUAL`、电池图标与百分比；中央极细四向十字 + 准星圈；左下 `SPD xxx KM/H` 与分段速度条；右下 `ALT xx.x M`、`PIT`、`ROLL`；四角取景折角；底部微字 `AIR 01 · 4K UHD / 24 FPS · SJTU MINHANG`。
- 遥测为**风格化参数**：速度按 1 模型单位/秒 = 20 km/h 展示，ALT 按 1 模型单位 = 12 m 展示（使相机高度约 3–32 m 读起来像低空 FPV）；并非真实 GPS 数据。heading 由相机朝向换算成罗盘角（+Y 北为 0°、+X 东为 90°）；PIT/ROLL 取样条相机姿态。电池从 97.5% 缓慢下降，仅作 HUD 氛围。
- 字幕：开场局部帧 5–52 出现片头 — 金色小字 `番外篇 · FPV DRONE CUT`、宋体大字 **穿行交大**、副文「换一双眼睛，贴地飞过方寸校园」、英文 `LOW-ALTITUDE FLIGHT THROUGH SJTU`；之后每段镜头 local 6–35 淡入/淡出精简章节字幕（宣怀大道 / 思源门→思源湖 / 宿舍楼宇峡谷 / 绕塔攀升），副文点出该段体验；片尾卡无 HUD。
- 字体：Songti.ttc（Songti SC Black）、Hiragino Sans GB、Avenir Next（Medium/Demi/Heavy）；全部本地系统字体，无网络依赖。

## 4. 后期与声音

- 渲染：`render_fpv.py` 载入主 `.blend`（只读、不保存），沿用主片 EEVEE 设置：1920×1080，12 TAA samples，screen-space ray tracing + fast GI，AgX / Medium High Contrast / −0.28，PNG 8-bit。为了 FPV 速度感打开 EEVEE camera motion blur，shutter 0.17；相机每帧写 keyframe + 线性插值，使运动模糊真正作用于运动相机。关闭景深（避免超广角近景变成不自然虚化）。
- 合成：`post.py` 对每帧做与主片统一但更硬朗的调色（S 曲线、略高饱和、暖高光/青墨阴影、轻微 bloom、暗角、细颗粒），再叠加 HUD、字幕、暖金 speed pulse；本机全量 540 帧用 6 worker 约 23 秒。片尾帧 450–539 直接原样转 JPEG（不叠 HUD/字幕）。
- 音轨：`audio.wav` 是从 `../audio/score.wav` 原样截取的 36.25–58.75 s（2,820,000 采样切片中的 1,080,000 个，48 kHz / 24-bit 立体声），只加了开头 12 ms 极短淡入防止截断咔哒；它包含原曲 S08 F(add9) → S09 重鼓 Dm(add9) → S10 Bb(add9) 推向高潮 → S11 F(add9) 大 release → END Fmaj9 终曲 resolve 与 0.3s 静音。未改动原曲，也没有任何外部采样。

## 5. 重跑 / 修改

```bash
cd SJTU-Minhang-Campus/video/fpv

# 1) 重新规划/净空检查（改路径常量后；不依赖 Blender）
python3 build_paths.py                 # -> paths.json, telemetry.json, clearance_report.json, fpv_routes_map.jpg

# 2) 预览任意局部帧（960×540 JPEG，带 motion blur）
"/Applications/Blender.app/Contents/MacOS/Blender" -b --factory-startup \
  --python render_fpv.py -- --preview 0,26,112,151,240,318,345,449

# 3) 正式渲染 450 帧（1920×1080 PNG；断点续渲自动跳过已有帧）
"/Applications/Blender.app/Contents/MacOS/Blender" -b --factory-startup \
  --python render_fpv.py -- --render

# 4) 生成片尾卡 90 帧（若 endcard_frames/ 被清理）
python3 make_endcard.py

# 5) HUD + 调色 + 字幕合成（读取 renders/、endcard_frames/、telemetry.json）
python3 post.py --check
python3 post.py --render --workers 6 --strict     # -> composed/00000.jpg … 00539.jpg

# 6) 重建 FPV 配乐片段（若 audio.wav 不存在）
ffmpeg -y -i ../audio/score.wav -ss 36.25 -t 22.5 -af "afade=t=in:st=0:d=0.012" -c:a pcm_s24le audio.wav

# 7) 压制成片（H.264 High / yuv420p / BT.709 limited + AAC-LC 256k，faststart）
./encode_fpv.sh                        # -> ../../SJTU_Minhang_Campus_FPV_1080p.mp4
```

> 和主片一样，体积较大的逐帧中间产物（`renders/`、`composed/`、`endcard_frames/`、`previews/`、`post_preview/`）在成片校验后不保留；保留脚本、航迹/遥测/净空 JSON、关键静帧与总览。按上面第 1→7 步可从主 `.blend` 完全重建。
> 本机实测：450 帧 EEVEE 运动模糊渲染约 16.6 分钟，合成 23 秒，crf16 slow 压制 66 秒；`make_endcard.py` 90 帧约 24 秒。

## 6. 文件清单

| 文件 | 作用 |
|---|---|
| `README.md` | 本说明 |
| `fpv_routes_map.jpg` | 四条航线俯视总览 |
| `clearance_report.json` | 逐镜头净空审计结果 |
| `paths.json` / `telemetry.json` | 每帧相机位姿/四元数/镜头 & HUD 数据 |
| `build_paths.py` | 航线、姿态、遥测与净空检查生成器 |
| `render_fpv.py` | Blender EEVEE FPV 渲染器 |
| `make_endcard.py` / `endcard_notes.md` | 片尾逐帧设计生成器与说明 |
| `post.py` / `post_utils_fpv.py` / `fpv_post_notes.md` | 调色 + HUD/字幕 + 转场合成器与说明 |
| `audio.wav` | 从原创配乐截取的 22.5s 无损片段 |
| `encode_fpv.sh` | ffmpeg 压制脚本 |
| `fpv_storyboard.jpg` / `post_contact.jpg` / `endcard_contact.jpg` | 成片总览 / 合成看板 / 片尾设计总览 |
| `../../SJTU_Minhang_Campus_FPV_Poster.jpg` | 成片海报（片尾主视觉「穿行交大」；位于项目根目录） |
| `final_qa.json` | 成片技术校验记录 |

底图数据 © OpenStreetMap contributors（ODbL）。本片为非官方同人创作与风格化建筑沙盘；不是测绘成果，也不代表上海交通大学官方。
