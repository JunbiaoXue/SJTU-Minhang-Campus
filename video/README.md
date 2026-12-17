# 方寸交大 · A CAMPUS IN MINIATURE
### 上海交通大学闵行校区 · 校园立体沙盘 3D 漫游短片

成片：[SJTU_Minhang_Campus_Tour_1080p.mp4](https://github.com/JunbiaoXue/SJTU-Minhang-Campus/releases/download/v1.0.0/SJTU_Minhang_Campus_Tour_1080p.mp4)（SHA-256 `a86c1615…41fbce`，校验详情见 `final_qa.json`）
规格：1920×1080，24fps，58.75 秒 / 1410 帧，H.264 High / yuv420p / BT.709 limited，AAC-LC 48k 立体声 256k，约 131 MB。
成片响度：−15.0 LUFS，LRA 4.1 LU，真峰值 −2.6 dBFS；全片解码 0 错误，音视频时长均为 58.750s。

![分镜与成片样帧总览](storyboard_contact.jpg)

设计审阅图：`motion/graphics_contact.jpg`（片头/片尾动态）、`motion/post_contact.jpg`（各镜头字幕/调色/转场）。

## 制作流程
1. **3D 分镜渲染** `render_tour.py`：载入 `../SJTU_Minhang_Campus.blend`，按 96 BPM（1 拍 = 15 帧）编排 11 个 EEVEE 镜头，原生 2:1 画幅 1920×960、TAA 12 samples + screen-space ray tracing，写入 `renders/{frame:05d}.png`；帧 120–1319 共 1200 帧。镜头包括全景环拍、东大门、新图书馆、霍英东体育中心、宿舍区滑翔、思源湖、包玉刚图书馆、思源门、南大门、东区大草坪与致远湖，以及从校园内部升空拉远的终章全景。
2. **原创配乐** `audio/score.py` → `audio/score.wav`：96 BPM、D 小调/F 大调、48 kHz 立体声，原创程序化编曲（无外部采样/版权素材），与各镜头切点对齐。
3. **数据蓝图片头 + 片尾卡** `motion/make_graphics.py` → `motion/graphics_frames/`：由真实 OSM 几何数据绘制蓝图式动态地图、标题与落版。
4. **字幕/调色/电影包装** `motion/post.py` → `composed/{frame:05d}.jpg`：将 2:1 镜头放入 1080p 电影黑边，做克制调色、柔光、暗角、细颗粒、HUD 与逐镜头双语字幕/转场。
5. **成片压制** `encode.sh`：ffmpeg 合成画面帧与音轨为最终 MP4。

> 体积原因，约 3 GB 的逐帧中间产物（`renders/`、`composed/`、`motion/graphics_frames/`、`motion/post_preview/`、`preview/`）在成片校验后未保留。按下列顺序即可重新生成：
> `render_tour.py -- --render`（约 37 分钟）→ `motion/make_graphics.py --mode all --workers 4`（约 2.5 分钟）→ `motion/post.py --render --workers 6 --strict`（约 23 秒）→ `./encode.sh`（约 50 秒）。配乐 `audio/score.py --no-stems` 约 150 秒生成 `score.wav`，成品 WAV 已保留。

## 分镜时间表（全局帧 @24fps）
| 镜头 | 全局帧 | 时间 | 内容 |
|---|---|---|---|
| 片头 | 00000–00119 | 0.00–5.00s | 从数据到校园：蓝图动态地图、主标题 |
| s01 | 00120–00299 | 5.00–12.50s | 玻璃沙盘全景环绕 |
| s02 | 00300–00404 | 12.50–16.875s | 01 东大门 · 紫气东来 |
| s03 | 00405–00509 | 16.875–21.25s | 02 新图书馆 |
| s04 | 00510–00584 | 21.25–24.375s | 06 霍英东体育中心 |
| s05 | 00585–00674 | 24.375–28.125s | 学生生活区滑翔 |
| s06 | 00675–00779 | 28.125–32.50s | 04 思源湖 · 迸发的力量 |
| s07 | 00780–00869 | 32.50–36.25s | 03 包玉刚图书馆 |
| s08 | 00870–00959 | 36.25–40.00s | 05 思源门 |
| s09 | 00960–01049 | 40.00–43.75s | 07 南大门 · 凯旋门 |
| s10 | 01050–01169 | 43.75–48.75s | 东区大草坪 · 致远湖 |
| s11 | 01170–01319 | 48.75–55.00s | 从校园内部升空拉远，揭示整座沙盘 |
| 片尾 | 01320–01409 | 55.00–58.75s | 方寸交大 / A CAMPUS IN MINIATURE |

> 底图数据 © OpenStreetMap contributors (ODbL 1.0)。这是非官方的风格化建筑沙盘与同人短片；不是测绘成果，建筑高度与地标造型做了示意性夸张与艺术再创作。
