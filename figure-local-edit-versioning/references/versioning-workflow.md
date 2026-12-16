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

## B. 保护范围精确化（哪些区域不动）

1. **三类区域**：
   - `target`：唯一允许改动的元素，只改 `edit.changes`/`edit.asset` 指定的属性。
   - `protected`：显式列出的保护元素，改后**逐字节**核对。
   - `其他元素`：未列出的所有元素**同样不得改动**——即使 `protected` 为空，也默认保护「目标元素以外的全部内容」。
2. **默认保护策略**：`protected` 未给出时，脚本/流程仍须保证非目标元素字节不变，并在 `limits` 说明采用了默认保护。
3. **保护粒度**：颜色（fill/stroke）、形状（rx/ry/线宽/透明度）、素材（href）、文字、层级结构都在保护范围内；任何一项变化即算被动。
4. **保护核对**：改前 `etree.tostring` 快照 → 改后重新序列化 → 逐字节比对；任一不一致 → 退出码 3，不产出新版本，报告被动元素。

---

## C. 多轮版本依赖（每轮基于哪版底图）

1. **版本链**：v0=原图；第 k 轮新版本号 = 上轮 +1，`base` 显式记本轮底图版本。
2. **默认取最新**：不指定 `--base` 时基于当前最新版本续改。
3. **指定底图**：`--base N` 明确基于第 N 版；前 N 版已确认修改完整继承，N 版之后的改动不继承。
4. **回退**：`--base k`（k < 最新）从第 k 版重新改，产生新版本；原最新版保留在链中。
5. **分叉**：同一 base 改不同目标产生并列版本（base 相同、version 递增），链保持可审计。
6. **每轮只改一处**：一轮只允许一个 target；多轮连续时逐轮推进，不在一轮内夹带多对象改动。

---

## D. 版本链结构（versions.json）

```json
{
  "versions": [
    {"version": 0, "base": null, "note": "initial", "file": "v0/figure.svg", "changes": []},
    {"version": 1, "base": 0, "note": "…", "file": "v1/figure.svg",
     "changes": {"target": "node2", "before": {}, "after": {}}}
  ]
}
```

- `version` 递增；`base` 指向本轮底图版本。
- 每版一个 `vN/figure.svg` + `vN/diff.json`。

---

## E. 修改前后对照与 diff.json

```json
{
  "base_version": 1, "version": 2,
  "diff": {"target": "node1", "before": {"fill": "#1f77b4"}, "after": {"fill": "#9467bd"}, "asset": null},
  "protected": ["node2", "edge1", "bg"],
  "protected_verified": true,
  "note": "…"
}
```

- `before`/`after`：目标元素被改属性的旧值/新值（`before` 为 null 表示原无该属性）。
- `asset`：素材替换的 before/after href。
- **修改前后对照**：每轮产出「before → after」对照（diff.json + result.json.changes），可直接核对该轮只改了目标、其他未动。
- `protected_verified` 必须为 true 才产出。

---

## F. 红线

- 每轮只改一处；不连带改其它元素。
- **不凭空恢复/添加原图中不存在的实验细节**：只落实 `edit` 明确给的修改；颜色/材质/形状/素材均以输入为准，不得自行「补全」或「美化」出原图没有的内容。
- 保护核对不过绝不产出新版本。
- 保护范围未显式给出时，默认保护非目标元素并在 `limits` 说明。
