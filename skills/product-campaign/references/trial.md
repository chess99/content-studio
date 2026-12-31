# 一次小规模试跑

下面是虚构的产品组合、测试输入和观测数据。两个例子都能在装有 Python 3 的终端中直接运行，只用标准库，不读写文件，不连接平台。

## 先选哪个项目

假设你维护两款给活动组织者用的工具。报名表检查器能本地试用，胸牌排版器的打印样张还没核过。第一次只有时间认真演示一个。先选报名表，试「重复报名只保留第一条，会把 007 和 7 算成一个人吗？」。胸牌排版等到能拿尺子核对实物尺寸再拍。两款工具能否传递同一份名单，留到实际导入后再决定。

用下面的极简实现检查这一期的承诺。实际项目应把相同样本交给真实产品，再打开它输出的文件做同样的断言。

```sh
python3 - <<'PY'
import csv, io

source = "编号,场次\n007,上午\n7,下午\n007,晚上\n023,上午\n"
first = {}
for row in csv.DictReader(io.StringIO(source)):
    first.setdefault(row["编号"], row["场次"])

out = io.StringIO()
csv.writer(out).writerows(first.items())
result = list(csv.reader(io.StringIO(out.getvalue())))
assert result == [["007", "上午"], ["7", "下午"], ["023", "上午"]]
print(out.getvalue(), end="")
PY
```

输出三行。两个外观相似的编号都在，第二条 007 没留下。这个例子按原始字符串区分编号，只保留首次场次。它无法判断哪条报名才是当事人的真实意愿。把这个限制讲清，能引出下一次选择。

## 同一问题如何延续

- **首条**在画面里同时留住 007 和 7。让观众先猜输出行数，再看实际结果，最后问「改过场次时，你们保留第一次还是最后一次？」。若只能展示代码，就说清这是代码实验。
- **同周**把两条同号记录怎样取舍做成可查的对照图。教程页给可复制输入、期望结果和适用版本。若用 Shorts 演示，先确认账号能否关联本频道教程，再复验手机到桌面的路径。
- **下次回访**看反馈到底集中在「如何保留最后一次」「表格软件把 007 改成 7」还是「打印时编号消失」。前者是选择规则，中间要复测另一款软件，后者才值得接到胸牌项目。没有反馈时先自行复测一次导入，留好结果，暂缓扩拍。

## 观察到什么会改计划

假设获准的匿名统计系统已经给出同一项目、同渠道、同版本、发布后七天内的会话事件。以下代号都为虚构。把「完成」限定为同一次到达后成功生成结果，下载点击单列。

```sh
python3 - <<'PY'
def summarize(events):
    visits, completed = set(), set()
    clicks = 0
    for session, event in events:
        if event == "进入示例":
            visits.add(session)
        elif session in visits and event == "生成成功":
            completed.add(session)
        elif session in visits and event == "点击下载":
            clicks += 1
    share = f"{len(completed) / len(visits):.0%}" if visits else "不可算"
    return len(visits), len(completed), clicks, share

sample = [
    ("A", "进入示例"), ("A", "生成成功"), ("A", "生成成功"),
    ("A", "点击下载"), ("A", "点击下载"), ("B", "进入示例"),
    ("C", "生成成功"),
]
assert summarize(sample) == (2, 1, 2, "50%")
assert summarize([]) == (0, 0, 0, "不可算")
print(summarize(sample))
PY
```

这个例子假设数据完整且按时间排列。只有 A 和 B 在可归因的到达会话内。A 生成两次算一个完成会话，点击两次按两次记。C 没有匹配的入口事件，先查来源。两次到达太少，下一步检查入口和失败条件，保留基线。若后台只有汇总点击，记录能看到的数值，完成比例留空。不要为了算出一个比例新收集名单或个人标识。
