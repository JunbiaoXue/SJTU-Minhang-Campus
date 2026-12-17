# 方寸交大 · 上海交通大学闵行校区

**A Campus in Miniature · Shanghai Jiao Tong University, Minhang**

[**在线体验 · Explore in 3D**](https://junbiaoxue.github.io/SJTU-Minhang-Campus/)　·　[离线版 · Offline HTML (39 MB)](https://github.com/JunbiaoXue/SJTU-Minhang-Campus/releases/download/v1.0.0/SJTU_Minhang_Campus_3D_Viewer.html)　·　[影片与下载 · Releases](https://github.com/JunbiaoXue/SJTU-Minhang-Campus/releases/tag/v1.0.0)　·　[English](#english)

[![方寸交大 · 胡桃木展台上的闵行校区](docs/gallery/minhang.jpg)](https://junbiaoxue.github.io/SJTU-Minhang-Campus/)

把闵行校区放上胡桃木展台。点击全景图，选一个观景台，从东大门飞到思源湖。**9 个机位**可以自由旋转、推近，细看屋脊、雕塑和湖边的树。

| 东大门 · East Gate | 思源湖 · Siyuan Lake |
|:---:|:---:|
| [![东大门的重檐和石狮](docs/gallery/east-gate.jpg)](docs/gallery/east-gate.jpg) | [![思源湖与湖心雕塑](docs/gallery/siyuan-lake.jpg)](docs/gallery/siyuan-lake.jpg) |
| 包玉刚图书馆 · Bao Yugang Library | 思源门 · Siyuan Gate |
| [![包玉刚图书馆的层叠立面](docs/gallery/library.jpg)](docs/gallery/library.jpg) | [![跨过校道的思源门双拱](docs/gallery/siyuan-gate.jpg)](docs/gallery/siyuan-gate.jpg) |

<details>
<summary>查看 3D 界面与操作方式 · Viewer and controls</summary>

| 沙盘全景 · Overview | 新图书馆 · New Library |
|:---:|:---:|
| [![可交互的闵行校园全景](3D_Viewer/qa/qa_sjtu_panorama.png)](3D_Viewer/qa/qa_sjtu_panorama.png) | [![新图书馆机位](3D_Viewer/qa/qa_sjtu_library.png)](3D_Viewer/qa/qa_sjtu_library.png) |

用支持 WebGL 2 的浏览器打开。左键拖动旋转，右键平移，滚轮缩放，双击聚焦。按 **R** 回到全景，**空格** 开关自动旋转。画面卡顿时可以隐藏树木。

[查看沙盘俯视图](render_top_plan.png) · [查看 FPV 飞行路线](video/fpv/fpv_routes_map.jpg)

</details>

## 校园短片 · Films in 1080p

| 方寸交大 · A Campus in Miniature | 穿行交大 · FPV Flight |
|:---:|:---:|
| [![方寸交大 · A Campus in Miniature](docs/gallery/film-1.jpg)](https://github.com/JunbiaoXue/SJTU-Minhang-Campus/releases/download/v1.0.0/SJTU_Minhang_Campus_Tour_1080p.mp4) | [![穿行交大 · FPV Flight](docs/gallery/film-2.jpg)](https://github.com/JunbiaoXue/SJTU-Minhang-Campus/releases/download/v1.0.0/SJTU_Minhang_Campus_FPV_1080p.mp4) |
| [下载 MP4 · 58.75 s](https://github.com/JunbiaoXue/SJTU-Minhang-Campus/releases/download/v1.0.0/SJTU_Minhang_Campus_Tour_1080p.mp4)　[制作笔记](video/README.md) | [下载 MP4 · 22.5 s](https://github.com/JunbiaoXue/SJTU-Minhang-Campus/releases/download/v1.0.0/SJTU_Minhang_Campus_FPV_1080p.mp4)　[制作笔记](video/fpv/README.md) |

## 模型与源码 · Models and source

| 校区 / Campus | 编辑 / Edit | Web / glTF | 机位 / Views |
|---|---|---|---:|
| [闵行 · Minhang](source/) | [Blender](SJTU_Minhang_Campus.blend) | [GLB](3D_Viewer/models/SJTU_Minhang_Campus_Diorama.glb) | 9 |

**重建底图**　已有 JSON 可直接用于建模。若要从 OSM 快照重新处理数据，请先安装 [Python 依赖](source/requirements.txt)，然后依次运行 `source/preprocess_campus.py`、`source/generate_foliage.py`、`source/make_flat_layers.py`。中间文件 `model_data.pkl` 由第一步在本地生成。

[项目制作笔记](MAKING_OF.md) · [查看器实现与机位](3D_Viewer/README.md) · [版本与文件校验](RELEASES.md) · [许可与数据来源](OPEN_SOURCE_NOTES.md)

## English

Explore a walnut-mounted architectural model of SJTU Minhang. Nine viewpoints take you from the East Gate to the New Library and Siyuan Lake. The scene combines 266 building footprints with seven individually modeled landmarks. One scene unit represents roughly 100 metres.

[Open the web viewer](https://junbiaoxue.github.io/SJTU-Minhang-Campus/) or download the [self-contained HTML](https://github.com/JunbiaoXue/SJTU-Minhang-Campus/releases/download/v1.0.0/SJTU_Minhang_Campus_3D_Viewer.html) and open it locally. Use a WebGL 2 browser. Drag to orbit, right-drag to pan, scroll to zoom and double-click to focus. **R** resets the view. **Space** toggles rotation. Hide trees for better performance.

The repository includes the scenes, GLBs, Python scripts and film production files. The offline viewer and both finished films are [release downloads](https://github.com/JunbiaoXue/SJTU-Minhang-Campus/releases/tag/v1.0.0). The published Blender files use mesh lettering. Rebuilding the original typography requires locally installed fonts.

## 本地开发 · Local development

从仓库根目录启动，浏览器访问 [localhost:8765](http://127.0.0.1:8765/)。Run from the repository root. The web viewer needs no npm packages.

```sh
git clone https://github.com/JunbiaoXue/SJTU-Minhang-Campus.git
cd SJTU-Minhang-Campus
python3 -m http.server 8765 --bind 127.0.0.1 --directory 3D_Viewer
```

可选，重新生成单文件离线版。Optional offline build from the repository root.

```sh
npm install --no-save esbuild@0.28.2
python3 3D_Viewer/make_standalone.py
```

## 许可 · Licensing

本项目为独立创作，与上海交通大学无官方关联。建筑外观和高度含艺术化处理，不可用于导航或测绘。

Unofficial artistic reconstruction. Original code [MIT](LICENSE) · Original models, films, music, images and documentation [CC BY 4.0](LICENSES/CC-BY-4.0.txt) by [JunbiaoXue](https://github.com/JunbiaoXue/SJTU-Minhang-Campus) · Map data [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright), [ODbL 1.0](LICENSES/ODbL-1.0-NOTICE.txt) · [Three.js MIT](3D_Viewer/vendor/three/LICENSE).

**同系列 · Also explore**　[山海之间 · Shandong University](https://github.com/JunbiaoXue/SDU-Campuses)
