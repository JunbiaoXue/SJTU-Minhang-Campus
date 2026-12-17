# 方寸交大 / A CAMPUS IN MINIATURE — 原创配乐说明

全片配乐由 [`score.py`](score.py) **全程序化合成**（NumPy / SciPy，固定种子 960625，无外部采样、无版权素材、无网络依赖）。可直接重跑：

```bash
cd SJTU-Minhang-Campus/video/audio
python3 score.py                # 重写 score.wav / analysis.json，并可选写出 stems/
python3 score.py --no-stems     # 仅写 score.wav / analysis.json
```

交付文件：`score.wav`、`score.py`、`notes.md`、`analysis.json`（机器可读的校验与分段电平）。  
（`stems/` 为可选项，本次未导出；重跑不带 `--no-stems` 时写出预母带分组：bass / pads / bells / arp / textures / drums / fx + hall / plate / delay。）

---

## 1. 规格与实测校验

| 项目 | 结果 |
| --- | --- |
| 文件 | `SJTU-Minhang-Campus/video/audio/score.wav` |
| 格式 | 48,000 Hz · 2 ch stereo · PCM 24-bit little-endian (`pcm_s24le`) |
| 采样点 / 时长 | **2,820,000 samples = 58.750000 s**（ffprobe: `duration=58.750000`，nb_frames: N/A 因 WAV） |
| 节拍 | 96 BPM · 4/4 · 1 拍 = 0.625 s · 1 小节 = 2.5 s · 共 94 拍（23.5 小节） |
| 采样峰值 | **−2.43 dBFS**（无削波） |
| 真峰值 | **−2.40 dBTP**（ffmpeg ebur128 `peak=true`；4× 过采样复核 −2.40） |
| 整体 RMS | **−16.79 dBFS**（crest 14.36 dB） |
| 集成响度 | **−15.0 LUFS**（ffmpeg ebur128 与脚本内 BS.1770-4 门控实现一致）；LRA **4.1 LU** |
| 立体声 | 声道 RMS L −16.85 / R −16.72 dBFS；全片 L/R 相关 0.72 |
| 结尾 | 57.55 → 58.44 s raised-cosine 渐隐；**58.45 → 58.75 s（0.30 s，14,400 采样/声道）为精确数字静音**；最后一个非零采样在 58.4396 s |
| 生成时间 | 重跑约 150 s（Apple Silicon laptop 量级） |

> 母带阶段：24 Hz 高通 → −15.0 LUFS 归一 → 轻量 tanh 软饱和（drive 1.08）→ 再归一 → 5 ms look-ahead 软限幅器（ceiling 0.860 ≈ −1.31 dBFS）。  
> 本次**限幅器 0 次触发**（饱和后峰值已是 −2.43 dBFS），没有硬削波；保留 1.4 dB 峰值余量。
>
> 响度实测命令：`ffmpeg -i score.wav -filter_complex ebur128=peak=true -f null -`  
> 结果：I −15.0 LUFS / LRA 4.1 LU / True peak −2.4 dBFS。

---

## 2. 分段 · 和弦 · 编曲

所有切镜点同时是**和弦变换点**（除个别旋律提前半拍起句）。鼓组全片连续保持 96 BPM 的 4/4 网格。

| 段 | 帧（24 fps） | 秒 | 拍 | 和弦（拍） | 编曲要点 |
| --- | --- | --- | --- | --- | --- |
| INTRO | 0–120 | 0–5.0 | 0–8 | D pedal / Dsus2 | 深色低频 drone（D–A–D–E）、心跳（每拍 lub-dub，渐强）、16 分数据 blip、高音玻璃星点、air bed；4.4 拍起 2.25 s 噪声 riser，6.5–8 拍小军鼓 roll → **5.0 s 释放** |
| S01 | 120–300 | 5.0–12.5 | 8–20 | Dm(add9) 8–12 · Bbmaj9 12–16 · Fmaj9 16–20 | 第一下大 impact（sub boom + air crash + braam-lite）；满 pad + sub + 4-on-floor soft kick + 8→16 分 pluck 琶音；**主题 T 自 12 拍起**；16 拍起 16 分 hat |
| S02 | 300–405 | 12.5–16.875 | 20–27 | C(add9) 20–24 · Dm(add9) 24–27 | 东大门：20.0 s 与 24.0 s 五声音阶 guzheng 式扫弦（C–D–E–G–A–C–D–E / D–F–G–A–C–D），21–27 拍 xiao 式气声旋律（E–G–A–G / E–D–E–D），20.0 s 低音钟罩；琶音回到 8 分留白 |
| S03 | 405–510 | 16.875–21.25 | 27–34 | Bbmaj9 27–30 · F(add9) 30–34 | 新图书馆：上行「Ascent」旋律（D–F–A–G–F / G–A–C–A–G–F），16 分琶音上行，pad 亮度打开 |
| S04 | 510–585 | 21.25–24.375 | 34–39 | Dm(add9) 34–37 · C(add9) 37–39 | 体育中心：轻盈 mallet 8 分琶音；切分轻 kick（34, 35.5, 36, 37.5, 38, 38.5），35/37 拍 rim-snap 替代 clap，shaker；无主 clap，空气感最大 |
| S05 | 585–675 | 24.375–28.125 | 39–45 | Bb(add9) 39–42 · F(add9) 42–45 | 宿舍区：温暖流动——主题 T 自 37 拍提前起句（37–45），16 分 pluck 琶音 + 满 groove，贝斯 pulse 八度点缀 |
| S06 | 675–780 | 28.125–32.5 | 45–52 | Dm(add9) 45–48 · Bbmaj9 48–52 | 思源湖：**鼓组减半**（kick 仅 45/47/49/51，无 clap），shaker 8 分；water-drop 琶音与水珠颗粒、dream bell 旋律（48–52：D–F–A–G–F）、halo + choir + 更湿的 hall；空气感/water shimmer 抬高 |
| S07 | 780–870 | 32.5–36.25 | 52–58 | Gm(add9) 52–56 · C(add9) 56–58 | 包玉刚图书馆：节奏回归、蓄能——16 分 bass/琶音推进，bell + glass lead 旋律（G–Bb–D–F–D–Bb–D / G–E–D–E），open hat、snare roll 进入 58 |
| S08 | 870–960 | 36.25–40.0 | 58–64 | F(add9) 58–62 · C(add9) 62–64 | 思源门：向上旋律（A–C–F–E–D–C / D–E–G）；琶音开始叠高八度；choir 渐入，满 groove |
| S09 | 960–1050 | 40.0–43.75 | 64–70 | Dm(add9) 64–68 · C(add9) 68–70 | 南大门：庄重一些——重 kick（`heavy` 版本）自 64 拍启用，full snare body、shaker、低频更饱满；旋律 D–F–E–D–A–C / E–D–G |
| S10 | 1050–1170 | 43.75–48.75 | 70–78 | Bb(add9) 70–74 · C(add9) 74–78 | 草坪/致远湖：主题 T 再陈述（70–78），琶音叠八度；76–78 拍贝斯 16 分、hat 32 分、76.0–78.0 snare roll 渐强 + riser（2.5 s）推向 78 |
| S11 | 1170–1320 | 48.75–55.0 | 78–88 | F(add9) 78–82 · Bb(add9) 82–86 · C(add9) 86–88 | **全片高潮/第二大 release**：大 impact（F 根音 boom/crash/braam）、最饱满 pad + choir + halo、主题 T（78–86）+ 高八度 bell 叠层 + glass lead、八度叠层 16 分琶音；86–88 8 音 cadence run（G–A–C–D–E–D–C–A）；最后一拍 32 分琶音 + 32 分 hat |
| END | 1320–1410 | 55.0–58.75 | 88–94 | **Fmaj9** 88–94 | 第三下大 release 但**鼓停**；Fmaj9 长音 pad/choir/halo/sub；终曲 bell 解决句（F–A–C–E–D–C–A–F，88–93）+ 88.0 起的 Fmaj9 竖琴式 pluck roll（F–A–C–E–G–A–C–E，88–89.75）；57.55 起渐隐，58.45 起静音 |

和弦表（`CHORD_TL`，均为拍）：`8 Dm9, 12 Bbmaj9, 16 Fmaj9, 20 Cadd9, 24 Dm9, 27 Bbmaj9, 30 Fadd9, 34 Dm9, 37 Cadd9, 39 Bbadd9, 42 Fadd9, 45 Dm9, 48 Bbmaj9, 52 Gmadd9, 56 Cadd9, 58 Fadd9, 62 Cadd9, 64 Dm9, 68 Cadd9, 70 Bbadd9, 74 Cadd9, 78 Fadd9, 82 Bbadd9, 86 Cadd9, 88 Fmaj9`。

- 主主题 **T**（F 大调五声，A–C–D–C–A–G | A–C–D–F–D–C；节奏：八分/八分/四分/八分/八分/四分），在 12、37、70、78 拍以 bell / lead 变奏再现；对全部和弦（Dm9 / Bbmaj9 / F / Cadd9 / Gmadd9）都协和。
- 和声解决路径末段：**S10 B♭ → C（V）→ S11 F（I）→ B♭ → C → 88 拍 Fmaj9**；88–94 稳定结束在 Fmaj9（F A C E G）。
- 低音根音 MIDI（sub）：D2=38、Bb1=34、F2=41、C2=36、G2=43。

### 分段电平（母带后，单位 dBFS；K-weight 为未门控 K 加权电平，便于相对比较）

| 段 | RMS | 峰值 | K 电平 |
| --- | ---: | ---: | ---: |
| INTRO | −22.24 | −9.99 | −21.22 |
| S01 | −17.27 | −4.07 | −15.99 |
| S02 | −16.49 | −4.17 | −14.67 |
| S03 | −17.21 | −4.57 | −15.56 |
| S04 | −18.04 | −6.41 | −16.63 |
| S05 | −16.90 | −4.90 | −15.34 |
| S06 | −18.04 | −5.51 | −16.38 |
| S07 | −17.03 | −4.47 | −15.47 |
| S08 | −16.05 | −3.96 | −14.32 |
| S09 | −15.87 | −3.17 | −14.42 |
| S10 | −15.99 | −3.90 | −14.30 |
| S11 | −14.16 | −2.43 | −12.37 |
| END | −18.36 | −4.23 | −15.89 |

动态设计：INTRO 缓慢渐强；S04、S06 分别做「轻 / 呼吸」回落（各约 −1.3 dB 与 −1.1 dB vs 相邻段）；S08→S11 持续上扬，S11 最饱满，END 以解决和弦 + 渐隐收束。

---

## 3. 合成 / 混音说明（约 25+ 层）

全部层由 `score.py` 内函数合成；无任何采样、无外部素材：

1. **Sub bass** — 正弦+少量 2 次谐波+tanh 饱和，跟 CHORD 根音，mono 居中；侧链 duck 37%。
2. **Bass pulse** — 6 谐波衰减贝斯合成器，8 分 / 16 分 / 切分 pattern，与 kick 同 grid；侧链 duck 50%。
3. **Warm pad** — 每个和弦 5 个声部 × 4 detune saw（±8 / ±2.5 cent 等）宽立体声；按段落自动化暗/亮两路低通（1050 Hz → 4300 Hz）混合；35% stereo chorus；侧链 25%；hall send。
4. **Halo pad** — 各和弦高 3 音 +12 度的稀疏 sine/tri 高音层，缓慢 attack。
5. **Formant choir pad** — detuned saw → 3 个共振峰带通（380 / 860 / 2400 Hz）→ 软化；S06、S08、S10–S11、END 较明显，侧链 15%。
6. **FM glass bell** — 2-op FM（ratio 3.0）+ 2.756 / 5.404 非谐玻璃模态 + 噪声 pick，快速衰变；主题 T、副主题、S11 叠高八度、END 解决句。
7. **Glass lead** — 带轻微 vibrato 的 sine+泛音长音，为 S05 后主题加「唱」的延续与八度融合。
8. **Pluck arpeggio** — 加法拨弦合成（最多 26 个分音，随 k 衰减加快），8 分 → 16 分 → 32 分（77、87 拍最后一拍）加密；S11 加高八度层。
9. **Mallet / water arpeggio** — S04 用柔 mallet 音色 pluck；S06 用带 up-chirp 的 water-drop 音色做琶音与水珠颗粒。
10. **Guzheng-like pentatonic plucks** — 加法拨弦 + 起音 pitch settle + 5.2 Hz 延迟 vibrato；S02 五声扫弦/回答句。
11. **Xiao-like breathy lead** — sine 泛音 + 带通 breath noise + 起音 pitch scoop + 4.7 Hz vibrato；S02 旋律。
12. **Kick** — 两套（soft / heavy），pitch sweep 126→44 Hz、短 click、tanh；heavy 用于 S09–S11；4-on-floor + S04 切分轻奏 + S06 半速。
13. **Heartbeat / soft thump** — INTRO 每拍 lub-dub（0, 0.27 双击）。
14. **Clap / snare** — 3 burst 层 + noise tail + 低频 body；从 21 拍（S02）起逐渐加入 2/4 拍（全局奇数拍）；S09 起换 fuller snare。
15. **Rim / snap** — S04 的 2/4 拍轻替代。
16. **Closed hats** — 多 seed 立体声带通噪声（6.2–12.3 kHz）+ 指数 decay；8/16/32 分按段调整。
17. **Open hats** — 较长 decay（5.2–11.5 kHz），主要落在 8 分弱位。
18. **Shaker** — 3.2–8.2 kHz 噪声 swish，S04/S06/S09 加层。
19. **Snare rolls** — 每次切镜前的 16 分（大 build 76–78 加 32 分）渐强。
20. **Impact** — 3 个主 impact（5.0 / 48.75 / 55.0 s）+ 9 个轻量切镜 impact；每个 = sub boom（pitch drop）+ 立体声 band-limited air crash +（g≥0.4 时）braam-lite。
21. **Braam-lite** — 低音 detuned saw stack，低通 460–700 Hz，慢开包络 + 饱和；主 impact 及 S09+ 和弦。
22. **Noise risers** — 频谱从 f0 指数滑向 f1 的 7-band 噪声带（2.25 s intro、2.5 s→78 等 12 处）。
23. **Whoosh / air trail** — 切镜后的反向下降噪声 sweep（11 处）。
24. **Air noise bed** — 2.6–7.6 kHz 立体声 noise + 0.22 Hz 慢呼吸 LFO，按段落自动化。
25. **Sparkle grains** — 随机高音玻璃颗（C6–C7），带 hall/delay。
26. **Water drops** — 22 颗 S06 水珠 + END 3 颗。
27. **Data blips** — INTRO 的 16 分随机短 blip（F5–A6），渐密渐强。
28. **Final pluck roll** — 88.0 s 的 Fmaj9 竖琴式 8 音 roll。

**侧链**：由同一组 kick 事件生成 50 ms 峰值保持/135 ms 指数释放包络（`DUCK`）。施加量：sub 0.37、bass pulse 0.50、pad 0.25、halo 0.15、choir 0.15、arp 0.14。S06 鼓减半时自动只随半速 kick duck。  
**延迟**：3/16 音符 = 0.46875 s 的 ping-pong delay（反馈 0.46、6 次、每次低通 3.6 kHz；发送来自 bell / lead / arp / guzheng / xiao / water）。延迟输出再送 30% 到 hall。  
**混响**：2 个合成 IR（fftconvolve）——Hall：RT60 3.3 s、4.2 s 长度、HP 200 Hz / LP 6.2 kHz，分 3 频段不同衰减；Plate：RT60 1.15 s、HP 260 / LP 8.5 kHz。按层送量（pad .34、halo .55、choir .62、bell .50、lead .48、arp .30、xiao .62、water .72、drums plate .12 等）。  
**低频 / 高频控制**：sub、bass pulse 全 mono 居中；pad 90 Hz 高通；hall send 180 Hz 高通、plate send 260 Hz 高通，避免低频混响泥；pad 亮路最高 4.3 kHz 低通；bell 9.5 kHz、lead 6 kHz、xiao 5 kHz、pluck arp 8.5 kHz 低通；hats 带限 6.2–12.3 kHz；全片 >10 kHz 能量仅约 −36.8 dB（不会刺耳）。  
**总线（`master()`）**：24 Hz 二阶高通 → 去 DC → 末尾 57.55–58.44 s raised-cosine 渐隐 + 58.45 s 后写零 → 归一 −15.0 LUFS → tanh 软饱和（drive 1.08）→ 再归一 → 5 ms look-ahead 峰值限制器（ceiling 0.860）循环 + 4× 过采样 true-peak 守卫。实测限幅 0 次触发，最终 sample peak −2.43 dBFS / true peak −2.40 dBTP。

---

## 4. 给主 agent 的同步点（重要）

- **5.000 s / 帧 120 / 拍 8**：第一大 release（impact + Dm(add9) 完整和声，pad/sub/kick/arp 全部进入）。INTRO 的 riser 精准落在此处。
- **12.500 s / 帧 300 / 拍 20**：东大门切点（Cadd9、guzheng 扫弦起音、gong bell）。  
- **16.875 s / 帧 405 / 拍 27**：新图书馆（Bbadd9，上行旋律起句）。
- **21.250 / 510 / 34**；**24.375 / 585 / 39**；**28.125 / 675 / 45**（湖，鼓减半 + 最梦幻）；**32.500 / 780 / 52**（节奏回归）；**36.250 / 870 / 58**；**40.000 / 960 / 64**（南大门，重鼓进入）；**43.750 / 1050 / 70**：每次切镜都有轻量 impact/whoosh 与和弦变化，其中 40.0 起鼓加强。
- **48.750 s / 帧 1170 / 拍 78**：第二大 release（Fadd9、大 impact，S11 高潮开始）。riser 从 46.25 s（拍 74）开始。
- **55.000 s / 帧 1320 / 拍 88**：终曲 Fmaj9 解决；**所有 kick / clap / snare / hat 在此前最后一次 roll 后停止**（最后一个 kick 在 87.5 拍 = 54.6875 s，最后 hi-hat 在 87.75 拍 = 54.84375 s，最后 snare roll 命中 87.75 拍），sub/pad/choir/halo 与 bell 长音接住。最后的 bell 解决句自 55.0 s 起、最后起音在 57.8125 s（88 拍后第 4.5 拍），余响渐隐至 58.44 s；88.0 拍处无新鼓。
- **58.45 s（2,805,600 samples）起 0.30 s 精确静音**直到文件结束 58.75 s。末段渐隐从 57.55 s 开始；如果剪辑在 58.75 s 之前截断，请保留 0.30 s 静音与至少到 58.44 s 的渐隐。
- 帧 ↔ 采样：1 帧 = 2000 samples（48000/24），1 拍 = 30000 samples，1 小节 = 120000 samples。所有切点都落在整帧/整拍上。
- 如需把音乐稍微提前/推后，全片是一个连续网格，请整段平移而不是拉伸，否则 5.0 / 48.75 / 55.0 的 impact 会错位。

---

## 5. 复现 / 校验命令

```bash
ffprobe -v error -show_entries format=duration:stream=codec_name,sample_rate,channels,bits_per_sample \
        -of default=nw=1 SJTU-Minhang-Campus/video/audio/score.wav
ffmpeg -hide_banner -nostats -i SJTU-Minhang-Campus/video/audio/score.wav \
       -filter_complex ebur128=peak=true -f null - 2>&1 | tail -20
python3 SJTU-Minhang-Campus/video/audio/score.py --no-stems   # 重新生成（约 2.5 min）
```

`analysis.json` 保存了逐段 RMS / peak / K 电平、ffprobe 与 ebur128 摘要、母带参数。
