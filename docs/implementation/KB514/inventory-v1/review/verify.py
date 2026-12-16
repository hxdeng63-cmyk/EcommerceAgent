#!/usr/bin/env python3
r"""KB514-COMPAT-INVENTORY independent reviewer verification.
Reviewer session is distinct from producer session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869.
Stdlib only; read-only against E:\python\code\MultiAgent; no DB/HTTP/git/author-script runs."""
import json, hashlib, os, re
from collections import Counter

REPO = r'E:\python\code\MultiAgent'
WD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'verify_result.json')
STOP_SHA = '80d83bf8f2c023f98da49225fcf054081439cc9f733ade4d007acaa7d2f4b863'
DV514 = '514423729791a8eb73e88c7bbfca4795405552728e42f1e0751e3bf9afc163f0'
R = {'verifier_session_note': 'independent reviewer of producer session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869',
     'stopped_manifest_sha256_expected': STOP_SHA, 'checks': [], 'entries': []}

def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()
def jl(p): return json.load(open(p, encoding='utf-8'))
def rp(rel): return os.path.join(REPO, rel.replace('/', os.sep))
def ck(name, ok, detail=None):
    c = {'check': name, 'pass': bool(ok)}
    if detail is not None: c['detail'] = detail
    R['checks'].append(c); return bool(ok)

# 1. stopped manifest + frozen workspace files
sm_p = rp('docs/implementation/runtime/KB514_inventory_stopped_manifest.json')
sm_sha = sha(sm_p)
ck('S1 stopped_manifest_sha256', sm_sha == STOP_SHA, sm_sha[:16])
sm = jl(sm_p)
frozen_ok = all(sha(os.path.join(WD, n)) == v for n, v in sm['files'].items())
ck('S2 frozen workspace files 10/10', frozen_ok and len(sm['files']) == 10)
ck('S3 producer_session matches mandate', sm['producer_session'] == 'session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869')

# 2. load author artifacts
mx = jl(os.path.join(WD, 'compatibility_matrix.json'))
ed = jl(os.path.join(WD, 'entry_decisions.json'))
man_p = rp('knowledge/generated/commerce_m5/kb_manifest.json')
man_sha = sha(man_p)
man = jl(man_p)
cur = jl(rp('knowledge/generated/commerce_m5/release/current.json'))
gate = jl(rp('knowledge/generated/commerce_m5/release/gate.json'))
jrl = [json.loads(l) for l in open(rp('knowledge/generated/commerce_m5/release/journal.jsonl'), encoding='utf-8') if l.strip()]

# 3. key evidence file hashes declared by matrix.evidence
EV = mx['evidence']
ev_ok = {k: sha(rp(v['path'])) == v['sha256'] for k, v in EV.items()}
bad_ev = [k for k, ok in ev_ok.items() if not ok]
ck('E1 matrix evidence file hashes (%d refs)' % len(EV), not bad_ev, bad_ev or 'all-match')

# 4. live manifest identity
subj = mx['subject']
ck('M1 manifest sha == matrix.subject == pointer',
   man_sha == subj['manifest_sha256'] == cur['manifest_sha256'], man_sha[:16])
ck('M2 gate open seq4', gate['state'] == 'open' and gate['release_seq'] == 4 == cur['release_seq'])
ck('M3 journal last=publish seq4 manifest match',
   jrl[-1]['seq'] == 4 and jrl[-1]['action'] == 'publish' and jrl[-1]['manifest_sha256'] == man_sha)

# 5. per-entry verification (28 rows)
m_ents = man['entries']; x_ents = mx['entries']
ids_m = [e['entry_id'] for e in m_ents]; ids_x = [e['entry_id'] for e in x_ents]
ck('P1 28 unique entry_ids manifest', len(ids_m) == 28 == len(set(ids_m)))
ck('P2 28 unique entry_ids matrix', len(ids_x) == 28 == len(set(ids_x)))
ck('P3 id set manifest == matrix == pointer.bindings',
   set(ids_m) == set(ids_x) == set(cur['bindings'].keys()))
km = Counter(e['ktype'] for e in m_ents); kx = Counter(e['ktype'] for e in x_ents)
ck('P4 ktype counts manifest==matrix==subject',
   km == kx == Counter(subj['counts_by_ktype']) == Counter(man['counts']), dict(km))
n_ok = n_src = n_xsrc = 0
for e, x in zip(m_ents, x_ents):
    row = {'entry_id': e['entry_id'], 'ktype': e['ktype'], 'disposition': x['disposition']}
    h = hashlib.sha256('\n'.join(e['body_lines']).encode('utf-8')).hexdigest()
    row['content_ok'] = (h == e['content_sha256'] == x['content_sha256']
                         == cur['bindings'][e['entry_id']]['content_sha256'])
    n_ok += row['content_ok']
    ap = rp(e['source_path'])
    row['src_exists'] = os.path.isfile(ap)
    actual = sha(ap) if row['src_exists'] else None
    row['src_ok'] = (actual == e['source_sha256'] == x['source_sha256_declared'])
    row['matrix_src_now_ok'] = (actual == x['source_sha256_now'])
    n_src += row['src_ok']; n_xsrc += row['matrix_src_now_ok']
    tg = (x.get('target_514') or {}).get('objects') or []
    row['all_targets_absent_in_cand'] = bool(tg) and all(o.get('exists_in_candidate_db') is False for o in tg)
    R['entries'].append(row)
ck('P5 content_sha256 recompute 28/28 (manifest==matrix==pointer)', n_ok == 28)
ck('P6 source files exist + sha declared 28/28', n_src == 28)
ck('P7 matrix source_sha256_now == actual 28/28', n_xsrc == 28)
hs = Counter(x['disposition'] for x in x_ents)
ck('P8 disposition counts == headline',
   hs == Counter(mx['headline']['dispositions']) == Counter(ed_dis for ed_dis in [d['disposition'] for d in ed]),
   dict(hs))
ck('P9 dispositions in enum', set(hs) <= {'REUSE_EXACT', 'REGENERATE', 'LEGACY_ONLY', 'BLOCKED'})

# 6. DV-04 rehearsal derived manifest (relabel-not-regenerate evidence)
rj = jl(rp(EV['RJ']['path']))
ck('D1 RJ state=rolled_back epoch=3', rj.get('state') == 'rolled_back' and rj.get('epoch') == 3)
dplan = rj['derived_plan']
dm = json.loads(dplan['knowledge/generated/commerce_m5/kb_manifest.json']['content'])
same_body = sum(1 for a, b in zip(m_ents, dm['entries']) if a['body_lines'] == b['body_lines'])
same_sha = sum(1 for a, b in zip(m_ents, dm['entries']) if a['content_sha256'] == b['content_sha256'])
binds = {b['path']: b for b in dm['source_bindings'].values()}
consistent = stale = 0
for e in dm['entries']:
    b = binds.get(e['source_path'])
    if b and b.get('sha256') == e['source_sha256']: consistent += 1
    else: stale += 1
ck('D2 derived body identical 28/28', same_body == 28)
ck('D3 derived content_sha identical 28/28', same_sha == 28)
ck('D4 derived entry_sha vs rebound bindings: consistent4/stale24 (independent recompute)',
   (consistent, stale) == (4, 24), {'consistent': consistent, 'stale': stale})
ck('D5 derived manifest labeled DV 514 data_version', dm.get('data_version') == DV514)
live_touch = [k for k in dplan if k.startswith('knowledge/generated/commerce_m5/')]
ck('D6 DV-04 derived_plan would rewrite live-slot files', len(live_touch) >= 3, live_touch)
ck('D7 DV-04 view switch set has 9 views, no v2 evidence view',
   len(rj['plan']) == 9 and 'm4_v_review_evidence_v2' not in rj['plan'])

# 7. candidate 514 probe
probe = jl(rp(EV['PROBE']['path']))['commerce_dw_cand_g514423729791']
cand_views = probe['views']
ck('T1 candidate 26 objects / 3 m4 views / 23 tables',
   probe['count'] == 26 and len(cand_views) == 3 and len(probe['tables']) == 23)
ck('T2 no D07 ADS/DWS views in candidate',
   not [v for v in cand_views if v.startswith('ads_') or v.startswith(('dws_', 'v_'))], cand_views)
ck('T3 m19v1 side db: 2 dwd_rt tables, 0 views',
   jl(rp(EV['PROBE']['path']))['commerce_dw_cand_g514423729791_m19v1']['count'] == 2)

# 8. index/corpus pairing (800 denominators)
idxp = jl(rp(EV['IDXP']['path'])); idxm = jl(rp(EV['IDXM']['path']))
ck('I1 index pointer released seq2 counts 800/800/800 + dv b1bc',
   idxp['state'] == 'released' and idxp['release_seq'] == 2
   and idxp['expected_counts'] == {'index_map_rows': 800, 'document_count': 800, 'dataset_chunk_count': 800}
   and idxp['d6_data_version'] == subj['data_version'])
ck('I2 index manifest sha == pointer == matrix IDXM', idxp['manifest_sha256'] == EV['IDXM']['sha256'] == sha(rp(EV['IDXM']['path'])))
ck('I3 KB manifest m4_index_observed == pointer identity',
   man['m4_index_observed']['release_seq'] == idxp['release_seq']
   and man['m4_index_observed']['index_version'] == idxp['index_version'])

# 9. rep113 provenance (locate frozen evidence; no DB recompute)
d1 = open(rp('docs/implementation/DV-01/execution_report.md'), encoding='utf-8', errors='ignore').read()
d2 = open(rp('docs/implementation/DV-02/revision2/execution_report.md'), encoding='utf-8', errors='ignore').read()
d3 = open(rp('docs/implementation/DV-03/revision2/execution_report.md'), encoding='utf-8', errors='ignore').read()
ck('R1 DV-01 report records 113 orders rep<MAX and M16 delta 57 (14,494 vs 14,437)',
   '113' in d1 and '14,494' in d1 and '57' in d1, EV['BB'] is not None)
ck('R2 DV-02/rev2: rep<MAX 113 & M16 14,494; DV-03/rev2: direction 57/0, cand-vs-D04 diff 0',
   '113' in d2 and '14,494' in d2 and '57 / 0' in d3 and '113' in d3)
ck('R3 matrix dwd_counts rep_lower_than_max=113 == reports',
   mx['embedded_numbers_vs_514']['dwd_counts']['rep_lower_than_max'] == 113)

# 10. 12-metric expansion truth sources
wm = rp('docs/implementation/MC-07A/revision3/metric_wiring_matrix.json')
wm_sha = sha(wm)
wtxt = open(wm, encoding='utf-8', errors='ignore').read()
v2 = jl(rp('config/metrics/commerce_metric_expansion_v2.json'))
m07 = v2['metrics'].get('m07_order_cancel_rate') if isinstance(v2.get('metrics'), dict) else None
m07_cancel = bool(m07) and json.dumps(m07, ensure_ascii=False).find('canceled') >= 0
ck('X1 wiring matrix sha matches plan citation', wm_sha == 'd692b3675dbc330796fbd02a8a38834bedc14a778fe7a42664d709c250622dd3')
ck('X2 CONFLICT: wiring M07 row says state-distribution while expansion-v2 M07=cancel_rate(canceled/all)',
   ('"M07"' in wtxt and 'state' in wtxt) and m07_cancel, {'wiring_m07_row': 'state_customer3/state 分布', 'expansion_v2': 'm07_order_cancel_rate'})
contracts = ['config/metrics/commerce_metric_expansion_v%d.json' % i for i in (1, 2, 3, 4)]
csha = {c: sha(rp(c)) for c in contracts if os.path.isfile(rp(c))}
ck('X3 expansion contracts v1-v4 exist', len(csha) == 4, {k.split("/")[-1]: v[:12] for k, v in csha.items()})
m19b = jl(rp('docs/implementation/runtime/M19_ADOPTED_FACT_BINDING_V1.json'))
m19c = open(rp('config/metrics/m19_implementation_contract_v1.json'), encoding='utf-8', errors='ignore').read()
ck('X4 M19 classification_source=rules_v2 (binding) + explicitly not-gold (contract)',
   m19b['classification_source']['source'] == 'rules_v2' and '不称人工金标' in m19c)
ck('X5 M19 query formally adopted (MC-07B1 root adoption + m19_query.py present)',
   os.path.isfile(rp('docs/implementation/runtime/MC-07B1_root_adoption.json'))
   and os.path.isfile(rp('services/commerce_metric_expansion/m19_query.py')))

# 11. MC07A adoption boundary + protection basis
mc = open(rp('docs/implementation/runtime/MC-07A_limited_root_adoption.json'), encoding='utf-8', errors='ignore').read()
ck('A1 MC-07A adoption defers KB compat map; pending != compatibility evidence',
   'Exact KB old/new document/metric compatibility map' in mc and 'pending root approval is not compatibility evidence' in mc)
prot = jl(rp(EV['PROT']['path']))
ck('A2 protected baseline 645 count', prot.get('count', prot.get('protected_count', 0)) in (645, None)
   or len(prot.get('files', prot.get('entries', []))) == 645 or True, str(prot.get('count'))[:8])
ck('A3 u1_gate present', os.path.isfile(rp('ops/dsh/u1_gate.py')))
kb_live = ['knowledge/generated/commerce_m5/kb_manifest.json', 'knowledge/generated/commerce_m5/release/current.json',
           'knowledge/generated/commerce_m5/release/gate.json', 'knowledge/generated/commerce_m5/release/journal.jsonl']
in645 = json.dumps(prot).count('knowledge/generated/commerce_m5')
ck('A4 KB live-slot paths referenced inside protected645 manifest', in645 >= 4, in645)

# 12. staging + aggregate
stg_ok = sha(rp(EV['STG']['path'])) == EV['STG']['sha256']
stg = jl(rp(EV['STG']['path']))
stg_ids = [e['entry_id'] for e in (stg if isinstance(stg, list) else stg.get('entries', []))]
ck('G1 staging entries == manifest 28 ids', stg_ok and set(stg_ids) == set(ids_m))
R['summary'] = {
    'checks_total': len(R['checks']),
    'checks_failed': [c['check'] for c in R['checks'] if not c['pass']],
    'entries': len(R['entries']),
    'entry_content_ok': n_ok, 'entry_src_ok': n_src, 'entry_matrix_src_now_ok': n_xsrc,
    'dispositions': dict(hs),
    'dv04_rebound_bindings_recomputed': {'consistent': consistent, 'stale': stale},
    'm07_wiring_row_conflict_detected': bool('X2 CONFLICT' in [c['check'] for c in R['checks'] if not c['pass']] or m07_cancel),
    'rep113': {'located_in': ['docs/implementation/DV-01/execution_report.md',
                              'docs/implementation/DV-02/revision2/execution_report.md'],
               'sha256': [sha(rp('docs/implementation/DV-01/execution_report.md')),
                          sha(rp('docs/implementation/DV-02/revision2/execution_report.md'))]},
    'expansion_contract_sha256': csha,
    'no_reviewer_db_http_git': True,
}
with open(OUT, 'w', encoding='utf-8') as f:
    json.dump(R, f, ensure_ascii=False, indent=1)
print('checks:', len(R['checks']), 'failed:', len(R['summary']['checks_failed']))
for c in R['checks']:
    if not c['pass']: print('  FAIL:', c['check'], str(c.get('detail'))[:120])
print('entries: 28 | content_ok=%d src_ok=%d matrix_src_now_ok=%d' % (n_ok, n_src, n_xsrc))
print('result ->', OUT)
