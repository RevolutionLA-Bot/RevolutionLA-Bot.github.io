# RevolutionLA-Bot.github.io · 刘昂的个人主页

> 同步维护于 [GitCode](https://gitcode.com/LLLAAAAA/RevolutionLA-Bot.github.io) 与 [GitHub](https://github.com/RevolutionLA-Bot/RevolutionLA-Bot.github.io)，两边内容保持一致，欢迎在任一平台提 Issue / PR。

一个不依赖任何框架、不引入任何构建步骤的单页站点：`index.html` + 一份 CSS + 一份 JS，
外加两张图。打开就是成品，改一行就是改一处，没有 `npm install` 这一步。

> 2026-12-04 起仓库随新账号改名为 `RevolutionLA-Bot.github.io`，站点重新托管在 GitHub Pages：
> **<https://revolutionla-bot.github.io/>**；GitCode 上的同名仓库同步维护。
> 旧地址 `revolutionla.github.io` 已失效。**站点本身仍与任何特定域名无关**（见下面「地址策略」）。

- **线上地址**：<https://revolutionla-bot.github.io/>（GitHub Pages）。
- **许可**：MIT，见 [LICENSE](LICENSE)。
- **主要入口**：<https://gitcode.com/LLLAAAAA>（GitCode 主页，仓库总览）

## 目录结构

```
index.html                 整站唯一的页面（内联 SVG 图标系统 + 语义化结构）
assets/css/styles.css      全部样式，设计变量集中在 :root
assets/js/main.js          开机序列、导航抽屉、项目筛选、滚动显现
assets/img/                头像 / OG 分享图 / favicon
tools/check-claims.py      校验页面上的每一项「事实」是否自洽（可自检）
tools/gen-og-image.py      重绘 OG 分享图（需要 Pillow + HarmonyOS Sans SC）
robots.txt                 抓取规则
```

## 本地预览

```bash
python -m http.server 8000     # 然后打开 http://localhost:8000
```

纯静态，没有依赖，双击 `index.html` 也能看（`file://` 下只剩相对路径资源，均可用）。

## 地址策略：为什么页面里没有绝对域名

站点曾经把 `https://revolutionla.github.io/` 写死在十几处（canonical、`og:url`、
JSON-LD 的 `@id` 与 `url`、sitemap、OG 图片里的文字）。域名一 404，这些就全部变成
**结构化的假声明**：搜索引擎拿到一个死 canonical，社交卡片拿到一张指向死地址的图，
结构化数据里的 `@id` 变成一个不存在的实体。

现在的规则只有一条：**页面内所有地址都相对于页面自身**。

- `canonical` 写 `./` —— 相对 canonical，随实际部署地址解析，换域名不用改代码。
- 项目卡片与 JSON-LD 指向 GitCode 上的真实仓库，不再指向已经不存在的 Pages 站点。
- `og:url` 暂时留空并注明原因：它按协议必须是绝对地址，而站点还没有地址；
  与其填一个假的，不如空着，等托管后补一行。
- `sitemap.xml` 已删除。一份 `<loc>` 全是死域名的 sitemap 比没有更糟。
- 重新托管后要补的三处，都写在 `index.html` 的注释里，搜 `TODO(hosting)` 即可。

## 校验：页面说的话必须和自己对得上

`tools/check-claims.py` 检查的不是「链接能不能打开」，而是**页面内部四份清单是否同源**：

1. 卡片清单（`<a class="project-card">`）
2. 结构化数据（JSON-LD `ItemList` 的 `itemListElement`）
3. 筛选器计数（每个 chip 上的数字）
4. 正文里的自然语言数字（「以下 11 个项目」「全部 10 个」）

这四处是分别手写的，任何一处漏改都会让页面开始说谎，而视觉上看不出来。

```bash
python tools/check-claims.py            # 静态检查，离线可跑
python tools/check-claims.py --live     # 额外核对 GitCode 仓库地址与 npm 下载量
python tools/check-claims.py --selftest # 注入 11 种错误，断言脚本能报出来
```

退出码是三态的：`0` 全部成立 / `1` 有不成立 / `2` 无法判定。**把「无法判定」和
「失败」分开**是有意的：网络抖动报出来的红字会把校验收成一堆没人看的噪音，而
把「无法判定」当通过又会养成盲区。

`--selftest` 是这套东西的地基：**一个不会失败的检查不算检查**。它逐条往页面的副本里
注入真实可能发生的漂移（数量改错、名次乱序、JSON-LD 与卡片错位、旧域名复活……），
断言脚本确实报得出来；漏报即视为脚本自身的缺陷。

### 为什么不再抓 GitHub 页面数 star

上一版校验器的主力是抓 `github.com/<owner>/<repo>` 的 HTML 数 star 徽章。迁到 GitCode
后这条链路的三个前提同时消失：页面上的 ★ 数字已全部移除（它们来自已注销账号，在
GitCode 上实测为 0–2）；GitCode 是单页应用，对**任意**路径——包括不存在的仓库——
都返回 200，状态码不携带信息；GitCode API v5 要求 `private-token`，而「以游客身份、
不带凭据」是这条校验的铁律（带凭据会把私有仓库也判成可达）。

结论不是「换个域名继续抓」，而是这类断言在新平台上无法成立，应当改判别的对象。

## 已知状态

| 事项 | 状态 |
|:---|:---|
| 站点托管 | **GitHub Pages**：<https://revolutionla-bot.github.io/>（2026-12-04 仓库改名为 `RevolutionLA-Bot.github.io` 后自动开启）；页面仍是换域名零改动 |
| OG 分享图 | `assets/img/og-image.png` 内嵌文字仍是旧域名。重绘脚本已改好，需在装有 HarmonyOS Sans SC 的机器上跑 `python tools/gen-og-image.py` 重新出图 |
| 项目清单 | 11 个自有项目，与 GitCode 账号下的仓库一一对应；`cann-ops-competitions` 是上游 fork，不计入 |

## 许可

MIT。页面里的文字与照片版权归作者所有，代码部分可自由取用。
