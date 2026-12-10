# EmbodiedSmith Lab 网站

EmbodiedSmith Lab / ESEnv-2k 的网站，纯静态页面。这个文件夹可以单独使用，不依赖别的目录。
接下来要做的事在 [HANDOFF.md](HANDOFF.md)。

## 运行

页面用了 ES module 和 `fetch`，不能直接双击打开，需要一个静态服务器：

```bash
python3 -m http.server 8000
```

然后打开 `http://localhost:8000/`。

- three.js r170 在 `vendor/three/`，通过 import map 引用，不走 CDN。
- 字体 Geist 从 Google Fonts 加载；离线时退回系统字体，版式不变。
- 网址参数：`?theme=light|dark`、`?lang=zh|en`；Envs 页 `?room=es05` 直接打开某个房间。

## 页面

| 页面 | 生成的文件 | 源文件 |
|---|---|---|
| Home | `index.html` | `home.html`，封面取自 `world.html` 里标记的几段，粒子一节是 `engine.js` |
| Envs（ESEnv-2k） | `esenv-2k/index.html` | `env.html`，加 `figures.js`（三种构型的粒子图）和 `viewer.js`（3D 房间） |
| World | `world/index.html` | `world.html`，加 `scenery.js`（房间之间和周围的东西） |
| Evaluation | 还没有页面 | 导航里是一个"即将发布"的占位，在 `build.py` 的 `nav()` |

## 构建

改了源文件之后重新生成三个页面：

```bash
python3 build.py
```

只用 Python 标准库。`build.py` 做三件事：

- 把 `shared.css` 和各个 `.js` 内联进页面，所以三个生成的页面各是一个完整文件。
- 把 `[[中文||English]]` 变成一对语言标签，中英文写在同一处。
- 填入 `{{NAV}}`、`{{ROOMS}}`、`{{IMG}}`、`{{MEDIA}}` 等占位符。

不要直接改 `index.html`、`esenv-2k/index.html`、`world/index.html`，它们会被覆盖。

## 目录

```
build.py                 构建脚本
home.html env.html world.html   三个页面的源文件
shared.css               Home 和 Envs 共用的样式（World 的样式在 world.html 里）
viewer.js                3D 房间展示（Envs、Home）
engine.js                Home 的粒子一节
figures.js               Envs 里三种机器人构型的粒子图
scenery.js               World 里的广场、路灯、长椅、树、路上的汽车、周围的建筑
img/                     Envs 页的配图（数据集渲染图的裁切）
media/                   Envs 封面的场景视频（01、03、05、07）和静帧（01–10）
rooms/                   3D 模型：每个场景两档（_lo 细、_lo2 粗），加 World 的 world_props / trees / cars / buildings.glb
vendor/three/            three.js r170（MIT，许可证在里面），含 meshopt 解码器（World 的附加模型是 meshopt 压缩的）
tools/                   把数据集场景转成网页模型的脚本（convert_all.sh 批量），以及做树、汽车、建筑、街道小品的脚本（world_assets/）
```

## 约定

- 主题：`localStorage` 的 `es-theme`，写在 `<html data-theme>` 上，切换时在 `document` 上触发 `es-theme` 事件。3D 场景听这个事件换色。
- 语言：`localStorage` 的 `es-lang`，写在 `<html data-lang>` 上。
- 配色：蓝、黑、白。颜色变量在 `shared.css` 开头和 `world.html` 开头；World 里 3D 物体的颜色在 `scenery.js` 的 `tinted(浅色, 深色)` 和 `world.html` 的 `THEMES`。
- 房间模型：每个房间是一个烘焙好光照的单一网格，页面里不打光，直接显示贴图。
