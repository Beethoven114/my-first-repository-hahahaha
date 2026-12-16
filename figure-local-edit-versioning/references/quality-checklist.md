# 局部修改与连续版本保护 · 质量自检清单（references）

提交/交付前逐项自查。每一项要么通过，要么在 `result.json` 的 `limits`/`uncertainty` 如实说明。

## 1. 输入与边界

- [ ] 已读 `/input/case.json`、`/input/task.md`，拿到 `case_id`、底图版本、目标对象、修改说明、保护范围。
- [ ] 目标元素已定位；未定位不猜。

## 2. 只改目标

- [ ] 只改指定元素的指定属性（颜色/材质/形状属性/素材）。
- [ ] 未连带改其它元素。
- [ ] 未凭空捏造/恢复原图不存在的实验细节。

## 3. 保护范围

- [ ] 保护范围精确到三类：target / protected / 其他元素（默认也保护）。
- [ ] 保护元素改后逐字节核对，被动即中止（退出码 3）。
- [ ] 保护核对结果 `protected_verified=true` 才产出。

## 4. 连续版本

- [ ] 每轮基于指定底图（base 显式，默认取最新）。
- [ ] 前几轮已确认修改完整继承。
- [ ] 版本号递增，versions.json 记录 version/base/note/changes。
- [ ] 多轮依赖关系清晰，未在一轮内夹带多对象改动。

## 5. diff 与回退

- [ ] `vN/diff.json` 记录目标 before/after（before 为 null 如实记）+ 保护核对。
- [ ] 支持 `--base N` 回退/分叉。

## 6. result.json 与产物

- [ ] `result.json` 含 `case_id` 与 `output_contract` 全部字段。
- [ ] `evidence`/`uncertainty`/`changes`/`limits` 齐全，结论可回定位（元素 id/属性）。
- [ ] 脚本 result.json 骨架与 diff.json/versions.json 数字一致。
- [ ] 产物写入 `/app/output/`（versions/vN/figure.svg、versions.json、diff.json、result.json）。

## 7. 脚本实测

- [ ] `version_edit.py` 实测通过：两轮连续修改、保护核对、diff、版本链、`--base` 回退、被动退出码 3、产出 result.json。

## 8. 红线

- [ ] 未改保护区域、未凭空恢复实验细节。
- [ ] 未提交预制答案。
