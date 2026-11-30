# 数据约定

[户型示例](../examples/floorplan.json) 和 [家具示例](../examples/sofa.json) 与此前交付的数据兼容。ID 在所属文件内唯一。

## 户型 JSON

| 字段 | 约定 |
|---|---|
| schema_version | 字符串，当前为 "1.0" |
| coordinate_system | `unit` 为 `m`、`px` 或 `unknown`，`origin`、`x_axis`、`y_axis`、`scale_source` 说明坐标系。动画要求米制、x 向右且 y 向下 |
| walls[] | `id`、`start: [x,y]`、`end: [x,y]`（中心线端点）、`thickness_m`（全厚，米）。厚度变化处拆段，标注或图估依据写入 `validation_notes`。未校准或无法估算时填 null 并说明；旧数据缺省或为 0 时沿用边界线 |
| doors[] | `id`、`opening_start`、`opening_end`、`clear_width_m`、`connects: [区域ID,区域ID]`，`wall_thickness_m` 为门洞所在墙的全厚，决定净开口两侧门垛的进深。可用 `type: hinged/sliding/open_passage` 与 `state_for_planning: fully_open/closed/blocked` |
| doors[].clear_start / clear_end | 可选，必须成对，位于几何门洞上且间距等于净宽。省略时工具在几何开口居中取净宽 |
| areas[] | 推荐，`id`、`name`、`point: [x,y]`。`point` 必须在对应区域内部。用 `outside` 指入户门外 |
| obstacles[] | 可选，`id` 与 `polygon: [[x,y],...]`，与户型同单位的简单多边形；图中家具仅在用户明确要求时录入 |
| validation_notes[] | 标注比例依据、推断、需现场核实的值。`status` 可标记估算状态 |

门洞的几何长度和净宽可以不同。工具把门洞剩余部分视为阻挡。`clear_width_m: null` 表示未核实。未校准比例的户型可预览，不能用于米制选型。所有房间以墙与门洞线共同封闭。

## 家具 JSON

| 字段 | 约定 |
|---|---|
| dimension_unit | `cm`、`mm` 或 `m`，适用于此文件内的外廓尺寸 |
| source | 可含 `file`、`page` 等定位 |
| items[] | `sku`、`name`，可含 `brand`、`source` 和备注 |
| items[].product_dimensions | `width`、`depth` 或 `length`、`height` |
| items[].package_dimensions | 单箱时填 `width`、`length` 或 `depth`、`height` |
| items[].packages[] | 多箱时每箱含 `id`、`dimensions`，原表标明数量时按实际箱数建独立 ID |

尺寸值为正数或 null。允许整组尺寸为 null。保留原表轴名称和顺序。`height` 指原表直立状态的高度。选用其他轴朝上时，用剩余两轴计算占地。多箱家具的包装方案通过初筛意味着每箱均有通过的门洞链。

## 关键帧 JSON

可选的 `--waypoints` 输入是 `[[x, y, 平面角度], ...]`，坐标单位米、角度单位度，0° 指长边沿 x 轴，正角度随 y 向下旋转。数组含起点、终点和必要的中间姿态。见 [关键帧示例](../examples/route-waypoints.json)。脚本会按线性平移和旋转验证整段路径。
