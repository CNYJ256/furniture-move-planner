# 可复用命令

从技能目录运行以下命令。正式任务中使用资料解析后生成的 JSON 和用户工作区内的输出路径。预览用 Python 3.10+ 标准库，动画需要 NumPy 和 Shapely。缺依赖时在可用 Python 环境中运行 `python -m pip install -r scripts/requirements.txt`。

## 预览

```text
python -B scripts/move.py preview --floorplan FLOOR.json --furniture ITEM-A.json ITEM-B.json --start-area outside --destination-area ROOM_ID --output preview.html
```

- `--furniture` 可接收多份 JSON，按来源保留各款家具。楼层平面图和门洞在上方，家具尺寸及建议在下方。
- `--allow product|package|both` 控制拆箱和带包装候选。`--upright` 保持资料原始高度轴朝上。
- `--max-height M` 采用沿途已知的最小可用高度。`--clearance M` 是单侧最低余量，门宽初筛给两侧都留出该距离。
- 初筛沿已知、可打开的门洞寻找最宽的可用门链。未标门宽的路线、未定比例的户型和缺三维尺寸的外廓在预览中单独标记。提供给用户的建议应结合转角和已知障碍，门宽初筛本身不检查转弯。
- 交付预览、户型 JSON 和所有家具 JSON。随后请用户选择名称、SKU 或文件编号。多箱家具按逐箱搬运核查。

## 动画

```text
python -B scripts/move.py animate --floorplan FLOOR.json --furniture ITEM-A.json --sku SKU --form package --vertical-axis length --start-area outside --destination-area ROOM_ID --doors DOOR1 DOOR2 --start X Y DEG --goal X Y DEG --output move.html
```

- 选择已确认的家具文件和 SKU。`--form product|package` 指定搬运外廓。多箱用 `--package-id` 分别运行。`--vertical-axis` 是朝上的原始轴，可为 `width`、`depth`、`length`、`height`。
- 以完整箱体可容纳的姿态指定起终点。给经过的室内空间提供 `areas[].point` 作为区域内部点。根据现场或用户要求为门外留出起始空间。可用 `--doors` 指定依次通过的门，省略时选择有净宽记录且最窄门最宽的连通链。
- `--step` 控制平移搜索步长，默认 0.045 m。网格受限或搜索失败时可改起终点、试其他门链、在可用的姿态下调整步长，或用 `--waypoints` 提供自拟路线来替代 `--start/--goal`。
- 模型以地面矩形平移和旋转，沿指定门链逐门穿越。碰撞验证对关键帧之间的运动计算保守距离下界。墙段和门垛按 JSON 厚度参与搜索和间距计算，用户指定的障碍物也参与检查。结果只适用于该户型、姿态和门状态。仅在检验通过后生成 HTML。
- 动画可播放、暂停、拖动进度和跳至关键帧。先检查首尾位置、门洞顺序和动画的实际姿态，再交付。搜索未找到路线时说明搜索范围和输入限制。

## 多家具搬运与摆放

从 skill 目录复制整份 [multi-furniture](../examples/multi-furniture) 到本次工作区。样例包含可直接打开的预览和动画、逐件路线、输入规格及来源文件。在复制出的目录中修改：

1. 替换 `floorplan.json`、`specs/` 与对应的 `sources/`。沿用墙厚、门洞净宽和区域 ID。图中原有家具仅在用户指定时纳入户型障碍物。
2. 编辑 [layout.json](../examples/multi-furniture/layout.json)。`items` 的数组顺序就是搬运顺序，同款多件分别给实例 ID，可以共用规格文件与 SKU。`position` 为成品中心 x、y（米）及宽轴朝向（度），`room` 是目标区域。`form` 和 `vertical_axis` 选择成品或包装及竖直轴。`kind` 控制示意图样式；其他品类使用按尺寸绘制的矩形。
3. 按本次门洞链和落位更新 `waypoints`，角度以搬运外廓长轴为基准。也可移除该项，提供 `start`、`goal` 三元组让脚本搜索。成品直立搬运时将路线终点与摆位对齐。样例中的包装家具均为单箱；遇多箱款，应逐箱规划、保留已到场箱体，待末箱到齐再加入成品外廓。
4. 替换方案标题、设计理由、重点房间与现场假设。按新布局更新或移除样例中的尺寸标注 `dimensions`、窗带 `windows`、通行点 `walking` 和门扇预留区 `door_reserve`。这些坐标属于本次方案。

从 skill 目录运行，命令中的 CASE 替换为复制出的案例路径：

```text
python -B CASE/build.py --skill-dir .
```

脚本重算每段连续运动及已就位家具的占地，生成 `placement.json`、`preview.html` 和 `move.html`。交付时随页保留相对路径下的户型、规格和来源文件。直接复跑内置样例可用 `python -B examples/multi-furniture/build.py`。

## 示例

以下样例采用 ercol 31252 和一款合成宽体沙发，目标为主卧。预览会建议核查 ercol 31252 的包装侧放方案。

```text
python -B scripts/move.py preview --floorplan examples/floorplan.json --furniture examples/sofa.json examples/sofa-wide.json --destination-area master_bedroom --output preview.html
```

用户选定 31252 后，以包装的长轴朝上（占地 1.02 × 0.75 m），运行自动规划。

```text
python -B scripts/move.py animate --floorplan examples/floorplan.json --furniture examples/sofa.json --sku 31252 --form package --vertical-axis length --clearance 0.025 --destination-area master_bedroom --doors d01 d02 --start 8.285 9.69 0 --goal 2.70 2.05 90 --output move.html
```

也可重放并校验样例中的人工关键帧。

```text
python -B scripts/move.py animate --floorplan examples/floorplan.json --furniture examples/sofa.json --sku 31252 --form package --vertical-axis length --clearance 0.025 --destination-area master_bedroom --doors d01 d02 --waypoints examples/route-waypoints.json --output move.html
```
