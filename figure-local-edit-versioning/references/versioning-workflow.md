# 局部修改与连续版本保护 · 版本工作流（references）

本文件是 `SKILL.md` 第 4 节的展开。运行时一律以 `/input` 的底图版本、目标对象、修改说明与保护范围为准。

---

## A. 修改类型与 edit.json

| 修改类型 | edit 字段 | 说明 |
|---|---|---|
| 颜色 | `changes: {"fill": "#..", "stroke": "#.."}` | 只改目标元素 fill/stroke |
| 材质/素材 | `asset: "assets/rough.svg"` | 替换目标 `<image>`/`<use>` 的 href |
| 形状属性 | `changes: {"rx": 8, "stroke-width": 3, "opacity": 0.8}` | 改 rx/ry/线宽/透明度 |
| 保护范围 | `protected: ["id1", "id2"]` | 改后字节级核对不变 |

```json
{
  "edit": {"target": "node2", "changes": {"fill": "#ff0000", "stroke": "#990000"}},
  "protected": ["node1", "edge1", "bg"],
  "note": "round 1: node2 -> red"
}
```

---

## B. 版本链结构（versions.json）

```json
{
  "versions": [
    {"version": 0, "base": null, "note": "initial", "file": "v0/figure.svg", "changes": []},
    {"version": 1, "base": 0, "note": "…", "file": "v1/figure.svg", "changes": {"target": "node2", "before": {}, "after": {}}}
  ]
}
```

- `version` 递增；`base` 指向本轮底图版本。
- 每版一个 `vN/figure.svg` + `vN/diff.json`。

---

## C. 保护核对（硬性）

1. 修改前对每个 `protected` 元素 `etree.tostring` 序列化快照。
2. 修改后重新序列化并**逐字节比对**。
3. 任一不一致 → 退出码 3，不写新版本，报告被动元素。

---

## D. 回退与分叉

- `--base N`：新版本从第 N 版派生（默认 latest）。
- 回退 = 指定更早的 base 重改；前 N 版内容完整继承。
- 分叉 = 从同一 base 改不同目标，产生并列版本（记录里 base 相同、version 递增）。

---

## E. diff.json

```json
{
  "base_version": 1, "version": 2,
  "diff": {"target": "node1", "before": {"fill": "#1f77b4"}, "after": {"fill": "#9467bd"}, "asset": null},
  "protected": ["node2", "edge1", "bg"],
  "protected_verified": true,
  "note": "…"
}
```

`before`/`after` 是目标元素被改属性的旧值/新值；`protected_verified` 必须为 true 才产出。

---

## F. 红线

- 每轮只改一处；不连带改其它元素。
- 不凭空恢复原图不存在的实验细节。
- 保护核对不过绝不产出新版本。
