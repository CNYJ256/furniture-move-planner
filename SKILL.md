---
name: furniture-move-planner
description: Parse a floor plan and one or more furniture specification files into separate JSON files, show a stacked HTML preview with fit recommendations, and plan and animate moving the user's chosen item through doorways. Use for 家具能否搬入、户型与家具解析、家具选型或搬运路线动画.
---

# 家具搬运规划

先生成资料预览和选型建议，等用户选定家具，再生成有平移和必要旋转的二维搬运动画。HTML 为可离线打开的单文件。

1. **解析。** 读取户型、每份家具资料和用户的起终点、拆装、摆放、净空等约束。按 [提取提示词](references/workflow-prompts.md#提取提示词) 提取一份户型 JSON 和每份家具资料各一份 JSON，字段见 [数据约定](references/data-format.md)。校准图纸比例，保留估算来源，核对门宽、边界和房间连通关系。家具规格中的产品与包装分别记录。
2. **预览并询问。** 运行 [preview 命令](references/commands.md#预览) 生成一份 HTML，顶部显示户型、门洞和净宽，下面按件显示产品和包装三维尺寸及建议。门宽初筛通过只说明有相应的门洞链，转弯通过须有碰撞检查证据。交付 JSON、预览和建议，用 SKU 或名称问用户选哪一件，并等待选择。用户已指定家具或明确委托选定时，直接进入下一步。
3. **计算与动画。** 按 [规划提示词](references/workflow-prompts.md#规划提示词) 为选定家具挑选用户允许的产品或包装姿态、门洞链和起终点。用 [animate 命令](references/commands.md#动画) 搜索路线或验证自拟关键帧。检查动画插值经过的全部姿态、门洞穿越顺序、起终点所属空间和最小间距。交付动画 HTML，说明选用的姿态、模型局限和未核实的尺寸。搜索未找到路线时可调整入口和终点、改试允许的姿态或替代门洞链。没有通过碰撞检查的路线时，报告具体限制。

[示例命令](references/commands.md#示例) 可直接运行。样例数据在 [examples](examples)，CLI 在 [move.py](scripts/move.py)，规划和模板分别在 [geometry.py](scripts/geometry.py) 与 [assets](assets)。
