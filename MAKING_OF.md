# 上海交通大学闵行校区 · 校园立体沙盘

> 本文记录原始制作过程。公开工程的文字已转为网格，未附带系统字体。[影片与离线版](RELEASES.md) · [授权说明](OPEN_SOURCE_NOTES.md)

一座放在胡桃木台座上的「校园建筑模型」：用真实校园轮廓、建筑底图、水系、道路与运动场数据打底，再手工搭建东大门、新图书馆、包玉刚图书馆、思源湖心雕塑、思源门、霍英东体育中心与南大门等标志建筑。

![总览渲染](render_overview.png)

## 🎬 漫游短片《方寸交大》

![方寸交大 · 成片海报](SJTU_Minhang_Campus_Tour_Poster.jpg)

**成片：[SJTU_Minhang_Campus_Tour_1080p.mp4](https://github.com/JunbiaoXue/SJTU-Minhang-Campus/releases/download/v1.0.0/SJTU_Minhang_Campus_Tour_1080p.mp4)（130.6 MiB，GitHub Releases 发布资产，见 [RELEASES.md](RELEASES.md)；不占仓库普通 Git 对象）**
58.75 秒 · 1920×1080 · 24 fps · H.264 High / yuv420p / BT.709 · AAC 48 kHz 立体声 · 约 131 MB。

这不是简单的静帧轮播，而是一支真正“在模型里飞行”的短片：

- **从数据到校园的片头**：深墨蓝绿蓝图界面，由 `model_data.json` 的真实几何逐层绘出校园边界、266 栋建筑底图、80 段道路多边形、8 处水系与 949 个树木点位；数据读数随扫描实时跳动，最后落成宋体主标题「上海交通大学 · 闵行校区」。
- **11 个 EEVEE 3D 镜头**：全景环拍 → 东大门 → 新图书馆 → 霍英东体育中心 → 暖黄宿舍区滑翔 → 思源湖与樱花 → 包玉刚图书馆 → 思源门 → 南大门 → 东区大草坪与致远湖 → **从校园内部升空拉远，揭示整座沙盘**的终章。
- **电影包装**：2:1 宽银幕画幅嵌在 1080p 画框内；克制的暖高光/青墨阴影调色、柔光、暗角与细颗粒；每站配有中英双语字幕与副题；片尾落版「方寸交大 / A CAMPUS IN MINIATURE」。
- **原创配乐**：96 BPM、D 小调/F 大调，约 28 层全程序化合成（detuned-saw pad、FM 玻璃钟琴主题、8→16→32 分琶音、sub bass、鼓组、risers、impact、whoosh、S02 江南五声拨弦、S06 水珠/水琶音）；片头 5.0s 第一次大 release、48.75s 升空揭示段第二次大 release、55.0s 落入 Fmaj9 解决，与剪辑切点逐帧对齐。母带 −15.0 LUFS、真峰值 −2.4 dBTP。
- **成片校验**：1410 帧解码 0 错；成片 −15.0 LUFS / 真峰值 −2.6 dBFS；H.264 High + AAC-LC 高兼容性封装，`faststart` 已启用。

短片制作流程、分镜时间表、技术细节和重新生成方法见 [video/README.md](video/README.md)；更多制作脚本与配乐/设计说明保留在 [video/](video/) 中。

## 🚁 番外短片《穿行交大 · FPV 无人机穿行版》

![穿行交大 · FPV 无人机番外篇](SJTU_Minhang_Campus_FPV_Poster.jpg)

**成片：[SJTU_Minhang_Campus_FPV_1080p.mp4](https://github.com/JunbiaoXue/SJTU-Minhang-Campus/releases/download/v1.0.0/SJTU_Minhang_Campus_FPV_1080p.mp4)**
22.5 秒 · 1920×1080 全画幅 16:9 · 24 fps · 540 帧 · H.264 High / yuv420p / BT.709 · AAC-LC 48 kHz 立体声 · 约 41 MB。

如果正片是建筑电影式环绕与航拍，这支番外就是坐在 FPV 穿越机上的 **贴地、贴水、贴楼 FPV 穿行**：16–18.5 mm 超广角、真实倾斜转弯、镜头运动模糊与逐帧飞控 HUD。

- **01 宣怀大道**（0.00–3.75s）：从东大门内侧上空俯冲，沿林荫中轴线贴着树冠层高速向西，玻璃图书馆塔在正前方逼近，最后压坡拉起。
- **02 思源门 → 思源湖**（3.75–7.50s）：俯冲对准双弧白拱，**从拱心下方一钻而过**；越过樱花树林后贴着思源湖水面掠过白帆与红色「04」珐琅编号牌，最后拉起，包玉刚图书馆与远处新图书馆塔同框。
- **03 宿舍楼宇峡谷**（7.50–12.50s）：俯冲进入文俊路，在暖黄宿舍、红白楼房与「涵泽湖」水岸之间的窄道贴楼穿行，出楼群后压坡度右转。
- **04 绕塔攀升**（12.50–18.75s）：贴近新图书馆玻璃中庭塔，以约 1.5 模型单位半径螺旋上升绕塔约 350°，从平视塔身拉升到俯瞰整片校园。
- **FPV 专属 HUD**：实时驱动 REC 时间码、航向带、速度、高度、俯仰/横滚、电池、信号与准星；开场三行大字「**穿行交大**」、每段精简章节字幕。遥测为风格化参数（1 模型单位/秒显示为 20 km/h，1 模型单位高度显示为 12 m）。
- **撞不穿模**：所有航线先做逐帧净空审计，对照 266 栋建筑轮廓与高度、949 棵树的树冠包络、手工地标以及实体编号牌——四段航线 **0 命中**（最小建筑净距：宣怀大道 0.428、思源门/湖 0.075、宿舍峡谷 0.066、绕塔 1.235；思源湖段最小树冠净距 0.328）。
- **声音与落版**：使用原片最后一班原创配乐高潮段（36.25→58.75s，S08 重鼓推入 S11 大 release 到 Fmaj9 解决），切点精确落在拍点 58/64/70/78/88/94；片尾卡「**穿行交大 / FPV DRONE CUT**」在真实校园线稿上画出青金发光航迹、5 个航点与四旋翼光标。
- **成片校验**：540 帧全量解码 0 错误；−13.8 LUFS / LRA 2.7 LU / 真峰值 −2.6 dBFS；H.264 High + AAC-LC，`faststart`。

航迹、HUD、净空报告、制作脚本与重跑方法见 [video/fpv/README.md](video/fpv/README.md)。

## 交付文件

| 文件 | 内容 |
| --- | --- |
| [SJTU_Minhang_Campus_FPV_1080p.mp4](https://github.com/JunbiaoXue/SJTU-Minhang-Campus/releases/download/v1.0.0/SJTU_Minhang_Campus_FPV_1080p.mp4) | **FPV 无人机穿行番外成片**（22.5s / 1080p 全画幅 / 24fps / HUD / 配乐高潮段 / 约 41 MB） |
| [SJTU_Minhang_Campus_FPV_Poster.jpg](SJTU_Minhang_Campus_FPV_Poster.jpg) | FPV 番外海报（1920×1080） |
| `SJTU_Minhang_Campus_Tour_1080p.mp4`（Releases，见 [RELEASES.md](RELEASES.md)） | **漫游短片成片**（58.75s / 1080p / 24fps / 原创配乐 / 131 MB） |
| [SJTU_Minhang_Campus_Tour_Poster.jpg](SJTU_Minhang_Campus_Tour_Poster.jpg) | 短片成片海报（1920×1080） |
| [SJTU_Minhang_Campus.blend](SJTU_Minhang_Campus.blend) | 可编辑的 Blender 工程（Blender 5.2.0 LTS，EEVEE；文字已转为网格，无外部贴图依赖） |
| [render_overview.png](render_overview.png) | 2400×1600 总览渲染（主视图） |
| [render_top_plan.png](render_top_plan.png) | 2400×1600 正俯视渲染 |
| [render_southwest_closeup.png](render_southwest_closeup.png) | 2400×1600 西南区近景：思源湖、包玉刚图书馆、思源门与上/中/下院 |
| [render_eastgate_closeup.png](render_eastgate_closeup.png) | 2400×1600 东大门近景 |
| [video/](video/) | 短片导演脚本、镜头轨迹、原始配乐 WAV、动态图形/调色合成脚本、分镜总览与制作说明 |
| [video/fpv/](video/fpv/) | FPV 番外航线生成器、逐帧净空审计、HUD/调色合成器、片尾卡生成器、成片总览与制作说明 |
| `source/` | 完整生成脚本、处理后的几何数据及底图原始数据（可选，用于重建） |

## 模型里有什么

- **真实骨架**：OpenStreetMap 校园边界（way 288249651），裁切后的 **266 栋**建筑轮廓、道路与步道网、湖泊与河道（思源湖、致远湖、涵泽湖、同德湖、淡水河等）、运动场地及绿地。
- **7 处手工精模**：
  1. **东大门 · 紫气东来**：重檐青瓦屋顶（弯曲屋面、金色正脊/戗脊/檐口、吻兽、瓦垄）、朱红墙身与立柱、格扇窗、拱券门、门钉、匾额与一对石狮；前庭石坪遮住了底图水道。
  2. **新图书馆**：以真实建筑轮廓为基座，白色退台「书山」、玻璃中庭塔、层间白带与南入口雨篷。
  3. **包玉刚图书馆**：思源湖北岸的退台式红砖图书馆，象牙色露台边线、带形窗与玻璃楼梯间。
  4. **思源湖 ·「迸发的力量」**：湖心三片鼓起的白色风帆雕塑。
  5. **思源门**：两道白色弧形拱梁、7 根斜拉索、拱顶 SJTU 徽章与「思源门」校名碑。
  6. **霍英东体育中心**：白色充气膜「舒芙蕾」穹顶（扇贝鼓包、膜缝）、环窗与斜置训练馆、入口雨篷。
  7. **南大门 · 凯旋门**：石构拱门、拱券线脚、牌匾、两侧柱廊与台阶。
- **8 个编号地标**：东大门、新图书馆、包玉刚图书馆、思源湖、思源门、霍英东体育中心、南大门、上院·中院·下院。珐琅红金边编号牌可直接在 `.blend` 里选中。
- **约 950 棵乔木**：低多边形树冠按鼠尾草绿、深林绿、嫩叶绿、银杏金与樱花粉分组为可单独隐藏的对象；树干合并为一个对象；含思源湖樱花环与宣怀大道等林荫道。
- **展台与题字**：胡桃木台座、黄铜嵌线、暖白卡纸面；压印标题、图例、地标索引、1 BU = 100 m 的 100 m 比例尺与给出真实北向的指北针。
- **棚拍系统**：冷暖三盏面光 + 一盏日光平行光、无缝地面、4 个相机（总览、正俯视、西南近景、东大门近景）。

![西南区近景](render_southwest_closeup.png)

![正俯视图](render_top_plan.png)

## 打开与使用

1. 直接用 Blender 5.2 或更新版本打开 [SJTU_Minhang_Campus.blend](SJTU_Minhang_Campus.blend)。
2. 文件在 **Layout** 工作区默认进入 `相机_总览_3-4俯视` 并隐藏了叠加层；切换工作区（如 Modeling / Shading）即可自由旋转、选择与编辑。
3. 小键盘 `0` 进出相机视图，滚轮调整视口大小；`F12` 用当前相机渲染。
4. 场景大纲（Outliner）按以下集合组织，带有中文名和 `开始阅读 · README`、`数据来源与比例说明 · SOURCES` 两个文本数据块：

```text
00_展台与题字 · Plinth & Type
01_地形与景观 · Terrain            （地形基底 + 18 个平铺图层：绿地、水系、护岸、运动场、道路等）
02_建筑群 · Buildings
   ├─ 02a_教学科研 · Academic
   ├─ 02b_学生生活 · Living
   ├─ 02c_文体公共 · Culture
   └─ 02d_校园服务 · Services
03_地标精模 · Landmarks            （7 个地标各占一个子集合，可整体开关或单独编辑）
04_树木与植被 · Trees
05_标识与图例 · Annotation
90_摄影棚 · Studio                 （灯光、4 个相机、棚拍地面）
```

- 摄影棚集合可整组关闭以获得干净的模型视图；`M` 键可快速隐藏选中物体。
- 建筑是独立对象，多数带 `osm_id`、`类别`、`建筑类型`、`高度_示意单位` 等自定义属性；可逐栋修改材料、高度或位置。
- 想快速换个风格：在材质属性里改 `Terracotta`（红砖）、`Honey`（宿舍暖黄）、`SlateBlue`（科研/公建青灰）、`RoofClay` 等材质的基色即可全局生效。

![东大门近景](render_eastgate_closeup.png)

## 比例与再创作说明

- **模型不是测绘成果**：这是面向展示的风格化建筑模型，不是施工图、GIS 量测成果或精准复原。建筑高度为了可读性作了约 2.5 倍的示意夸张。
- **水平比例**：`1 Blender 单位 = 100 m`（横向）。校园长轴（OSM 最小外接矩形长边）旋转 20° 到画面水平，因此画面上方不是正北；指北针红针指向真实北向（向右上偏 20°）。
- **真实 vs 再创作**：266 栋普通建筑的平面轮廓来自 OSM 底图；其层数优先采用 OSM 的 `height` / `building:levels`，缺失时按建筑类型和占地估算。红砖/暖黄/青灰等色彩为按功能分区的设计编码，并不对应每栋楼真实外墙颜色。7 处地标为参考公开资料与照片后的手工风格化再创作。
- **数据快照**：OpenStreetMap 2026-12-16，ODbL 1.0。版权归 OpenStreetMap contributors；许可：<https://www.openstreetmap.org/copyright>。
- **照片与资料参考**（仅作观察参考，未在工程中嵌入）：
  - Wikimedia Commons：[Sjtu east gate](https://commons.wikimedia.org/wiki/File:Sjtu_east_gate.jpg)、[东大门](https://commons.wikimedia.org/wiki/File:交大东门_-_East_Gate_of_SJTU_-_2011.12_-_panoramio.jpg)、[SJTU Library](https://commons.wikimedia.org/wiki/File:SJTU_Library.JPG)、[Baoyugang Library@SJTU](https://commons.wikimedia.org/wiki/File:Baoyugang_Library@SJTU.jpg)、[思源门一带](https://commons.wikimedia.org/wiki/File:SJTU_Gate_1(No.800_DongChuan_Road)and_JingJing_Hall_20140502.jpg)、[SJTU “Arc de triomphe”](https://commons.wikimedia.org/wiki/File:SJTU_%22Arc_de_triomphe%22.JPG)、[Siyuan Lake](https://commons.wikimedia.org/wiki/File:Siyuan_Lake_SN_SJTU.jpg)
  - [上海交通大学闵行校区 · 维基百科](https://zh.wikipedia.org/wiki/上海交通大学闵行校区)；[霍英东体育中心揭幕报道 · 上海交大体育系](https://tiyuxi.sjtu.edu.cn/info/1078/1302.htm)。

## 重新生成（可选）

`source/` 中保留了完整流程；所有依赖数据都在目录内，无需联网即可重建 `.blend` 与四张渲染。重新生成的文件会写入 `source/`：

```bash
cd SJTU-Minhang-Campus/source
"/Applications/Blender.app/Contents/MacOS/Blender" -b --factory-startup --python build_sjtu.py
# 只重建工程不渲染：追加 -- --no-render；快速预览：追加 -- --preview
```

完整流程脚本：

```text
fetch_osm.py        抓取 OSM 建筑/道路/运动场与土地利用（带缓存，可跳过）
preprocess_campus.py  投影、旋转到水平长轴、裁切到校园边界，生成 model_data.json / .pkl
generate_foliage.py   在绿地/林荫道/湖岸规划树木分布（避免压占建筑、道路与水面）
make_flat_layers.py   在不依赖 Blender 的环境中三角化所有平铺图层
build_sjtu.py         在 Blender 内搭建展台、地图、建筑、地标、树木、题字、灯光与渲染
diorama_lib.py        材质色板与建模工具
landmarks.py          7 处手工地标的程序化建模
```

> 提示：工程使用系统字体 Hiragino Sans GB W3、Heiti TC Medium 与 Avenir Next Bold，公开版仅保存网格；正常打开与编辑模型不依赖这些字体文件。仅在重新生成文字时才需 macOS 上存在对应字体文件。
