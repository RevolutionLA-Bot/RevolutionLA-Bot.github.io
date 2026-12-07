#!/usr/bin/env python3
"""校验主页对外的每一项「事实」是否自洽 —— 静态优先，联网仅作补充。

    python tools/check-claims.py            # 静态检查（离线可跑）
    python tools/check-claims.py --live     # 额外联网核对 GitCode 仓库 / npm 下载量
    python tools/check-claims.py --selftest # 注入错误，断言本脚本能报出来

退出码三态（沿用上一版的设计，这一条不变）：
    0  全部成立
    1  至少一条不成立        <- 改页面
    2  无法判定（网络/依赖） <- 换个地方重跑；既不算通过，也不算失败

## 为什么把「抓 github.com 页面数 star」这一层整体删掉

上一版校验器的主力是：抓取 github.com/<owner>/<repo> 的 HTML，数 star 徽章，
再和 index.html 上的「N★」比对。迁移到 GitCode 之后这一层同时失去了三个前提：

1. 页面上的 ★ 数字已经全部移除（它们来自已注销的 GitHub 账号，在 GitCode 上
   实测为 0–2，留着就是自证不实）。没有声明，就没有可校验的对象。
2. GitCode 是单页应用：对任意路径——包括根本不存在的仓库——都返回 HTTP 200。
   也就是说「HTTP 200」在这一站上不携带任何信息，靠状态码判可达性的检查
   会变成永远为真的空检查，而这正是本文件最不能容忍的东西。
3. 「以游客身份、不带凭据」这条铁律与 GitCode API 冲突：v5 接口缺 private-token
   直接 400。带上 token 才能查，而带 token 又违反铁律（会把私有仓库也判成可达）。

所以这一版把校验目标换成「页面自己说的话彼此是否一致」——这一类断言全部可以
离线判定、可以真的失败，而且恰好覆盖这次迁移最容易出错的地方（卡片 ↔ JSON-LD ↔
筛选计数 ↔ 正文数字 四份清单必须同源）。可达性交给 --live 的 API 分支，
没有 token 时如实返回「无法判定」，而不是假装通过。
"""
import argparse
import os
import json
import re
import sys
from pathlib import Path
import urllib.error
import urllib.request

SITE_ROOT = None            # 站点尚未重新托管；设置后才会做「线上地址」相关断言
OWNER = "LLLAAAAA"
REPO_HOST = "gitcode.com"
CARD_HOST = "github.com"   # 2026-12-04 起页面卡片指向 GitHub（主），GitCode 作为同步镜像写在 sameAs 里
CARD_OWNER = "RevolutionLA-Bot"
EXPECTED_PROJECTS = 11      # 主打 1 + 其余 10
NPM_PACKAGE = "dsh-dream-skin"

FINDINGS = []
INCONCLUSIVE = []


def bad(msg):
    FINDINGS.append(msg)


def cantcheck(msg):
    INCONCLUSIVE.append(msg)


def http(url, timeout=20):
    """返回 (状态码字符串, body bytes)。非整数状态一律记作 000 —— 传输问题不是判决。"""
    req = urllib.request.Request(url, headers={"User-Agent": "check-claims/2"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return str(r.status), r.read()
    except urllib.error.HTTPError as e:
        return str(e.code), b""
    except Exception:
        return "000", b""


# --------------------------------------------------------------------------
# 静态检查：页面内部四份清单必须同源
# --------------------------------------------------------------------------
def check_static(root):
    path = root + "/index.html"
    s = open(path, encoding="utf-8").read()

    # 0) 旧账号 star 数字不许回来（蓝军 #6）：页面上一度留着 8 处「N★」，
    #    数字来自已注销的 GitHub 账号，与当前仓库无关。注释说"已移除"不算检查。
    stars = re.findall(r'[0-9][0-9,]*★', s)
    if stars:
        bad("页面仍有 %d 处手写 star 数字（%s）—— 来自已注销账号，无法核验"
            % (len(stars), "、".join(stars[:5])))

    # 1) 卡片清单
    cards = re.findall(
        r'<a class="project-card" href="([^"]+)"([^>]*)>\s*'
        r'<span class="pc-art".*?</span>\s*'
        r'<span class="pc-status mono"><i class="pc-rank">(\d+)</i>([^<]*)</span>\s*'
        r'<h4 class="pc-name">([^<]+)</h4>',
        s, re.S)
    if not cards:
        bad("index.html 里一张项目卡片都没解析出来 —— 解析器瞎了，不是页面没问题")
        return s
    if len(cards) != EXPECTED_PROJECTS:
        bad("卡片数量 %d，与声明的 %d 不一致" % (len(cards), EXPECTED_PROJECTS))

    # 2) 名次徽章 01..N 连续且唯一
    ranks = [int(c[2]) for c in cards]
    if ranks != list(range(1, len(cards) + 1)):
        bad("名次徽章不是 1..%d 的连续序列：%s" % (len(cards), ranks))

    # 3) 每张卡片的地址必须落在自己的 GitHub 账号下（GitCode 镜像地址写在 JSON-LD 的 sameAs 里）
    prefix = "https://%s/%s/" % (CARD_HOST, CARD_OWNER)
    for href, _, rank, _, name in cards:
        if not href.startswith(prefix):
            bad("卡片 #%s（%s）指向了账号之外的地址：%s" % (rank, name, href))

    # 4) 筛选 chip 的计数必须等于对应 data-cat 的卡片数（主打不参与筛选）
    rest = [c for c in cards if 'data-size="wide"' not in c[1]]
    cats = {}
    for _, attrs, _, _, _ in rest:
        m = re.search(r'data-cat="([^"]+)"', attrs)
        if not m:
            bad("有一张参与筛选的卡片没有 data-cat")
            continue
        cats[m.group(1)] = cats.get(m.group(1), 0) + 1

    chips = re.findall(r'data-filter="([^"]+)"[^>]*>([^<]*)<b>(\d+)</b>', s)
    if not chips:
        bad("一个筛选 chip 都没解析出来")
    for key, label, n in chips:
        if key == "all":
            if int(n) != len(rest):
                bad("ALL 徽标说 %s 个，实际参与筛选的卡片是 %d 个" % (n, len(rest)))
            continue
        if int(n) != cats.get(key, 0):
            bad("筛选 chip「%s」说 %s 张，实际 data-cat=%s 的卡片是 %d 张"
                % (label.strip(), n, key, cats.get(key, 0)))
    for key in cats:
        if key not in [c[0] for c in chips]:
            bad("data-cat=%s 的卡片没有对应的筛选 chip（会被 ALL 掩盖）" % key)

    # 5) JSON-LD ItemList 必须与卡片一一对应
    blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', s, re.S)
    itemlist = None
    for b in blocks:
        try:
            d = json.loads(b)
        except Exception as e:
            bad("JSON-LD 解析失败：%s" % e)
            continue
        if d.get("@type") == "ItemList":
            itemlist = d
    if itemlist is None:
        bad("页面里找不到 ItemList 结构化数据")
    else:
        items = itemlist.get("itemListElement", [])
        if itemlist.get("numberOfItems") != len(items):
            bad("numberOfItems=%s，实际条目 %d" % (itemlist.get("numberOfItems"), len(items)))
        if len(items) != len(cards):
            bad("ItemList 有 %d 条，页面卡片有 %d 张" % (len(items), len(cards)))
        pos = [i.get("position") for i in items]
        if pos != list(range(1, len(items) + 1)):
            bad("ItemList position 不是 1..%d 连续：%s" % (len(items), pos))
        for it, card in zip(items, cards):
            nm = it.get("item", {}).get("name")
            if nm and nm != card[4]:
                bad("ItemList 第 %s 条叫「%s」，同位置卡片叫「%s」" % (it.get("position"), nm, card[4]))
            url = it.get("item", {}).get("url", "")
            if url and not url.startswith(prefix):
                bad("ItemList 第 %s 条的 url 不在账号下：%s" % (it.get("position"), url))
            same = it.get("item", {}).get("sameAs", "")
            if same and not same.startswith("https://%s/%s/" % (REPO_HOST, OWNER)):
                bad("ItemList 第 %s 条的 sameAs（GitCode 镜像）不在账号下：%s" % (it.get("position"), same))

    # 6) 正文里写的数字必须等于实际情况（正文和清单是两处独立维护，最容易漂）
    n = len(cards)
    if "以下 %d 个项目" % n not in s:
        bad("正文没有写「以下 %d 个项目」，或写成了别的数字" % n)
    if "全部 %d 个" % len(rest) not in s:
        bad("筛选状态栏没有写「全部 %d 个」" % len(rest))

    # 7) 已注销的域名 / 账号不许回来
    for dead in ("revolutionla.github.io", "github.com/RevolutionLA/", "github.com/LLLAAAAA"):
        if dead in s:
            bad("页面仍引用已失效地址：%s" % dead)

    # 8) canonical 不许写死一个已经 404 的绝对域名
    m = re.search(r'<link rel="canonical" href="([^"]+)"', s)
    if not m:
        bad("缺少 canonical")
    elif m.group(1).startswith("http"):
        code, _ = http(m.group(1))
        if code != "200":
            bad("canonical 指向 %s，实测 HTTP %s" % (m.group(1), code))

    # 9) og:image 若用相对路径，文件必须真的在
    import os
    m = re.search(r'<meta property="og:image" content="([^"]+)"', s)
    if m and not m.group(1).startswith("http"):
        if not os.path.exists(os.path.join(root, m.group(1))):
            bad("og:image 指向 %s，但仓库里没有这个文件" % m.group(1))

    # 10) 站内锚点必须存在
    ids = set(re.findall(r'\bid="([^"]+)"', s))
    for a in set(re.findall(r'href="#([^"!][^"]*)"', s)):
        if a not in ids:
            bad("导航里有指向 #%s 的链接，但页面上没有这个 id" % a)

    return s


# --------------------------------------------------------------------------
# 联网补充（没有凭据就如实说「无法判定」）
# --------------------------------------------------------------------------
def check_live(root, s):
    """只问「只有联网才能知道」的东西，并且只在真能判定时才给结论。

    GitCode 的网页是单页应用：对任意路径都返回 200，所以**不能用状态码判可达性** ——
    那会是一条永远为真的空检查。唯一能判定的是 v5 API，而它要求 private-token。
    没有 token 就如实说「无法判定」，不伪装成通过。"""
    token = os.environ.get("GITCODE_TOKEN", "")
    repos = sorted(set(re.findall(r'https://%s/%s/([A-Za-z0-9._-]+)' % (REPO_HOST, OWNER), s)))
    if not repos:
        bad("页面上没有任何一个账号下的仓库地址")
    elif not token:
        cantcheck("未设置 GITCODE_TOKEN：GitCode 网页是 SPA，匿名状态码不可用于判可达；"
                  "仓库存在性需要 v5 API（export GITCODE_TOKEN=...）")
    else:
        for name in repos:
            req = urllib.request.Request(
                "https://%s/api/v5/repos/%s/%s" % (REPO_HOST, OWNER, name),
                headers={"private-token": token, "User-Agent": "check-claims/2"})
            try:
                with urllib.request.urlopen(req, timeout=20) as r:
                    code = r.status
            except urllib.error.HTTPError as e:
                code = e.code
            except Exception:
                cantcheck("查 %s 时网络不可用" % name)
                return
            if code != 200:
                bad("GitCode 上没有 %s/%s（API HTTP %s）—— 卡片指向了一个不存在的仓库"
                    % (OWNER, name, code))

    code, body = http("https://api.npmjs.org/downloads/point/last-month/%s" % NPM_PACKAGE)
    if code != "200":
        cantcheck("npm 下载量查不到（HTTP %s）" % code)
        return
    last_month = json.loads(body).get("downloads", 0)
    m = re.search(r'累计 <b>([\d,]+)</b> 次下载', s)
    if not m:
        cantcheck("页面已不再声明 npm 累计下载量")
        return
    claimed = int(m.group(1).replace(",", ""))
    if claimed < last_month:
        bad("页面写累计 %s 次，但最近 30 天就下载了 %s 次 —— 这个数字落后于现实"
            % (m.group(1), last_month))


# --------------------------------------------------------------------------
# 自检：本脚本必须能失败
# --------------------------------------------------------------------------
CASES = [
    ("卡片数量漂移", "index.html", '以下 11 个项目', '以下 42 个项目', "正文没有写"),
    ("名次徽章乱序", "index.html", '<i class="pc-rank">05</i>', '<i class="pc-rank">09</i>', "名次徽章"),
    ("卡片指向账号外", "index.html", 'href="https://github.com/RevolutionLA-Bot/MPMV"',
     'href="https://github.com/someone/MPMV"', "账号之外"),
    ("筛选计数漂移", "index.html", '工具 <b>02</b>', '工具 <b>07</b>', "筛选 chip"),
    ("chip 匹配不到卡片", "index.html", 'data-filter="tool"', 'data-filter="gaming"', "data-cat=tool"),
    ("ItemList 条目缺失", "index.html", '"position": 11,', '"position": 12,', "position 不是"),
    ("ItemList 名字对不上", "index.html", '"name": "PowerToggle"', '"name": "PowerSwitch"', "同位置卡片叫"),
    ("JSON-LD 语法损坏", "index.html", '"numberOfItems": 11,', 'numberOfItems: 11,', "JSON-LD 解析失败"),
    ("旧域名复活", "index.html", 'href="https://github.com/RevolutionLA-Bot/shijing"',
     'href="https://revolutionla.github.io/shijing"', "已失效地址"),
    ("旧星标数字复活", "index.html",
     '<span class="pc-status mono"><i class="pc-rank">01</i>● 开源插件</span>',
     '<span class="pc-status mono"><i class="pc-rank">01</i>● 开源插件 · 250★</span>',
     "手写 star"),
    ("og:image 指向不存在的文件", "index.html",
     'content="https://revolutionla-bot.github.io/assets/img/og-image.png"',
     'content="assets/img/nope.png"', "仓库里没有这个文件"),
    ("锚点断链", "index.html", '<li><a href="#journey">TRACE</a></li>',
     '<li><a href="#trombone">TRACE</a></li>', "没有这个 id"),
]


def selftest(root):
    import os
    import shutil
    import tempfile
    tmp = tempfile.mkdtemp()
    # 排除体量大且与校验无关的目录：--root 默认是仓库根，但用户可能从别处指过来，
    # 全量 copytree 会在 .pnpm-store / node_modules 这类目录上撞超长路径而崩掉
    # （蓝军复审时在有杂物的目录踩到过，退出码 1 却是「脚本崩了」而非「有不成立」）。
    shutil.copytree(root, os.path.join(tmp, "site"),
                    ignore=shutil.ignore_patterns(
                        ".git", "node_modules", ".pnpm-store", ".venv", "venv",
                        "__pycache__", ".idea", ".vscode", "dist", "build"))
    site = os.path.join(tmp, "site")
    failed = 0
    for label, fname, old, new, expect in CASES:
        p = os.path.join(site, fname)
        orig = open(p, encoding="utf-8").read()
        if old not in orig:
            print("  SKIP  %-28s 页面上已找不到锚点：%r" % (label, old))
            failed += 1
            continue
        open(p, "w", encoding="utf-8").write(orig.replace(old, new, 1))
        del FINDINGS[:]
        del INCONCLUSIVE[:]
        try:
            check_static(site)
        except Exception as e:
            print("  CRASH %-28s %s" % (label, e))
            failed += 1
        else:
            hit = [f for f in FINDINGS if expect in f]
            if hit:
                print("  ok    %-28s -> %s" % (label, hit[0][:70]))
            else:
                print("  FAIL  %-28s 注入错误后没有任何 finding 提到 %r（blind spot）"
                      % (label, expect))
                failed += 1
        open(p, "w", encoding="utf-8").write(orig)
    shutil.rmtree(tmp, ignore_errors=True)
    print("\n自检：%d/%d 通过" % (len(CASES) - failed, len(CASES)))
    return 0 if failed == 0 else 1


def main():
    ap = argparse.ArgumentParser()
    # 默认取脚本所在目录的父目录（即仓库根），这样在任何工作目录下执行
    # `python tools/check-claims.py` 都指向同一个仓库，而不是「当前碰巧在哪」。
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()

    if a.selftest:
        return selftest(a.root)

    s = check_static(a.root)
    if a.live:
        check_live(a.root, s)

    for f in FINDINGS:
        print("不成立  " + f)
    for c in INCONCLUSIVE:
        print("无法判定  " + c)

    if FINDINGS:
        print("\n%d 条不成立" % len(FINDINGS))
        return 1
    if INCONCLUSIVE:
        print("\n静态检查全部成立；%d 条无法判定" % len(INCONCLUSIVE))
        return 2
    print("全部成立")
    return 0


if __name__ == "__main__":
    sys.exit(main())
