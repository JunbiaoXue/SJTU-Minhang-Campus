# 方寸交大 · 上海交通大学闵行校区

**A Campus in Miniature · Shanghai Jiao Tong University, Minhang**

[**在线体验 · Explore in 3D**](https://junbiaoxue.github.io/SJTU-Minhang-Campus/)　·　[离线版 · Offline HTML (39 MB)](https://github.com/JunbiaoXue/SJTU-Minhang-Campus/releases/download/v1.0.0/SJTU_Minhang_Campus_3D_Viewer.html)　·　[影片与下载 · Releases](https://github.com/JunbiaoXue/SJTU-Minhang-Campus/releases/tag/v1.0.0)　·　[English](#english)

[![方寸交大 · 上海交通大学闵行校区](SJTU_Minhang_Campus_Tour_Poster.jpg)](https://junbiaoxue.github.io/SJTU-Minhang-Campus/)

把闵行校区放在胡桃木展台上，从东大门的重檐望向新图书馆，再转到思源湖畔。**9 个观景台**带你看全景和建筑细节。模型以 266 栋建筑底图为基础，另有 7 处精细建模的地标。

支持 WebGL 2 的桌面浏览器即可打开。左键拖动旋转，右键平移，滚轮缩放，双击聚焦。按 **R** 回到全景，**空格** 开关自动旋转。 如果画面卡顿，可关闭树木。

| 东大门 / East Gate | 思源湖 / Siyuan Lake |
|:---:|:---:|
| ![东大门 / East Gate](3D_Viewer/qa/qa_sjtu_eastgate.png) | ![思源湖 / Siyuan Lake](3D_Viewer/qa/qa_sjtu_lake.png) |

## 影片 · Films

| 1080p MP4 | 时长 / Duration | 制作 / Making of |
|---|---:|---|
| [方寸交大 · A Campus in Miniature](https://github.com/JunbiaoXue/SJTU-Minhang-Campus/releases/download/v1.0.0/SJTU_Minhang_Campus_Tour_1080p.mp4) | 58.75 s | [分镜与配乐](video/README.md) |
| [穿行交大 · FPV Flight](https://github.com/JunbiaoXue/SJTU-Minhang-Campus/releases/download/v1.0.0/SJTU_Minhang_Campus_FPV_1080p.mp4) | 22.5 s | [制作说明](video/fpv/README.md) |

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

独立创作，上海交通大学非官方项目。建筑外观和高度含艺术化处理，不可用于导航或测绘。

Unofficial artistic reconstruction. Original code [MIT](LICENSE) · Original models, films, music, images and documentation [CC BY 4.0](LICENSES/CC-BY-4.0.txt) by [JunbiaoXue](https://github.com/JunbiaoXue/SJTU-Minhang-Campus) · Map data [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright), [ODbL 1.0](LICENSES/ODbL-1.0-NOTICE.txt) · [Three.js MIT](3D_Viewer/vendor/three/LICENSE).

**同系列 · Also explore**　[山海之间 · Shandong University](https://github.com/JunbiaoXue/SDU-Campuses)
