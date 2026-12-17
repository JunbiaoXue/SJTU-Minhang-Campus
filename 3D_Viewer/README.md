# 方寸交大 · A CAMPUS IN MINIATURE
### 上海交通大学闵行校区 · 微缩立体沙盘 3D 查看器（离线、免安装、鼠标拖动）

一座放在胡桃木台座上的「方寸校园」：象牙卡纸展台、黄铜嵌线、266 栋建筑底图、7 处手工地标与约 950 棵彩色微缩乔木，
全部是从 `SJTU_Minhang_Campus_Diorama.glb` 读取的真实几何。本目录是它独立的 Three.js r170 离线查看器，


> **微缩立体沙盘 · 非测绘。** 1 unit ≈ 100 m（展台约 30 × 20 单位），为观感与性能做了艺术化概括，不可用于测绘或导航。

---

## 1. 启动

[在线体验](https://junbiaoxue.github.io/SJTU-Minhang-Campus/) · [离线 HTML](https://github.com/JunbiaoXue/SJTU-Minhang-Campus/releases/download/v1.0.0/SJTU_Minhang_Campus_3D_Viewer.html) · [源码运行与打包](../README.md#本地开发--local-development)

下载离线 HTML 后可双击打开。源码目录的 `index.html` 需要通过本地 HTTP 服务访问。macOS 根目录启动器优先打开同目录的离线版，找不到时自动调用 Python 3 启动本地服务。

以下为原始制作过程中的技术记录，测试数值和截图来自当时的环境。

## 2. 功能与操作

| 输入 | 动作 |
|---|---|
| 左键拖动 / 单指拖动 | 绕展台或地标旋转（带阻尼） |
| 右键拖动 / **Shift + 左键拖动** / 双指拖动 | 平移（使用 OrbitControls r170 原生映射，不额外改写按键） |
| 滚轮 / 双指捏合 | 缩放（0.9 – 150 单位） |
| 双击表面 | 聚焦到鼠标下的建筑/展台/树木，镜头拉近并进入自由视角 |
| 观景台 9 个芯片 | 平滑 tween 到对应机位（约 1 s）；悬停 tooltip 显示原始 Blender 影片机位名 |
| `R` / 「重置视角」 | 回到 `p01 方寸全景` |
| `Space` | 开 / 关自动旋转（**默认关**；转动时相机与 toast 提示，第二下关闭后带阻尼缓停） |
| `Esc` | 关闭帮助或性能浮层 |
| 右上「性能 / 帮助 / 全屏」 | 实时帧率/绘制调用/三角面/像素比/GPU 浮层；键位与“非测绘”说明；Fullscreen API |
| 观景台「树木」开关 | 隐藏 / 显示 5 组树冠 + 树干（6 个合并网格，124,108 三角面） |

- UI 专属主题：**深墨 / 胡桃木 / 黄铜金 / 象牙**，顶栏左侧朱砂方印「交」；顶栏中央为「上海交通大学 · 闵行校区 / 微缩立体沙盘 · 非测绘」铭牌。
- 品牌：`方寸交大` / `A CAMPUS IN MINIATURE` / `上海交通大学 · 闵行校区 3D 沙盘` / `SJTU MINHANG · DIORAMA ATLAS · 2026`。
- 观景台：标题「方寸交大」+ 微缩沙盘小标；地点「上海交通大学 · 闵行校区 · 微缩立体沙盘（非测绘）」；坐标 `31.027° N · 121.432° E`（取自影片海报）；`1 unit ≈ 100 m`；景数/自由视角提示。字体全部为系统苹方/宋体/等宽，无外链资源。
- 树荫/纸面/展台材质：保留 GLB 的 PBR + `KHR_materials_clearcoat`，由自建棚拍 IBL + 三盏灯照明（见 §4）。
- 默认不渲染时不重绘（仅 `needsRender` 时 render）；连续运动时采样 FPS，低于 24 fps 持续 > 2.8 s 自动把像素比降到 1× 并提示关树木。不做任何自动演示或自动旋转抢控制。
- 无障碍：按钮 `aria-pressed`/`aria-expanded`，帮助 `<dialog>` 可 Esc 关闭，焦点在输入/按钮/对话框内不抢键；`prefers-reduced-motion` 下 CSS 过渡几乎关闭。

### 9 个观景台机位（`presets.json`）

机位来自原 Blender 影片 `SJTU-Minhang-Campus/video/render_tour.py` 的镜头函数（Blender Z-up → Three Y-up：`(x,y,z) → (x,z,−y)`），
并取 `lens` 对应 36 mm 传感器、1440×900 画幅下的垂直 FOV；`p01` 为了避开左侧观景台并让题签/台座完整入画，沿相机右向做了平移并改用 33.2° FOV。

| # | 芯片 label | 来源镜头 | 取景 | FOV |
|---|---|---|---|---:|
| 01 | 方寸全景 · 展台与校园 | s01_panorama（重构图） | 整座胡桃木展台 + 象牙题签 + 校园全景 | 33.20° |
| 02 | 东大门 · 紫气东来 | s02_eastgate | 重檐青瓦东大门、金脊红墙、石狮与 01 牌 | 25.29° |
| 03 | 新图书馆 · 书山 | s03_library | 白色退台书山、红竖鳍、玻璃中庭塔与 02 牌 | 31.03° |
| 04 | 霍英东体育中心 | s04_sports | 白色充气膜穹顶、膜缝与 06 牌 | 26.81° |
| 05 | 思源湖 · 迸发的力量 | s06_lake | 湖心白帆雕塑、04 牌、『思源湖』水名与对岸包图 | 27.42° |
| 06 | 包玉刚图书馆 | s07_bao | 红砖退台图书馆、03 牌与思源湖 | 24.32° |
| 07 | 思源门 · 双拱 | s08_siyuan_gate | 双白拱、斜拉索、SJTU 徽章与『思源门』碑 | 29.98° |
| 08 | 南大门 · 凯旋门 | s09_south_gate | 石构凯旋门拱券、柱廊与『凯旋门』牌 | 26.55° |
| 09 | 东区大草坪 · 致远湖 | s10_commons | 俯瞰致远湖、栈道与环湖树阵 | 34.22° |

- 每个机位的相机位置与 FOV 均与 `presets.json` 完全相等（初始视图）；`target` 在加载后从相机沿原 `target` 方向对**非树木网格** raycast，取第一命中点作为 OrbitControls 的 pivot。pivot 始终在原中心射线上，所以初始构图不变，但拖动时绕的是画面中央的地标。
- 9/9 逐张 1440×900 截图目检对准（`qa/preset_alignment.json` 有逐项 verdict + 备注；截图在 `qa/presets/sjtu_pXX.png`）。

---

## 3. GLB 实测统计（读取器侧，不修改 GLB）

源文件：`SJTU-Minhang-Campus/3D_Viewer/models/SJTU_Minhang_Campus_Diorama.glb`，28,937,560 B，
sha256 `c976360d788dc118cf3d2fe7f6174ab426e67b33393e368e912baf4393238fc0`（与提供值一致，未改）；
`Khronos glTF Blender I/O v5.2.39`，`extensionsUsed: KHR_materials_clearcoat`，无贴图/动画。

| 指标 | 数值 |
|---|---:|
| glTF 节点 / mesh 定义 / 材质 / 图像 | 771 / 764 / 69 / 0 |
| 原生三角面（含 GN 实例） | **1,044,619** |
| `GN Instance` 节点 | 58 个 |
| 其中与父网格完全重复（按世界 bbox + 三角面数核对 58/58） | **58 个，427,552 三角面（40.93%）** |
| 读取器剔除重复后实际渲染三角面（静态+树木） | **617,065**（FL 帧统计 617,067，差 2 为展台线脚/统计口径） |
| 绘制调用（整景） | 993（未合并前约 1050） |
| 树木：5 个树冠网格 + 1 个树干网格 | 6 个合并网格，**124,108 三角面**（樱花粉 3,200 / 深林绿 29,040 / 银杏金 10,720 / 嫩叶绿 28,320 / 鼠尾草绿 41,440 / 树干 11,388） |
| 静态非树木三角面 | 492,957 |
| 原点阵 `摄影棚_无缝地面` | 隐藏（160×160 摄影棚平面），改用程序化接触阴影 |

### 关键发现：`GN Instance` 不是树，而是父网格的重复副本

- 打开 GLB 前按名称假设 58 个 `GN Instance` 是“微型树实例”。逐节点计算世界矩阵/包围盒后发现：**58 个实例全部挂在同位置同形状的父 mesh 下，世界 bbox 与父完全一致**（如 `东大门_上檐_吻兽`、`题签_主标题`、`图例_*`、`地标索引_*`、`思源门_七根斜拉索`、`体育馆_膜缝` 等）。它们是 Blender 几何节点求值后父对象与实例子对象各存了一份的重复几何。
- 查看器在 `prepareDiorama()` 中核对父/子三角面数一致后，从父节点移除这 58 个重复子网格：`native 1,044,619 → 617,065 tris`，**零视觉变化**，且直接省去 41% 的 GPU 顶点/片元负载。`qa_sjtu_standalone_result.json → stats` 记录了 `removedDupNodes=58 / removedDupTriangles=427552`。
- 树并非 `GN Instance`：它们已被原作者合并为 5 个树冠网格（按颜色）+ 1 个树干网格，共 124,108 三角面，不存在可再按 geometry+material 合桶的共享实例，因此**不需要也不存在`InstancedMesh` 合并**；保留为 6 个可整体显隐的开关对象。
- 另一处取舍：GLB 里的 `摄影棚_无缝地面`（160×160 的灰色棚拍地板，2 个三角面）隐藏，换成 46×34 的透明径向渐变接触阴影平面 + CSS 深色棚拍背景；其余 986 个非树网格全部原样渲染与 raycast。

---

## 4. 外观与材质处理（为什么不是“全黑/全白”）

- **只读取外观、不重写材质因子**：保留 69 个 PBR + clearcoat 材质；仅做极端值保护 `metalness ≤ 0.92`、`roughness ≥ 0.05`，不改 baseColor、不改 GLB。`KHR_materials_clearcoat` 由 GLTFLoader r170 转为 `MeshPhysicalMaterial` 的 clearcoat，清漆木座、黄铜、青瓦、水面的高光均由 IBL 提供。
- **棚拍 IBL（自建 PMREM）**：256×128 float 等距柱状环境：深炭灰房间 + 三块柔光箱（左上前暖主光、右侧大冷补光、背后琥珀条灯）+ 暖色地平线反弹。比直接套室内 RoomEnvironment 更贴近参考图的胡桃木/黄铜暖调，同时避免纯金属发黑。
- **实时灯组**：`HemisphereLight(暖天/深地 0.32)` + 暖主 `DirectionalLight 2.1`（左上 `-9,17,11`）+ 冷补 `0.34` + 琥珀侧逆 `0.26`；**不启用 shadow map / SSAO / 随机采样**，因此不会闪烁；ACESFilmic、exposure 0.88。CSS 只加一条温和总调 `saturate(1.15) contrast(1.07) brightness(0.99)`。
- 外观结论：**没有全黑、全白或标题缺失**——X 光检查 18 个截图确认：朱砂/青瓦东大门金脊清晰，新图书馆红白退台与玻璃塔鲜亮，包图红砖层次保留，思源湖蓝绿+白帆干净，展台题签「上海交通大学 · 闵行校区」与图例、索引、比例尺文字完整可读。相对 Blender 离线渲染，纸面更亮、阴影更软（实时无阴影贴图的必然取舍），已在 README 限制中注明。

---

## 5. 源码与重建

主程序位于 `3D_Viewer/app.js`。机位见 `presets.json`，模型见 `models/`，离线构建入口为 `make_standalone.py`。详见[项目首页](../README.md)。

## 6. QA 结果（全部通过）

环境：macOS arm64（Apple M5），Playwright-core 1.66.0，Chromium for Testing **159.0.8154.6** headless，启动参数 `--use-angle=metal --enable-webgl --ignore-gpu-blocklist --disable-gpu-sandbox`，1440×900 @ DPR 1。

```bash
cd SJTU-Minhang-Campus/3D_Viewer
python3 make_standalone.py         # 修改源码/预设后重建（当前产物已构建完毕）
node qa/qa_sjtu_standalone.js      # file:// 单文件全流程：43 步
node qa/qa_sjtu_local.js           # 本地 HTTP 版：25 步
python3 qa/qa_sjtu_analyze.py      # 像素指标 + 机位对齐表 + 合并报告 qa_sjtu_report.json / qa_report.json
```

| 套件 | 结果 | console.error | pageerror | warning | 失败请求 | 网络 |
|---|---|---:|---:|---:|---:|---|
| **file:// 单文件** `qa_sjtu_standalone.js` | **43 / 43 步通过** | 0 | 0 | 0 | 0 | 仅 1 个请求：HTML 文件本身；无网络、无外部资源 |
| **本地 HTTP 版** `qa_sjtu_local.js` | **25 / 25 步通过** | 0 | 0 | 0 | 0 | 仅本地 origin 的 9 个静态请求（html/css/app/three/addons/presets/GLB） |

覆盖内容：
- **单文件**：从 `file://` 启动并加载内嵌 GLB；base64 节点解码后移除；时长 ~4.7 s（QA 当次）；初始状态；统计断言（native 1,044,619 / 节点 771 / mesh 764 / mat 69 / 图片 0 / 去重 58 个 427,552 tris / 树木 6 网格 124,108 tris / 渲染 617,065）与帧三角面 617,067；canvas 1440×900 全屏；DOM 无文字溢出；标题/正文只含交大品牌与“微缩立体沙盘 · 非测绘”，无“山东大学/SDU/青岛/济南”字样。
- **9 个 preset 逐一点击**：活动芯片 + `presetId` + 相机位置与 FOV 精确等于 `presets.json` + orbit target 在原中心射线上（cos > 0.99999）；9 张截图。
- **交互**：左键拖动旋转（相机移动、target 不动、芯片清除、标题计数变「自由视角」）、滚轮上滚推近、Shift+左键平移、右键平移、「重置视角」按钮、`R` 重置、`Space` 自动旋转开（1 s 内移动 1.97 单位；按钮 aria-pressed=true + toast）与关（阻尼停稳漂移 < 0.08）、树木开关（渲染三角面 617,067 → 492,959，差 124,108；调用 993→987；label 显示/隐藏与 checkbox 同步；再点恢复）、双击聚焦（target 移动、距离拉近、进入自由视角）、性能浮层开合与读数、帮助对话框内容 + Esc 关闭。 
- **性能**：自动旋转期间采样到 44.7 fps（M5 Metal headless）；GPU 显示 `ANGLE (Apple, ANGLE Metal Renderer: Apple M5, Unspecified Version)`；无低帧率告警触发。
- **截图 17 张全部非黑且画面覆盖**：`qa_sjtu_panorama.png` 平均亮度 50.4/255（深色棚拍背景占比较多）、中心区亮度标准差 85.4、1,052 种量化颜色；东大门 128.6 / 63.0 / 1,896 色；图书馆 147.5 / 43.7 / 1,752 色；思源湖 125.4 / 48.6 / 1,776 色（详见 `qa/image_metrics.json`、`qa/qa_sjtu_report.json → image_metrics`）。
- **9/9 机位目检对准**（`preset_alignment.json`）：p01 整座展台+题签+校园完整位于观景台右侧；p02 东大门/01 牌；p03 新图书馆/02 牌；p04 膜穹顶/06 牌；p05 风帆/04 牌/思源湖水名/包图；p06 包图/03 牌；p07 双拱/思源门碑；p08 凯旋门；p09 致远湖。


### 已知限制

- 微缩沙盘为艺术化模型、非测绘：展台 30×20 单位、约 1:100，校区建筑高度/体量被概括为彩色体块，不能作真实尺寸或导航依据。
- GLB 无贴图，仅有 PBR 因子 + clearcoat；实时照明没有阴影贴图，因此比 Blender EEVEE 离线图更明亮、阴影更软，纸面/白膜偶有高光偏亮；这是查看器光照取舍而非模型错误。
- 未导出 Blender 灯光/相机与独立树的实例变换；58 个 GN 实例全部是重复网格，已安全剔除，没有可实例化的重复树；树木原生合并为 6 个网格。
- 双击聚焦为无 BVH 的朴素 raycast（约 50 万静态三角面），在忙碌环境点击有百毫秒级延迟，不影响拖动帧率。
- QA 仅覆盖 macOS arm64 headless Chromium 1440×900；移动端布局（≤820px）与触屏手势已实现但未做真机 Safari/Firefox 回归。
- 在开发机上同时运行的视频重渲负载较高，报告中的加载时长为当次环境读数（~4.6–4.7 s），不代表所有机器。

---

## 7. 来源与致谢

- **模型**：`SJTU_Minhang_Campus_Diorama.glb`（本项目 Blender 5.2 工程导出，Not modified）；源工程、说明见工作区 `SJTU-Minhang-Campus/README.md`，含 266 栋建筑底图、约 950 棵乔木、7 处手工地标与展台题签/图例/索引/比例尺。
- **机位**：`SJTU-Minhang-Campus/video/render_tour.py` 的 `s01…s10` 镜头函数（取景点由 Three 坐标换算并做静帧取景）；原始影片《方寸交大》/《穿行交大》属原作者。
- **字体**：仅使用系统宋体/苹方/等宽字体；无外部字体、图片或网络资源。
- **软件**：Three.js r170（MIT，许可随 `vendor/three/LICENSE` 附带）；esbuild 仅构建期使用。
- 本 viewer 为《方寸交大》微缩沙盘的离线观览衍生工具；模型、影片与原工程版权归原作者所有。
