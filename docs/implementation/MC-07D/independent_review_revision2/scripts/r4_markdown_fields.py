# -*- coding: utf-8 -*-
"""MC-07D-r2 step r4: every descriptive field rendered in report markdown must be inside conserved-validated blocks."""
import ast, json, re

REPO = r"E:\python\code\MultiAgent"
src = open(REPO + r"\agent\commerce\metric_graph.py", encoding="utf-8").read()

# fields rendered from surface.m19 / surface.m10 / surface.m11 in render_metric_markdown (and report node)
md = src[src.index("def render_metric_markdown"):src.index("def metric_report_node")]
m19_used = sorted(set(re.findall(r"s\['m19'\]\['(\w+)'\]", md)) | set(re.findall(r"s\.get\('m19'\)\s*\[\s*'(\w+)'\]", md)) | set(re.findall(r"\(s\.get\('m19'\) or \{\}\)\.get\('(\w+)'\)", md)))
m10_used = sorted(set(re.findall(r"s\['m10'\]\['(\w+)'\]", md)) | set(re.findall(r"s\.get\('m10'\)\s*\[\s*'(\w+)'\]", md)) | set(re.findall(r"\(s\.get\('m10'\) or \{\}\)\.get\('(\w+)'\)", md)))
m11_used = sorted(set(re.findall(r"s\['m11'\]\['(\w+)'\]", md)) | set(re.findall(r"\(s\.get\('m11'\) or \{\}\)\.get\('(\w+)'\)", md)))

# key sets actually conserved-validated by validate_metric_surface expected blocks
val = src[src.index("def validate_metric_surface"):]
m19_val = sorted(set(re.findall(r'"m19"\]\s*=\s*\{"(\w+)"', val)) | set(re.findall(r'expected\["m19"\]\s*=\s*\{([^}]*)\}', val)[0].count('"') * [] if False else re.findall(r'"(\w+)":', re.findall(r'expected\["m19"\]\s*=\s*\{([^}]*)\}', val)[0])))
m10_val = sorted(set(re.findall(r'"(\w+)":', re.findall(r'expected\["m10"\]\s*=\s*\{([^}]*)\}', val)[0])))
m11_val = sorted(set(re.findall(r'"(\w+)":', re.findall(r'expected\["m11"\]\s*=\s*\{([^}]*)\}', val)[0])))

res = {"markdown_m19_fields": m19_used, "validated_m19_keys": m19_val,
       "markdown_m10_fields": m10_used, "validated_m10_keys": m10_val,
       "markdown_m11_fields": m11_used, "validated_m11_keys": m11_val,
       "m19_covered": set(m19_used) <= set(m19_val),
       "m10_covered": set(m10_used) <= set(m10_val),
       "m11_covered": set(m11_used) <= set(m11_val)}

# also: descriptive fields referenced anywhere else in report node (stats/evidence)
report_node = src[src.index("def metric_report_node"):]
extra_refs = sorted(set(re.findall(r'surface\.get\("m(19|10|11)"\)\.get\("(\w+)"\)', report_node)))
res["report_node_other_desc_refs"] = ["m%s.%s" % (a, b) for a, b in extra_refs]

ok = res["m19_covered"] and res["m10_covered"] and res["m11_covered"]
with open(r".\revision2\results\r4_markdown_fields.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
print("markdown m19 fields:", m19_used, "covered:", res["m19_covered"])
print("markdown m10 fields:", m10_used, "covered:", res["m10_covered"])
print("markdown m11 fields:", m11_used, "covered:", res["m11_covered"])
print("validated keys m19:", m19_val, "| m10:", m10_val, "| m11:", m11_val)
print("ALL_DESC_FIELDS_CONSERVED_COVERED:", ok)
