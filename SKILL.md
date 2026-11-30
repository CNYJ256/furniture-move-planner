---
name: furniture-move-planner
description: Extract wall thickness and furniture specifications, preview fit, and animate single-item moves or sequential multi-furniture placement. Use for 家具能否搬入、家具选型、多件家具搬运顺序、房间摆放规划和搬运动画.
---

# 家具搬运规划

用户要求多件家具都搬入、规划先后顺序或安排整屋摆放时，直接复制[多家具摆放样例](examples/multi-furniture)到本次工作目录，在该模板上修改并重新计算。见[复用步骤](references/commands.md#多家具搬运与摆放)、[样例预览](examples/multi-furniture/preview.html)与[连续动画](examples/multi-furniture/move.html)。为每件实物安排目标房间、位置和朝向，每件就位后，把成品外廓加入后续搬运的障碍物。交付最终布局、进场顺序、逐件间距与可播放的 HTML。

用户提供多款家具供比较选型时，按下面的预览、选定和搬运流程进行。

1. **解析。** 读取户型、每份家具资料和用户的起终点、拆装、摆放、净空等约束。按 [提取提示词](references/workflow-prompts.md#提取提示词) 提取一份户型 JSON 和每份家具资料各一份 JSON，字段见 [数据约定](references/data-format.md)。校准图纸比例，保留估算来源，记录各段墙中心线及全厚 `thickness_m`，按标注或比例量取；门洞记录所在墙厚。默认仅提取户型结构，只有用户明确要求时才把图中家具写入户型 JSON 并参与计算。家具规格中的产品与包装分别记录。
2. **预览并询问。** 运行 [preview 命令](references/commands.md#预览) 生成一份 HTML，顶部显示户型、门洞和净宽，下面按件显示产品和包装三维尺寸及建议。门宽初筛通过只说明有相应的门洞链，转弯通过须有碰撞检查证据。交付 JSON、预览和建议，用 SKU 或名称问用户选哪一件，并等待选择。用户已指定家具或明确委托选定时，直接进入下一步。
3. **计算与动画。** 按 [规划提示词](references/workflow-prompts.md#规划提示词) 为选定家具挑选用户允许的产品或包装姿态、门洞链和起终点。用 [animate 命令](references/commands.md#动画) 搜索路线或验证自拟关键帧。按实体墙面和门垛检查动画插值经过的全部姿态、门洞穿越顺序、起终点所属空间和最小间距。交付动画 HTML，说明选用的姿态、模型局限和未核实的尺寸。搜索未找到路线时可调整入口和终点、改试允许的姿态或替代门洞链。没有通过碰撞检查的路线时，报告具体限制。

[示例命令](references/commands.md#示例) 可直接运行。样例数据在 [examples](examples)，CLI 在 [move.py](scripts/move.py)，规划和模板分别在 [geometry.py](scripts/geometry.py) 与 [assets](assets)。
