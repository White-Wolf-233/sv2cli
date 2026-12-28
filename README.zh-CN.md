# sv2cli

[English](README.md) · [命令一览](docs/features.md) · [编辑配方](docs/recipes.md) · [Agent Skill](https://github.com/White-Wolf-233/sv2cli-skill)

在命令行里查谱、改 Synthesizer V Studio 2 工程、导出人声。脚本和 AI Agent 可以直接读 JSON。查谱和编辑只需要 Python，合成用本机安装的 SynthV VST3 插件。

比如，想知道男高声部把「重逢」的「重」唱成什么，先看工程里怎么写的。

```sh
sv2cli notes song.svp --track T --lyric 重 --context 1 --pronunciation
```

如果这个词正好在开头，两个音都没手填音素，会得到类似的结果。

```json
{"columns":["track","group","note","bar","beat","lyrics","phonemes","reading","readingSource","match"],"rows":[[1,0,0,1,1.0,"重","","chong","estimate",true],[1,0,1,1,2.0,"逢","","feng","estimate",false]],"total":2}
```

`match` 标出命中的字。`phonemes` 为空，说明这两个音都交给引擎处理。`chong` 和 `feng` 是按上下文查词典得出的普通话读音。要核对引擎算出的音素，见[联机查询](#联机查询)。

## 安装

[下载 v1.0.0](https://github.com/White-Wolf-233/sv2cli/releases/tag/v1.0.0) 提供 Python 安装包、源码和 Windows x64 宿主。用 wheel 安装后，如需渲染，另行解压宿主包，把 `SV2CLI_NATIVE_HOST` 设为 `sv2cli_transport.dll` 的完整路径。

使用 Python 3.10 或更新版本。在仓库目录里运行 `python -m pip install .` 就能读写 SVP。下面这套命令还装了渲染、MIDI 和拼音查询依赖。

```sh
git clone https://github.com/White-Wolf-233/sv2cli.git
cd sv2cli
python -m pip install -e ".[render,midi,reading]"
sv2cli doctor --select packagePath,pluginExists,nativeHost,renderReadyToAttempt
```

Windows x64 可以直接用仓库里的[预编译宿主](native/README.md)。合成前要装好乐器插件并激活声库。自定义路径和其他平台见[环境配置](docs/environments.md)。

## 只取需要的数据

```sh
sv2cli inspect song.svp --select tracks.name,tracks.notes
sv2cli notes song.svp --track T --group 0 --note 12 --pronunciation
sv2cli notes song.svp --track "#1" --start bar:8 --end bar:10 --fields bar,beat,lyrics,phonemes,attr.dF0VbrMod --table
sv2cli recipe-schema --op notes.update --compact
```

- `--select` 选 JSON 字段，数组里的每一项都会保留相同的字段。它只精简标准输出，写入文件的报告保持完整。
- `--fields` 决定音符列和顺序。`--table` 只写一次列名。长段落可用 `--limit 20 --offset 20` 翻页。
- 轨号从 `#1` 开始。离线的组号和组内音符号从 0 开始。遇到重复乐句，取 `referenceID,uuid` 确认是哪一次。
- 时间可以写成 `bar:8:2`、`q:12.5` 或 `s:10`。上例选中与第 8、9 小节重叠的音符。

[查询示例与字段说明](docs/queries.md) 还列出了音素来源、声库、语言和音符属性。

## 改音色，保留原谱

把下面的内容存成 `voice.json`，轨名按工程改。

```json
[{"op":"voice.set","tracks":["T"],"values":{"paramGender":0.05}}]
```

```sh
sv2cli edit song.svp --recipe voice.json --score-lock --dry-run -o take.svp
sv2cli edit song.svp --recipe voice.json --score-lock -o take.svp --select output
sv2cli diff song.svp take.svp --summary
```

`--score-lock` 保护音高、起点、时值、歌词、音素和速度图等谱面数据。要改词或分音，用 `--allow-score-changes`，再对照[逐音歌词计划](docs/lyrics.md)检查。原位保存用 `--in-place`，返回结果里有备份路径。

## 导出人声

单次导出直接运行 `sv2cli render take.svp -o mix.wav --summary`。连续试听、导出多个声部时可以让 worker 常驻。

```sh
sv2cli worker start
sv2cli render take.svp --track T -o tenor.wav --summary
sv2cli render take.svp --stems -o stems --sample-rate 48000 --bit-depth 24 --summary
sv2cli worker stop
```

每次渲染使用新的处理器和时间轴。`worker status` 显示进程和任务数，`render --cold` 临时单独渲染。分轨文件从同一时刻开始，`stems/manifest.json` 记录轨名、文件和检查结果。中断后用 `sv2cli job-status stems` 查进度，按原参数和工作模式加 `--resume` 续跑。

## 联机查询

在 Studio 打开工程，运行 `sv2cli live install --session studio`，在「脚本」菜单重新扫描并启动 **sv2cli bridge**。下面的命令读取当前工程第一轨、第一组的第一个音。

```sh
sv2cli live call --session studio --method notes.pronunciation --note 1 --pronunciation
```

联机轨号、组号和音符号都从 1 开始。`computed` 是 Studio 计算的音素。若 `ready` 为 `false`，等这一组计算完再查。

[渲染和续跑](docs/rendering.md) · [起音检查](docs/timing.md) · [分轨对齐](docs/wave-align.md) · [联机 API](docs/live.md) · [测试记录](docs/validation.md)
