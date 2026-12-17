# 后期合成脚本说明 · `post.py` / `post_utils.py`

上海交通大学闵行校区 · 校园立体沙盘 3D 漫游短片 — Final Post-Composite
（本目录只写入 `post.py`、`post_utils.py`、`post_preview/`、`post_contact.jpg`、`post_notes.md`；未改动 `graphics_frames/`、`renders/`、`preview/`、`audio/`、`source/` 或其他任何目录。）

---

## 1. 交付文件（绝对路径）

| 文件 | 说明 |
|---|---|
| `SJTU-Minhang-Campus/video/motion/post.py` | 主程序：CLI、预检、合成管线、多进程、断点续跑、contact sheet、check |
| `SJTU-Minhang-Campus/video/motion/post_utils.py` | 辅助模块：分镜/字幕表、字体、HUD 边条、字幕层、scrim、调色 LUT/bloom/vignette、grain、占位帧 |
| `SJTU-Minhang-Campus/video/motion/post_preview/` | 测试样帧：45 张 `preview_*.jpg`（mock）+ 32 张 `render_*.jpg`（真实输入 `--render --frames`） |
| `SJTU-Minhang-Campus/video/motion/post_contact.jpg` | 4×4 总览（1920×1382；14 格 3D 成片帧 + 2 格原样读取的 `graphics_frames` 片头/片尾，现由 `composed/` 成片帧生成；可用 `python3 post.py --contact` 重建） |
| `SJTU-Minhang-Campus/video/motion/post_notes.md` | 本文件 |

最终输出目录（脚本创建）：`SJTU-Minhang-Campus/video/composed/{frame:05d}.jpg`
规格：**1920×1080，JPEG q95，4:4:4（`subsampling=0`），24 fps，1410 帧 = 58.75 s**。

> 交付时状态（2026-12-16 12:58 `--check`）：3D renders **1200/1200**、graphics **210/210**、fonts OK、**composed 1410/1410** → `READY`（exit 0）。主 agent 已在本脚本就绪后运行 `--render` 产出全部 1410 帧（12:52:19–12:52:41）；再次执行 `python3 post.py --render` 实测 0.09 s 跳过全部 1410 帧（exit 0）。本说明 4.2/5 节保留了完整测试记录。

---

## 2. 运行命令

```bash
cd SJTU-Minhang-Campus/video/motion

# 最终全量输出（推荐；默认 4 workers）：1410 帧 -> ../composed/xxxxx.jpg
python3 post.py --render
# 机器空闲时想更快可用 6 workers（最多 8）；也可显式 --force 覆盖重渲
python3 post.py --render --workers 6
python3 post.py --render --workers 4 --force

# 运行前自检（输入/字体/已合成帧统计；全部就绪时 exit 0，否则 exit 1）
python3 post.py --check

# mock 预览（读取 ../preview/{shot}_{0|1|2}.jpg 放大，不依赖 renders/）
python3 post.py --preview                    # 45 个预设代表帧 -> post_preview/preview_xxxxx_<shot>.jpg
python3 post.py --preview 405,510,870        # 指定帧（逗号/区间：405,456,510-512；all；reps）
python3 post.py --frames 405,510,870         # 等价于 --preview 405,510,870
python3 post.py --preview all --out-dir /tmp/sjtu_mock   # 全部 1410 帧 mock 压力测试（不污染交付目录）

# 用真实 renders 只合成若干帧到 post_preview/render_xxxxx_<shot>.jpg（验证用）
python3 post.py --render --frames 405,510,870
# 已全量渲染后若只想补指定帧到 composed（规范纯数字命名）：
python3 post.py --render --frames 510,870,1300 --out-dir ../composed --workers 4

# 重建总览（优先用 composed 成片帧 -> post_preview/render_* -> post_preview/preview_*）
python3 post.py --contact
```

常用参数：

| 参数 | 说明 |
|---|---|
| `--render` | 最终模式：读取 `../renders/xxxxx.png`（120–1319）与 `graphics_frames/xxxxx.png`（0–119、1320–1409） |
| `--preview [FRAMES]` | mock 模式：从 `../preview/` 960×480 图 LANCZOS 放大到 1920×960；不带帧号时为 45 个预设代表帧。片头/片尾若 `graphics_frames` 已存在则直接用真实帧，缺失才生成内存占位（不写入 graphics_frames） |
| `--frames FRAMES` | 帧选择器，支持 `405,510,870`、`120-180,300`、`all`、`reps`。单独使用等价于 `--preview FRAMES`；与 `--render` 同用时为真实输入子集，默认输出到 `post_preview/render_*.jpg` |
| `--out-dir DIR` | 覆盖输出目录（文件名变为可预测的 `xxxxx.jpg`） |
| `--workers N` | 进程数，默认 **4**，上限 8；`1` 为单进程（调试用） |
| `--force` | 覆盖已存在输出；默认存在即跳过（断点续跑） |
| `--strict` | `--render` 下发现任一输入缺帧时，不做任何工作直接退出 2 |
| `--check` / `--contact` | 自检 / 生成总览 |

写入采用 **同目录临时文件 + `os.replace` 原子替换**；输出存在且 > 4 KB 即跳过，所以中途打断后重跑会自动续跑、不会留下半张图；只有 `--force` 才重写。
退出码：`0` 成功；`1` 个别帧合成报错（打印 traceback 末行与帧号）或 `--contact` 缺样帧；`2` 参数/字体/输入缺失（非 strict 时仍会合成可合成帧，最后返回 2 并打印缺失区间）；`--check` 就绪 0 / 未就绪 1。

---

## 3. 设计说明

### 3.1 画幅与常驻 HUD

- 画布 1920×1080。3D 为原生 1920×960 2:1，放在 **y=60..1019**；上边条 0..59、下边条 1020..1079，各 60 px。
- 边条不是纯黑：极轻的墨绿/深棕纵向渐变（顶 `#040A0C→#0B1918`，底 `#0B1716→#03090B`），叠加暖左冷右约 ±1.2 色阶漂移与静态细颗粒（σ≈0.9）；在 y=59 与 y=1020 各有一条 **1px 暖金细线**（#D8B36C 42% 混入）。
- 画面四角内侧有 22 px 的 1.3px 暖金取景角标（约 31% 不透明度，x=30、距画幅上下 16 px），不挡主体。
- HUD（全部用 PIL `ImageFont` 渲染，静态缓存）：
  - 上边条左：小金色菱形标记 + `A FILM INSIDE THE MODEL`（Avenir Next Medium 13，字距 3.0，暖金，~92%）。
  - 上边条右：`SJTU / 3D CAMPUS TOUR`（Avenir Next Regular 12，字距 2.6，暖灰，64%）。
  - 下边条左：`方寸交大`（Songti SC Black 26，字距 2，暖奶油→浅金渐变）+ 细竖线（2×16 px，#D8B36C）+ `A CAMPUS IN MINIATURE`（Avenir Next Medium 12，字距 3.1，#E0C087 92%）。
  - 下边条右：`31.027°N    121.432°E    ·    SHANGHAI`（Avenir Next Medium 12，字距 2.2，暖灰金 72%）。
- 没有额外叠在 3D 画面上的常驻角标/进度条；镜头编号与信息全部在字幕系统内，保持画面干净。

### 3.2 电影调色（克制但可见）

全部在 1920×960 3D 帧上、用 numpy/PIL 的 C 级向量化操作：

1. **S 形对比曲线**：`x' = x + 0.16·(x−0.5)·(1−(2x−1)²)`，端点不变，预生成 3×256 LUT，经 `Image.point(768-LUT)` 一次完成。
2. **轻微暖高光 / 青墨阴影分调 + 白平衡**（并入通道 LUT）：高光 R+0.028/G+0.012/B−0.012，暗部 R−0.008/G+0.004/B+0.014；整体 R×1.012、B×0.985。
3. **饱和度 ×1.10**（灰阶混合，C 级）：让陶土红/木色更润、青蓝水与墨绿更通透；测试图中无溢出失真。
4. **极淡高光 bloom**：取亮度 >0.62 的软阈值（0.62→0.82，γ=1.3）乘回画面 → 1/4 分辨率（480×240）高斯模糊 σ≈5.5（等效全幅 ~22px）→ 双线性放大 → screen 混合 35%。只作用在亮部，让奶油白台面/白拱/穹顶有柔光，不糊模型。
5. **轻微 vignette**：椭圆半径 `r`，`1 − 0.15·r^2.3`（中心 1，四角约 0.85）。
6. **细颗粒**：12 张固定种子（20261216）高斯噪声 tile（σ=1.8，8-bit 单位），按 `frame % 12` 每帧变化；作为 int16 加在调色后的 3D 画面上（边条自身另有静态细颗粒）。量级很轻，JPEG q95 下不伤文字/压缩。
7. 3D 的 1/4 分辨率 bloom 与 LUT 调色使单帧调色耗时约 0.1–0.2 s（CPU 负载高时有波动）。

片头帧（0–119）与片尾帧（1320–1409）**不做任何调色/HUD/颗粒/裁切**：校验 1920×1080 PNG 后原样转存 JPEG q95 4:4:4，保留 motion-graphics 的排版与设计（实测与源 PNG 平均绝对差 <0.7 色阶，仅 JPEG 量化）。

### 3.3 逐镜头字幕（内容与时间轴）

字体：Songti.ttc index 0 (Black)、Hiragino Sans GB.ttc index 0 (W3) / index 2 (W6)、Avenir Next.ttc index 2 (Demi) / 5 (Medium) / 7 (Regular)。全部由 `PIL.ImageFont.truetype` 加载；缺字体启动即报错并列出路径。

统一样式（bottom-left / top-left；除 S4/S11 外 title 68px，tracking 1.6）：
- 顶部 **金色小标**：7×7 菱形 + 1px 渐细金线（#D8B36C）。
- **Kicker**：Avenir Next Demi 23px（中文词 Hiragino W6 20px）× 字距 3.0；金色渐变 `#EECF94 → #D6AE66`。
- **主标题**：Songti SC Black 68px（S4 为 64px / tracking 1.4；S11 为 80px / tracking 2.6）；暖白渐变 `#FFF7E8 → #EFDCBE`，字距均加宽。
- **副文**：Hiragino Sans GB W3 25px（ASCII/数字用 Avenir Next Regular 24px；S4 24px）+ 字距 0.45；暖白渐变 `#F7EFDF → #E8DCC7`，96% 不透明。
- **柔影**：对所有字形整体做 8.0px 高斯模糊（56%，向下 3px）+ 1.8px 紧影（40%，向下 1px），深墨 `#040B0D`，上限 82%。
- **入场/退场**：每个镜头开始后 `in_delay` 帧起淡入（smoothstep）+ 上滑 `slide_in` px（ease-out-cubic）；结束前 `out_margin` 帧完全消失（淡出窗口前还有 `slide_out` 约 5–6px 上移）。scrim 与字幕同一透明度包络，随字幕一起淡入淡出。
- **scrim**：深墨绿 `rgb(4,13,15)`。
  - `bottom_left`（S2/S3/S5–S10）：底部纵向渐变（画面下方 45.5% 起，指数 1.12，最大 88%）× 左重右轻水平权重（0.60→1.0）；按需求区域裁切只算非零区。
  - `top_left`（S1/S4）：左上角/上缘半透明渐变 `0.70·ax^1.35·ay^1.2`，落在 S1 灰棚拍背景 / S4 浅色台面留白处。
  - `center`（S11）：从画面 49% 高度到底部的渐变（指数 1.08，最大 90%）并向中心汇聚（0.80→1.0 权重）。

分镜表（时间码为全局帧；`淡入` = 从该帧开始上滑淡入，首帧即可见；`淡出窗口` = 该段末帧后 `out_margin` 帧保持干净；转场窗口 ±2 帧内无字幕，不会跨镜头叠加）：

| 镜头 | 帧范围 | 版式 | 淡入 | 淡出窗口 | 全净帧（无字幕） | Kicker / 标题 / 副文 |
|---|---|---|---|---|---|---|
| `s01_panorama` | 120–299 | top_left | 134–151（delay 14, 18f） | 272–291（20f） | 292–299 | `PROLOGUE  ·  全景` / **一座可以走进去的校园** / 266 栋真实建筑底图 · 7 处手工地标 · 约 950 棵乔木 |
| `s02_eastgate` | 300–404 | bottom_left | 310–325（10f, 16f） | 383–396（14f） | 397–404 | `01  ·  THE EAST GATE` / **东大门 · 紫气东来** / 重檐青瓦、朱墙金脊与一对石狮——按华山路老校门风骨再创作 |
| `s03_library` | 405–509 | bottom_left | 415–430 | 488–501 | 502–509 | `02  ·  THE NEW LIBRARY` / **新图书馆** / 玻璃中庭塔与层层退台的白色「书山」，从真实建筑底图中生长而出 |
| `s04_sports` | 510–584 | top_left | 516–525（delay 6, 10f） | 571–579（9f） | 580–584 | `06  ·  SPORTS CENTRE` / **霍英东体育中心** / 鼓起的充气膜穹顶像一只舒芙蕾，两枚白色体量在此轻盈相拥 |
| `s05_dorms` | 585–674 | bottom_left | 595–610 | 653–666 | 667–674 | `LIFE ON CAMPUS  ·  学生生活` / **暖黄屋顶的宿舍区** / 蜂蜜色墙面与陶土红屋顶成排铺开，盛放校园日常 |
| `s06_lake` | 675–779 | bottom_left | 685–700 | 758–771 | 772–779 | `04  ·  SIYUAN LAKE` / **思源湖 · 迸发的力量** / 樱花环湖、三片白帆自水面鼓起，倒映着包玉刚图书馆的红砖退台 |
| `s07_bao` | 780–869 | bottom_left | 790–805 | 848–861 | 862–869 | `03  ·  BAO YUGANG LIBRARY` / **包玉刚图书馆** / 红砖逐级收分，象牙色层间白线像书页，在湖畔堆叠成山 |
| `s08_siyuan_gate` | 870–959 | bottom_left | 880–895 | 938–951 | 952–959 | `05  ·  SIYUAN GATE` / **思源门** / 两道白色弧拱与七根斜拉索，在西南校门写下一个东方的「人」字 |
| `s09_south_gate` | 960–1049 | bottom_left | 970–985 | 1028–1041 | 1042–1049 | `07  ·  SOUTH GATE · ARC DE TRIOMPHE` / **南大门 · 凯旋门** / 石拱、柱廊与「交通大学」匾额，庄重收束东区中轴线 |
| `s10_commons` | 1050–1169 | bottom_left | 1060–1075 | 1148–1161 | 1162–1169 | `THE CENTRAL COMMONS` / **大草坪与致远湖** / 从高空俯瞰，湖水、环形草坪与林荫步道，拼成校园的绿色心脏 |
| `s11_finale` | 1170–1319 | center | **1200**–1221（delay 30 帧=1.25s，22f） | 1300–1315（16f） | 1170–1199 与 1316–1319（结尾接片尾卡直接切） | `A CAMPUS IN MINIATURE`（字距 4.2） / **方寸之间，看见交大**（80px） / 266 栋建筑底图 · 7 处手工地标 · 1 座可以漫游的校园 |

说明：所有「首尾时间」均由 `post_utils.SHOTS` 的 `start/end/in_delay/in_dur/out_dur/out_margin` 驱动；`presence_at()`/`slide_at()` 是唯一实现，测试样帧覆盖了淡入中、全显、淡出中、全净四类时刻。草稿中曾写 S3 淡出到 502 帧、S1 干净到 292 帧等，均以代码为准（上表已核对）。

### 3.4 镜头转场

- 切点（96BPM 重拍）：`300, 405, 510, 585, 675, 780, 870, 960, 1050, 1170`（10 处相邻 3D 镜头之间）。
- 每个切点前后共 **5 帧**（`[cut−2, cut+2]`，约 0.208 s）做 **soft dissolve + 暖金闪光**：
  - 进度 `p ∈ {1/6, 2/6, 3/6, 4/6, 5/6}`；入镜头权重 `w = smoothstep(p)` ≈ `{7.4%, 25.9%, 50.0%, 74.1%, 92.6%}`（`Image.blend` 两路已调色 plate）。
  - 两路素材来自相邻镜头的边界帧：切前帧用「前镜头当前帧 + 后镜头首帧」，切后帧用「前镜头末帧 + 后镜头当前帧」，在各自镜头范围内 clamp（不读取范围外帧）。
  - 暖金闪光：亮度 `sin(πp)^1.4`（切点帧峰值）叠加中心径向光晕 + 一道极淡水平镜头拉丝，暖白金色 `(1.00, 0.91, 0.76)`，`FLASH_STRENGTH = 0.19`，以 screen 公式 `out += glow·amp·(1−out)` 加在 2:1 plate 内、HUD 边条之下。
  - 转场窗口内两镜头字幕都已结束/尚未开始（最小余量 4 帧），因此无字幕叠影。
- 由于相邻镜头是不同机位，切点帧会短暂出现两场景叠影（5 帧=0.2s，随后切后第 3 帧已 100% 新镜头）。若主 agent 看完成片觉得想更利落，可调 `post.py` 的 `FLASH_STRENGTH` 或 `post_utils` 的 `TRANSITION_HALF`/窗口权重（一处集中修改，不动其他逻辑）；当前按「短促 dissolve + 闪光」交付。
- 片头→S1（119→120）与 S11→END（1319→1320）**不做转场**：直接切，graphics 帧自带首尾设计；如后续想加轻微闪白前 2–3 帧可在 `compose_plate` 的 S1 起始分支加，目前未加。

---

## 4. 测试记录

### 4.1 文件与数量

- **45 张 mock 预览**（`post_preview/preview_{frame:05d}_{shot}.jpg`，1920×1080 JPEG q95 4:4:4）：
  - S01 全景：140（淡入中）, 190, 281（淡出中）
  - S02 东大门：318, 350, 390
  - S03 新图书馆：422, 456, 495
  - S04 体育中心：520, 548, 575
  - S05 宿舍：600, 630, 660
  - S06 思源湖：690, 724, 765
  - S07 包图：797, 824, 856
  - S08 思源门：887, 914, 946
  - S09 南大门：977, 1004, 1036
  - S10 大草坪：1068, 1104, 1155
  - S11 终章：1192（干净）, 1240（全显）, 1308（淡出中）
  - 10 个切点帧：300, 405, 510, 585, 675, 780, 870, 960, 1050, 1170
  - 片头 60、片尾 1360：graphics_frames 交付后已用真实 graphics 帧重新生成（此前为内存 placeholder，现已不在样帧中）。
- **32 张真实渲染样帧**（`post_preview/render_{frame:05d}_{shot}.jpg`，由 `--render --frames` 从真实 1920×960 renders 生成）：
  `190, 300, 350, 390, 405, 456, 495, 510, 520, 548, 575, 585, 630, 660, 675, 724, 765, 780, 824, 856, 870, 914, 946, 960, 977, 1004, 1036, 1104, 1155, 1192, 1240, 1308`
  → 覆盖全部 11 个分镜及多数切点；其中 S03 的 405/456/510 在重渲后已 `--force` 刷新为最新渲染帧。S09/S10/S11 的标题/全景真实样张已检视（见 `render_01192_s11_finale.jpg` 干净揭示、`render_01240_s11_finale.jpg` 终章标题、`render_01004_s09_south_gate.jpg`、`render_01104_s10_commons.jpg`）。
- **`post_contact.jpg`**：1920×1382，4×4 共 16 格。按 `composed/` → `post_preview/render_*` → `post_preview/preview_*` 优先级取图。主 agent 全量 `--render` 完成后已重建：16 格全部取自 `composed/` 最终成片（14 格 3D 标 `REAL`，2 格片头/片尾标 `GFX`）；此前版本为 14 格真实 `--render` 样张 + 2 格原样 `graphics_frames`，两者画面一致（见下方逐字节校验）。
- 边界帧测试：`--render --frames 0,119,120,1320,1409,1170` 全部 1920×1080；0/119/1320/1409 与源 `graphics_frames` PNG 平均绝对差 0.42–0.67 色阶（仅 JPEG q95 量化）。
- **全量成片校验**（主 agent 运行 `--render` 后）：`composed/` 共 **1410** 张 `00000.jpg–01409.jpg`，无缺失；平均 ~606 KB/帧（最小 55 KB 的深色片头过渡帧，最大 804 KB），合计约 835 MB；抽查 54 个跨片头/片尾/切点/各镜头帧全部 1920×1080 JPEG；`composed/01240.jpg`、`composed/00456.jpg`、`composed/00060.jpg` 与我们的 `render_01240`、`render_00456`、`preview_00060`（真实 graphics）**MD5 完全相同**，说明成片确由本脚本确定性生成。

### 4.2 功能/可靠性测试

- `python3 post.py --check`：输入全量就绪后输出 `3D renders 1200/1200`、`graphics 210/210`、`fonts OK`、`READY for --render`，exit 0。
- 缺帧报错：渲染未齐时运行 `--render`，脚本以 `[MISSING] render frames (N): a–b -> renders` 列出缺失区间（并说明影响帧数），只处理可合成帧，最终 exit 2；`--strict` 经隔离路径复测会先中止（exit 2、无输出）；混合 `60(缺失),190(可合成)` 时仅写出 `00190.jpg` 并 exit 2。
- 断点续跑：同一目标连续运行两次，第二次输出 `skipping 1 frame(s) already present`（pre-skipped=1，0.0s）；`--force` 才会重写；原子写入避免半成品。
- 单进程/多进程：`--workers 1` 用于调试，4/3/2 workers 均实测通过；`fork` 上下文在父进程建好资源（文字层、scrim、LUT、grain、HUD、preview cache）后由子进程 COW 共享，避免重复初始化。
- 从任意当前目录运行（如 `cd /tmp` 后绝对路径调用 `post.py --check`）路径解析正常。
- 字体/中文：抽查了 Songti Black、Hiragino W3/W6 的「——」「「」」「·」「，」「学报/紫气东来/霍英东/穹顶/舒芙蕾/盘」等字形及数字混排，渲染均正常、无豆腐块；全角标点与 ASCII 混排按字符选字（拉丁用 Avenir，CJK 用 Hiragino），baseline 对齐。
- 性能：Blender 并发渲染导致系统 load≈17 时，17 张真实帧含初始化约 8.6 s（初始化 2–5 s，按 3–4 fps 处理）；系统空闲时 12 张真实帧总耗时 0.7 s（约 17 fps 短时吞吐）。预计全量 1410 帧在 4–6 workers 下约 1.5–4 分钟（视机器负载）；`--workers 6` 可在主渲染结束后进一步缩短。
- 单帧输出 ~0.52–0.82 MB（q95 4:4:4）；1410 帧约 0.9–1.1 GB，位于 `../composed/`。

---

## 5. 给主 agent 的接入提示 / 已知事项

1. **全量入口**（主 agent 已经执行并产出 1410 帧；此命令可安全重跑，已存在帧自动跳过）：
   ```bash
   cd .../SJTU-Minhang-Campus/video/motion && python3 post.py --render --workers 4
   ```
   确认日志 `errors=0` 且 `find ../composed -name '*.jpg' | wc -l` = 1410（当前实测 1410/1410，`--check` 全绿）。如需重建总览，运行 `python3 post.py --contact`（已重建完毕）。
2. 音频与 ffmpeg 拼接由主 agent 负责；本脚本只输出 `composed/{frame:05d}.jpg`（连续编号 00000–01409）。按 24 fps 读取即可得到 58.75 s。音轨 96BPM 重拍已对齐 120/300/405/510/585/675/780/870/960/1050/1170/1320，字幕淡入与转场窗口均围绕这些切点。
3. `graphics_frames` 与 `renders` 的路径是相对脚本所在目录解析的：`motion/graphics_frames/{frame:05d}.png`、`video/renders/{frame:05d}.png`。请保持 `post.py`、`post_utils.py` 位于 `video/motion/`。
4. 片头/片尾在 `--render` 中为**原样转存**（不叠加边条 HUD、不调色），因此成片 0–119 与 1320–1409 的画面与 motion-graphics 帧一致（仅 JPEG 压缩）；转场不插在 119→120 和 1319→1320。
5. 转场为 5 帧短 dissolve+暖金闪光（见 3.4）：若审片希望彻底无叠影可改实现为 flash cut，但当前效果已由 lead 审核通过，未再改动。
6. 本轮只写了自己在 `video/motion/` 下的文件；未动 `make_graphics.py`、`graphics_frames/`、`graphics_notes.md`、`review/`、`renders/`、`preview/`、`audio/`、`source/`、项目根目录及 `composed/`（`composed/` 留给主 agent 全量生成）。
