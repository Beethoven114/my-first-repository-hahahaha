# 关系图箭头校正与版面重排 · 布局规则（references）

本文件是 `SKILL.md` 第 4 节的展开。运行时一律以 `/input` 的节点/关系清单与目标版面为准。

---

## A. 关系清单规范结构（spec.json）

```json
{
  "direction": "LR",
  "nodes": [{"id": "A", "label": "酶 A", "shape": "rect|ellipse|circle"}],
  "edges": [{"from": "A", "to": "B", "type": "arrow|bar|plain", "label": "激活"}]
}
```

- `direction`：`LR`（左→右横版）/ `TB`（上→下竖版）。
- `edges[].type`：`arrow`=普通/激活三角箭头；`bar`=抑制平头（⊥）；`plain`=无箭头连线。

---

## B. 箭头含义映射

| 输入含义 | type | 图面 |
|---|---|---|
| 激活/促进/正向 | arrow | 实心三角箭头 |
| 抑制/阻断/负向 | bar | 平头（⊥） |
| 绑定/转化/无方向 | plain | 无线头线段 |
| 双向 | 两条反向边 | 双向箭头 |

箭头头指向 `to`、尾在 `from`；`orient="auto-start-reverse"` 保证 marker 随方向自动转向。

---

## C. 布局规则

1. **层级**：拓扑排序（Kahn）→ 最长路径定 rank；环用稳定顺序兜底 + 标注。
2. **横版 LR**：rank 是列（x），同列节点纵向均布；**竖版 TB**：rank 是行（y），同行节点横向均布。
3. **间距**：同层节点间距 ≥ `GAP_Y`（88px），层间距 ≥ `GAP_X`（140px）。
4. **节点宽**：按标签长度估计（CJK 每字 13px、拉丁每字 7.5px），最小 96px；不截断标签。
5. **画布**：按节点包围盒 + 46px padding 计算，保证无裁剪。
6. **连线**：先画边再画点（边在节点下层）；从源节点边界到目标节点边界，不穿过无关节点。

---

## D. 校验（checks.json）

```json
{
  "n_nodes": 4, "n_edges": 3,
  "duplicate_ids": [],
  "dangling_edges": [{"edge": {...}, "missing": ["X"]}]
}
```

- 悬空边（from/to 不在 nodes）→ `status=partial`，回输入核对。
- 重复 id、环 → 标注，不删改。

---

## E. 修改记录（changes）

图与清单不一致时，每条记录 `{from: 图中旧连线, to: 清单正确连线, reason: 按清单修正}`；布局改动（横→竖、移位）也记录。**不改变关系语义，不删除节点/标签/关系。**
