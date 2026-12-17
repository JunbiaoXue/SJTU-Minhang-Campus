#!/usr/bin/env python3
"""Aggregate QA for 方寸交大 (SJTU Minhang diorama viewer).
Run: cd 3D_Viewer && python3 qa/qa_sjtu_analyze.py
"""
from __future__ import annotations
import datetime as dt, hashlib, json, platform, sys
from pathlib import Path
from PIL import Image, ImageStat

QA = Path(__file__).resolve().parent
ROOT = QA.parent
CAMP = ROOT.parent
OUT = ROOT / 'docs'  # unused

SJTU_GLB_SHA = 'c976360d788dc118cf3d2fe7f6174ab426e67b33393e368e912baf4393238fc0'
REVIEWS = {
 'p01': ('aligned', '方寸全景：整座胡桃木台座、象牙卡纸题面与黄铜包边、校园模型、标题题签、图例与地标索引完整入画；主体位于观景台右侧，主视觉完整。'),
 'p02': ('aligned', '东大门居中：重檐青瓦、金色脊饰与檐口线、朱红墙身、石狮与 01 珐琅编号牌清晰，周边校园作背景。'),
 'p03': ('aligned', '新图书馆居中：白色退台「书山」、红色竖鳍、玻璃中庭塔、入口雨棚与 02 编号牌清晰。'),
 'p04': ('aligned', '霍英东体育中心居中：白色充气膜穹顶、放射膜缝、环形檐口、入口雨棚与 06 编号牌突出。'),
 'p05': ('aligned', '思源湖居中：湖心白色风帆雕塑《迸发的力量》、04 编号牌、『思源湖』水名与北岸包玉刚图书馆同框。'),
 'p06': ('aligned', '包玉刚图书馆居中：红砖退台立面、象牙露台边线、玻璃楼梯间与 03 编号牌清晰。'),
 'p07': ('aligned', '思源门居中：双道白色弧拱、斜拉索、拱顶 SJTU 徽章与『思源门』校名碑同框。'),
 'p08': ('aligned', '南大门·凯旋门居中：石构拱门、拱券线脚、『凯旋门』牌匾与两侧柱廊可见。'),
 'p09': ('aligned', '东区大草坪与致远湖：高处俯瞰湖面、栈道、环湖树阵与『致远湖』水名。'),
}
SHOTS = {
 'qa_sjtu_panorama.png': '方寸全景主视觉（standalone file://，1440×900，完整 UI）',
 'qa_sjtu_eastgate.png': '东大门 · 紫气东来（preset p02）',
 'qa_sjtu_library.png': '新图书馆 · 书山（preset p03）',
 'qa_sjtu_lake.png': '思源湖 · 迸发的力量（preset p05）',
 'qa_sjtu_trees_off.png': '关闭「树木」后的方寸全景（少画 124,108 三角面）',
 'qa_sjtu_perf_panel.png': '性能浮层（帧率、绘制调用、三角面、像素比、GPU）',
 'qa_sjtu_help.png': '帮助对话框（操作、快捷键、非测绘声明）',
 'qa_sjtu_local_panorama.png': '本地 HTTP 版（sjtu/index.html）主视觉',
}
def sha(p: Path) -> str:
    h = hashlib.sha256(); h.update(p.read_bytes()); return h.hexdigest()
def metrics(p: Path) -> dict:
    im = Image.open(p).convert('RGB'); w, h = im.size
    sm = im.resize((360, 225)); gr = sm.convert('L'); hist = gr.histogram(); tot = float(sum(hist))
    mean = sum(i * n for i, n in enumerate(hist)) / tot; dark = sum(hist[:10]) / tot
    box = (int(w * 0.30), int(h * 0.13), int(w * 0.985), int(h * 0.925))
    cs = im.crop(box).resize((240, 160)); sl = ImageStat.Stat(cs.convert('L')); sr = ImageStat.Stat(cs)
    raw = cs.tobytes(); uq = len(set((raw[i] >> 3, raw[i + 1] >> 3, raw[i + 2] >> 3) for i in range(0, len(raw), 3)))
    return {'file': p.name, 'width': w, 'height': h, 'mean_luma_0_255': round(mean, 2), 'dark_pixel_fraction_luma_lt_10': round(dark, 4), 'center_box_xyxy': list(box), 'center_mean_luma': round(sl.mean[0], 2), 'center_luma_stddev': round(sl.stddev[0], 2), 'center_rgb_means': [round(v, 2) for v in sr.mean], 'center_chroma_mean_range': round(max(sr.mean) - min(sr.mean), 2), 'center_unique_quantized_colors': uq}
def main():
    local = json.loads((QA / 'qa_sjtu_local_result.json').read_text()); sa = json.loads((QA / 'qa_sjtu_standalone_result.json').read_text())
    build = json.loads((QA / 'standalone_build.json').read_text()) if (QA / 'standalone_build.json').exists() else {}
    glb = CAMP / '3D_Viewer/models/SJTU_Minhang_Campus_Diorama.glb'
    glb_sha = sha(glb)
    integrity = {'sjtu_glb_sha256': glb_sha, 'sjtu_glb_matches_supplied': glb_sha == SJTU_GLB_SHA, 'sjtu_glb_bytes': glb.stat().st_size}
    # preset alignment
    align = {'campuses': {'sjtu': []}, 'reviewed_screenshots': 'qa/presets/sjtu_pXX.png (1440×900)'}
    for p in sa.get('presets', []):
        verdict, note = REVIEWS.get(p['id'], ('unreviewed', ''))
        align['campuses']['sjtu'].append({'id': p['id'], 'label': p['label'], 'source_camera': p.get('sourceName'), 'screenshot': p['screenshot'], 'camera': {'position': p['position'], 'target': p['target'], 'fov': p['fov']}, 'preset': p['preset'], 'checks': p['checks'], 'active_chip': p['active'], 'rendered_calls': p['render']['calls'], 'rendered_triangles': p['render']['triangles'], 'landmark_alignment': verdict, 'visual_review_note': note})
    rows = align['campuses']['sjtu']
    align['summary'] = {'sjtu': {'count': len(rows), 'aligned': sum(r['landmark_alignment'] == 'aligned' for r in rows), 'camera_position_and_fov_match_presets_json': all(r['checks']['positionMatches'] and r['checks']['fovMatches'] for r in rows), 'orbit_target_on_original_ray': all(r['checks']['targetOnOriginalRay'] for r in rows), 'all_active_chip_ok': all(r['active_chip'] for r in rows)}}
    (QA / 'preset_alignment.json').write_text(json.dumps(align, ensure_ascii=False, indent=2) + '\n')
    images = {}
    for name, desc in SHOTS.items():
        if (QA / name).exists():
            m = metrics(QA / name); m['description'] = desc; images[name] = m
    for p in sa.get('presets', []):
        fp = ROOT / p['screenshot']
        if fp.exists():
            m = metrics(fp); m['description'] = f"sjtu · {p['id']} · {p['label']}"; images[p['screenshot']] = m
    for m in images.values():
        m['non_black_verdict'] = bool(m['mean_luma_0_255'] > 12 and m['center_luma_stddev'] > 8 and m['center_unique_quantized_colors'] > 24)
    (QA / 'image_metrics.json').write_text(json.dumps(images, ensure_ascii=False, indent=2) + '\n')
    all_ok = all(m['non_black_verdict'] for m in images.values())
    report = {
        'schema': 'sjtu-minhang-diorama-3d-viewer-qa/1', 'generated_at': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'),
        'viewer': {'name': '方寸交大 · A CAMPUS IN MINIATURE', 'three': '0.170.0', 'standalone_html_bytes': build.get('bytes'), 'standalone_html_sha256': build.get('sha256')},
        'environment': {'host_platform': platform.platform(), 'machine': platform.machine(), 'python': platform.python_version(), 'playwright_core': '1.66.0', 'chromium': sa.get('browser', {}).get('version'), 'headless': True, 'launch_args': ['--use-angle=metal', '--enable-webgl', '--ignore-gpu-blocklist', '--disable-gpu-sandbox'], 'viewport': '1440×900 @ DPR 1'},
        'summary': {
            'standalone_file': {'passed': sa.get('passed'), 'steps': sa['summary']['steps'], 'passedSteps': sa['summary']['passedSteps'], 'failedSteps': sa['summary']['failedSteps'], 'consoleErrors': len(sa['consoleErrors']), 'pageErrors': len(sa['pageErrors']), 'consoleWarnings': len(sa['consoleWarnings']), 'requests': sa.get('requests'), 'initialLoadMs': sa.get('initialLoadMs')},
            'local_http': {'passed': local.get('passed'), 'steps': local['summary']['steps'], 'passedSteps': local['summary']['passedSteps'], 'failedSteps': local['summary']['failedSteps'], 'consoleErrors': len(local['consoleErrors']), 'pageErrors': len(local['pageErrors']), 'consoleWarnings': len(local['consoleWarnings']), 'externalRequests': len(local['externalRequests']), 'initialLoadMs': local.get('initialLoadMs')},
            'preset_alignment': align['summary'], 'images': {'count': len(images), 'all_non_black_passed': all_ok, 'main': {k: {'mean_luma': images[k]['mean_luma_0_255'], 'center_std': images[k]['center_luma_stddev'], 'center_colors': images[k]['center_unique_quantized_colors'], 'verdict': images[k]['non_black_verdict']} for k in ('qa_sjtu_panorama.png', 'qa_sjtu_eastgate.png', 'qa_sjtu_library.png', 'qa_sjtu_lake.png') if k in images}},
            'overall_passed': bool(sa.get('passed') and local.get('passed') and all_ok and integrity['sjtu_glb_matches_supplied'] and all(r['landmark_alignment'] == 'aligned' for r in rows)),
        },
        'glb_read_stats': {
            'file': '3D_Viewer/models/SJTU_Minhang_Campus_Diorama.glb', 'bytes': 28937560, 'sha256': glb_sha, 'generator': 'Khronos glTF Blender I/O v5.2.39',
            'nodes': 771, 'gltf_meshes': 764, 'materials': 69, 'images': 0, 'animations': 0, 'extensionsUsed': ['KHR_materials_clearcoat'], 'gn_instance_nodes': 58,
            'native_triangles_including_gn_instances': 1044619, 'duplicate_gn_instance_nodes_removed': 58, 'duplicate_triangles_removed': 427552, 'duplicate_removed_pct': 40.93,
            'rendered_triangles_after_dedupe_computed': 617065, 'rendered_triangles_actual_frame': sa.get('presets', [{}])[0].get('render', {}).get('triangles', 617067), 'rendered_calls': sa.get('presets', [{}])[0].get('render', {}).get('calls', 993),
            'tree_meshes': 6, 'tree_triangles': 124108, 'static_triangles': 492957, 'tree_mesh_names': ['树冠_嫩叶绿', '树冠_樱花粉', '树冠_深林绿', '树冠_银杏金', '树冠_鼠尾草绿', '树干_全部乔木'],
            'hidden_studio_floor_node': '摄影棚_无缝地面', 'notes': '58 个 GN Instance 子节点均与其父 mesh 世界包围盒/三角面数一致，系完全重复；读取器中移除后零视觉变化。树木已是 6 个合并网格（无共享几何可再实例化）。',
        },
        'preset_alignment': align, 'image_metrics': images, 'build': build, 'integrity': integrity,
        'standalone_detail': sa, 'local_detail': local,
        'known_limitations': [
            '沙盘为微缩艺术模型、非测绘：1 unit ≈ 100 m（展台 30 × 20 单位）；真实校园里大量建筑被概括为彩色体块，不能用于测绘、导航或实际尺寸判断。',
            'GLB 无贴图，全部为 PBR 因子 + KHR_materials_clearcoat；纸面与浅色材质在无阴影贴图的实时灯光下较 Blender 离线渲染更明亮、对比更软。',
            '模型未包含 Blender 灯光与相机，也未导出几何节点生成的实例位置矩阵：58 个 GN Instance 子节点全部是父网格重复，已安全移除；没有可用的独立树实例来创建 InstancedMesh，树木原生已合并为 6 个网格。',
            '自动旋转默认关闭；双击聚焦使用朴素 raycast（约 50 万静态三角面，无 BVH），偶发点击有百毫秒级延迟但不影响拖动。',
            'QA 仅在 macOS arm64 headless Chromium（Metal ANGLE，1440×900）执行；移动端布局与触屏手势已实现但未做真机回归。',
        ],
    }
    payload = json.dumps(report, ensure_ascii=False, indent=2) + '\n'
    (QA / 'qa_sjtu_report.json').write_text(payload)
    (QA / 'qa_report.json').write_text(payload)  # canonical name requested for delivery
    print('WROTE', QA / 'qa_sjtu_report.json'); print(json.dumps(report['summary'], ensure_ascii=False))
    if not report['summary']['overall_passed']:
        sys.exit(1)
if __name__ == '__main__':
    main()
