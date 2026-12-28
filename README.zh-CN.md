# sv2cli

[English](README.md) · [下载](https://github.com/White-Wolf-233/sv2cli/releases/latest) · [命令一览](docs/features.md) · [编辑配方](docs/recipes.md) · [Agent Skill](https://github.com/White-Wolf-233/sv2cli-skill)

在命令行里查谱、改 Synthesizer V Studio 2 工程、导出人声。脚本和 AI Agent 可以直接读 JSON。查谱和编辑只需要 Python，合成用本机安装的 SynthV VST3 插件。

## 下载与安装

[下载 sv2cli 1.0.0](https://github.com/White-Wolf-233/sv2cli/releases/tag/v1.0.0) · [Python 安装包](https://github.com/White-Wolf-233/sv2cli/releases/download/v1.0.0/sv2cli-1.0.0-py3-none-any.whl) · [Windows x64 渲染宿主](https://github.com/White-Wolf-233/sv2cli/releases/download/v1.0.0/sv2cli-host-1.0.0-windows-x64.zip)

需要 Python 3.10 或以上版本。下载 `.whl` 文件，在下载目录运行下面的命令。

```sh
python -m pip install "./sv2cli-1.0.0-py3-none-any.whl[render,midi,reading]"
```

只查谱、改谱可以去掉 `[render,midi,reading]`。要在 Windows 上渲染，还需解压宿主包，把环境变量 `SV2CLI_NATIVE_HOST` 设为 `sv2cli_transport.dll` 的完整路径。装好 SynthV VST3 插件并激活声库后，运行 `sv2cli doctor` 检查环境。详见[环境配置](docs/environments.md)。

<details>
<summary>从源码安装</summary>

```sh
git clone https://github.com/White-Wolf-233/sv2cli.git
cd sv2cli
python -m pip install -e ".[render,midi,reading]"
```

仓库已包含 [Windows x64 渲染宿主](native/README.md)。

</details>

## 基本用法

把 `song.svp` 换成你的工程路径。前两条命令查看工程信息、检查谱面，第三条导出混音。

```sh
sv2cli inspect song.svp
sv2cli validate song.svp
sv2cli render song.svp -o mix.wav --summary
```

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

## 只取需要的数据

```sh
sv2cli inspect song.svp --select tracks.name,tracks.notes
sv2cli notes song.svp --track "#1" --start bar:8 --end bar:10 --fields bar,beat,lyrics,phonemes,attr.dF0VbrMod --table
```

- `--select` 选 JSON 字段，数组里的每一项都会保留相同的字段。它只精简标准输出，写入文件的报告保持完整。
- `--fields` 决定音符列和顺序。`--table` 只写一次列名。长段落可用 `--limit 20 --offset 20` 翻页。
- 轨号从 `#1` 开始。离线的组号和组内音符号从 0 开始。遇到重复乐句，取 `referenceID,uuid` 确认是哪一次。
- 时间可以写成 `bar:8:2`、`q:12.5` 或 `s:10`。上例选中与第 8、9 小节重叠的音符。

[查询示例与字段说明](docs/queries.md) 还列出了音素来源、声库、语言和音符属性。

[渲染和续跑](docs/rendering.md) · [起音检查](docs/timing.md) · [分轨对齐](docs/wave-align.md) · [联机 API](docs/live.md) · [测试记录](docs/validation.md)
