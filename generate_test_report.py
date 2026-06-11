"""
generate_test_report.py — 从 test_result_guiren.json 生成可视化测试报告。
"""
import json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

d = json.load(open("E:/AI小说/test_result_guiren.json", "r", encoding="utf-8"))

lines = []
lines.append("=" * 70)
lines.append("五层拆解体系测试报告 —《贵人》前200K字符（3 chunk + synthesis）")
lines.append("=" * 70)
lines.append("")

# 1. Core Intent
ci = d.get("core_intent", {})
lines.append("【第一层：核心层】")
lines.append(f"  立意: {ci.get('thesis', 'N/A')}")
lines.append(f"  核心锚点: {ci.get('anchor', 'N/A')[:120]}...")
lines.append(f"  价值观: {ci.get('value_core', 'N/A')[:100]}")
lines.append("")

# 2. Skeleton
sk = d.get("skeleton", {})
lines.append("【第二层：骨架层】")
lines.append(f"  结构类型: {sk.get('structure_type', 'N/A')}")
acts = sk.get("act_breakdown", [])
if acts:
    lines.append(f"  幕次划分 ({len(acts)}幕):")
    for a in acts:
        if isinstance(a, dict):
            lines.append(f"    - {a.get('act', '')} [{a.get('position', '')}]: {a.get('function', '')[:80]}")
        else:
            lines.append(f"    - {str(a)[:100]}")
pac = sk.get("pacing", {})
if isinstance(pac, dict):
    lines.append(f"  节奏: {pac.get('rhythm_pattern', 'N/A')}")
else:
    lines.append(f"  节奏: {str(pac)[:100]}")
lines.append(f"  钩子节点: {len(sk.get('hook_nodes', []))}个")
lines.append(f"  段落功能: {len(sk.get('paragraph_functions', []))}个")
ps = sk.get("portable_structure", "")
if ps:
    lines.append(f"  可复用骨架: {ps[:150]}...")
lines.append("")

# 3. Content Layer
cl = d.get("content_layer", {})
chars = cl.get("characters", [])
lines.append("【第三层：内容层】")
lines.append(f"  人物 ({len(chars)}个):")
for c in chars[:10]:
    name = c.get("name", c.get("character", "???"))
    role = c.get("role", "")
    lines.append(f"    - {name} ({role}): {c.get('motivation', c.get('动机', ''))[:60]}")
cd = cl.get("conflict_design", {})
if cd:
    lines.append(f"  核心冲突: {cd.get('core_conflict', 'N/A')[:100]}")
lines.append(f"  爽点/虐点: {len(cl.get('satisfaction_nodes', []))}个")
lines.append(f"  伏笔: {len(cl.get('foreshadowing', []))}个")
lines.append("")

# 4. Expression Layer
el = d.get("expression_layer", {})
lines.append("【第四层：修饰层】")
sp = el.get("sentence_patterns", [])
if sp:
    lines.append(f"  句式模式: {', '.join(sp[:5])}")
rh = el.get("rhetoric", [])
if rh:
    lines.append(f"  修辞手法 ({len(rh)}个): {', '.join(r.get('device', '') for r in rh[:5])}")
kp = el.get("key_phrases", [])
if kp:
    lines.append(f"  金句 ({len(kp)}条):")
    for k in kp[:5]:
        lines.append(f"    - 「{k.get('text', '')[:40]}」")
sa = el.get("style_adaptation", "")
if sa:
    lines.append(f"  风格适配: {sa[:100]}...")
lines.append("")

# 5. Special Analysis
lines.append("【专项分析】")
oa = d.get("opening_analysis", {})
if isinstance(oa, dict):
    lines.append(f"  开篇分析: {oa.get('hook_type', oa.get('综合开篇', 'N/A'))[:80]}")
cs = d.get("core_setting", {})
if isinstance(cs, dict):
    lines.append(f"  核心设定: {cs.get('type', 'N/A')} - {cs.get('core_fantasy', 'N/A')[:80]}")
cr = d.get("commercial_rhythm", {})
if isinstance(cr, dict):
    lines.append(f"  商业节奏: 高潮间隔 {cr.get('climax_density', 'N/A')}")
lines.append("")

# 6. Portable Framework
pfs = d.get("portable_framework", [])
lines.append("【最终产出：可复用创作范式】")
lines.append(f"  共 {len(pfs)} 条")
for i, pf in enumerate(pfs, 1):
    pat = pf.get("pattern", pf.get("framework", pf.get("范式", "???")))
    desc = pf.get("description", pf.get("用法", ""))[:80]
    lines.append(f"  {i:2d}. [{pat}] {desc}")

# 7. Stats
lines.append("")
lines.append("=" * 70)
lines.append("数据统计:")
lines.append(f"  总chunk数: {d.get('_chunk_count', 'N/A')}")
lines.append(f"  已合成: {d.get('_synthesized', False)}")
lines.append(f"  portable_framework: {len(pfs)}条")
lines.append(f"  characters: {len(chars)}人")
lines.append(f"  hook_nodes: {len(sk.get('hook_nodes', []))}个")
lines.append(f"  paragraph_functions: {len(sk.get('paragraph_functions', []))}个")
lines.append(f"  satisfaction_nodes: {len(cl.get('satisfaction_nodes', []))}个")
lines.append(f"  foreshadowing: {len(cl.get('foreshadowing', []))}个")
lines.append(f"  key_phrases: {len(el.get('key_phrases', []))}条")
lines.append("=" * 70)

report = "\n".join(lines)
print(report)

# Save
with open("E:/AI小说/test_report_guiren.txt", "w", encoding="utf-8") as f:
    f.write(report)
print("\n报告已保存到: E:/AI小说/test_report_guiren.txt")
