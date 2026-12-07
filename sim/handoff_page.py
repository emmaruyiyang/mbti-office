"""把 sim.handoff 的结果渲染成一张自带数据的看板（双击就能开，不用起服务）。

    ./.venv/bin/python -m sim.handoff        # 先算，写 runs/handoff/data.json
    ./.venv/bin/python -m sim.handoff_page   # 再渲染，写 runs/handoff/index.html

页面模板是 runs/handoff/_template.html，里面的 /*__DATA__*/null 会被整份数据替掉。
"""
import json, html
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
d = json.loads((ROOT/'runs'/'handoff'/'data.json').read_text(encoding='utf-8'))

MODES = list(d['modes']); CN = d['mode_cn']; CAST = d['cast']

payload = {
    'cast': CAST, 'modes': MODES, 'cn': CN,
    'per_mode': {m: {k: v for k, v in d['per_mode'][m].items()} for m in MODES},
    'runs': {k: {kk: r[kk] for kk in (
        'case','mode','dir','n_spoke','n_held','n_posted','n_substantive','substantive',
        'n_policy_holders','n_policy_used','holders_used','policy_holders','ev_holder',
        'ev_acted','final_author','dec_ok','dec_n','citations','coverage','got','total',
        'msgs','ticks','custody')} for k, r in d['runs'].items()},
    'cases': d['cases'],
}
js = json.dumps(payload, ensure_ascii=False, separators=(',',':'))

tpl = (ROOT/'runs'/'handoff'/'_template.html').read_text(encoding='utf-8')
out = ROOT/'runs'/'handoff'/'index.html'
out.write_text(tpl.replace('/*__DATA__*/null', js), encoding='utf-8')
print('写到', out, f'{out.stat().st_size/1024:.0f} KB')
