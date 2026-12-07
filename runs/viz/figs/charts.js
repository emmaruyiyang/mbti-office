(function () {
  const C = () => dash.colors;
  const EN = () => !!document.querySelector('.va.lang-en');
  const L = (zh, en) => (EN() ? en : zh);
  const fmtPct = (x) => (x * 100).toFixed(1) + '%';
  const fmtPctS = (x) => (x * 100).toFixed(0) + '%';
  const fmtSig = (x) => (x >= 0 ? '+' : '') + (x * 100).toFixed(1) + '%';
  const MODES = ['market', 'team', 'swarm'];
  const NAME = { market: ['市场', 'Market'], team: ['团队', 'Team'], swarm: ['蜂群', 'Swarm'] };
  const nm = (m) => L(NAME[m][0], NAME[m][1]);
  const pairName = (p) => (EN()
    ? p.replace('市场', 'Market').replace('团队', 'Team').replace('蜂群', 'Swarm')
    : p);
  const colorOf = (m) => C()[MODES.indexOf(m)] || C()[0];

  function stage(el, h) {
    el.classList.remove('dash-skeleton');
    el.replaceChildren();
    const w = Math.max(240, el.clientWidth || 320);
    const svg = d3.select(el).append('svg')
      .attr('viewBox', `0 0 ${w} ${h}`).attr('role', 'img');
    const tip = d3.select(el).append('div').attr('class', 'tip');
    return { svg, tip, w, h };
  }
  function show() {}
  function fail(el, msg) {
    el.classList.remove('dash-skeleton');
    el.replaceChildren();
  }
  function guard(el, ids) {
    for (const id of ids) {
      const s = dash.data(id);
      if (s.status === 'error') { fail(el); return null; }
      if (s.status !== 'ok' || !s.data.length) { return null; }
    }
    return ids.map((id) => dash.data(id).data);
  }

  dash.draw('acc', (el) => {
    const g = guard(el, ['accuracy']); if (!g) return;
    const rows = g[0].map((r) => ({ ...r, accuracy: +r.accuracy, ci_low: +r.ci_low, ci_high: +r.ci_high }));
    const h = 36 * rows.length + 46, L0 = 52, R = 56;
    const { svg, tip, w } = stage(el, h);
    const x = d3.scaleLinear().domain([0.35, 1]).range([L0, w - R]);
    const y = d3.scaleBand().domain(rows.map((r) => r.mode)).range([24, h - 22]).padding(0.45);
    svg.append('g').selectAll('line').data(x.ticks(5)).join('line')
      .attr('x1', x).attr('x2', x).attr('y1', 18).attr('y2', h - 24)
      .attr('stroke', 'var(--cds-chart-grid)');
    svg.append('g').attr('transform', `translate(0,${h - 22})`)
      .call(d3.axisBottom(x).ticks(5).tickFormat(fmtPctS).tickSize(0))
      .call((s) => s.select('.domain').remove());
    const row = svg.append('g').selectAll('g').data(rows).join('g');
    row.append('line')
      .attr('x1', (d) => x(d.ci_low)).attr('x2', (d) => x(d.ci_high))
      .attr('y1', (d) => y(d.mode) + y.bandwidth() / 2)
      .attr('y2', (d) => y(d.mode) + y.bandwidth() / 2)
      .attr('stroke', (d) => colorOf(d.mode)).attr('stroke-width', 2)
      .attr('stroke-linecap', 'round');
    row.append('circle')
      .attr('cx', (d) => x(d.accuracy)).attr('cy', (d) => y(d.mode) + y.bandwidth() / 2)
      .attr('r', 5.5).attr('fill', (d) => colorOf(d.mode))
      .attr('stroke', 'var(--color-panel)').attr('stroke-width', 2);
    row.append('text').attr('class', 'axlbl')
      .attr('x', 4).attr('y', (d) => y(d.mode) + y.bandwidth() / 2 + 4)
      .attr('fill', 'var(--color-fg)').text((d) => nm(d.mode));
    row.append('text').attr('class', 'vlbl')
      .attr('x', (d) => x(d.ci_high) + 8).attr('y', (d) => y(d.mode) + y.bandwidth() / 2 + 4)
      .attr('fill', 'var(--color-fg)').text((d) => fmtPct(d.accuracy));
  });

  dash.draw('forest', (el) => {
    const g = guard(el, ['pairs']); if (!g) return;
    const rows = g[0].map((r) => ({ ...r, diff: +r.diff, ci_low: +r.ci_low, ci_high: +r.ci_high }));
    const h = 40 * rows.length + 48, L0 = 96, R = 92;
    const { svg, tip, w } = stage(el, h);
    const lo = d3.min(rows, (r) => r.ci_low), hi = d3.max(rows, (r) => r.ci_high);
    const x = d3.scaleLinear().domain([Math.min(-0.08, lo - 0.03), Math.max(0.05, hi + 0.03)]).range([L0, w - R]);
    const y = d3.scaleBand().domain(rows.map((r) => r.pair)).range([18, h - 24]).padding(0.45);
    svg.append('g').attr('transform', `translate(0,${h - 24})`)
      .call(d3.axisBottom(x).ticks(5).tickFormat(fmtPctS).tickSize(0))
      .call((s) => s.select('.domain').remove());
    svg.append('line').attr('x1', x(0)).attr('x2', x(0)).attr('y1', 12).attr('y2', h - 26)
      .attr('stroke', 'var(--cds-chart-reference)').attr('stroke-width', 1.5);
    const sig = (d) => d.ci_low > 0 || d.ci_high < 0;
    const col = (d) => (sig(d) ? C()[0] : 'var(--cds-chart-muted)');
    const row = svg.append('g').selectAll('g').data(rows).join('g');
    row.append('line')
      .attr('x1', (d) => x(d.ci_low)).attr('x2', (d) => x(d.ci_high))
      .attr('y1', (d) => y(d.pair) + y.bandwidth() / 2)
      .attr('y2', (d) => y(d.pair) + y.bandwidth() / 2)
      .attr('stroke', col).attr('stroke-width', 2).attr('stroke-linecap', 'round');
    row.append('circle')
      .attr('cx', (d) => x(d.diff)).attr('cy', (d) => y(d.pair) + y.bandwidth() / 2)
      .attr('r', 5.5).attr('fill', col)
      .attr('stroke', 'var(--color-panel)').attr('stroke-width', 2);
    row.append('text').attr('class', 'axlbl')
      .attr('x', 4).attr('y', (d) => y(d.pair) + y.bandwidth() / 2 + 4)
      .attr('fill', 'var(--color-fg)').text((d) => pairName(d.pair));
    row.append('text').attr('class', 'vlbl')
      .attr('x', w - R + 8).attr('y', (d) => y(d.pair) + y.bandwidth() / 2 + 4)
      .attr('fill', 'var(--color-fg)')
      .text((d) => fmtSig(d.diff) + (sig(d) ? '' : ' n.s.'));
  });

  dash.draw('part', (el) => {
    const g = guard(el, ['participation']); if (!g) return;
    const rows = g[0].map((r) => ({ ...r, act_rate: +r.act_rate }));
    const agents = rows.filter((r) => r.mode === 'market').map((r) => r.agent);
    const h = 30 * MODES.length + 60, L0 = 52, R = 14, T = 26;
    const { svg, tip, w } = stage(el, h);
    const x = d3.scalePoint().domain(agents).range([L0 + 10, w - R - 10]);
    const y = d3.scaleBand().domain(MODES).range([T, h - 34]).padding(0.3);
    svg.append('g').selectAll('text').data(MODES).join('text').attr('class', 'axlbl')
      .attr('x', 4).attr('y', (m) => y(m) + y.bandwidth() / 2 + 4)
      .attr('fill', 'var(--color-fg)').text((m) => nm(m));
    svg.append('g').selectAll('text').data(agents).join('text')
      .attr('class', 'axlbl').attr('text-anchor', 'middle')
      .attr('x', (a) => x(a)).attr('y', h - 16)
      .attr('transform', (a) => `rotate(-50 ${x(a)} ${h - 16})`)
      .text((a) => a);
    svg.append('g').selectAll('circle').data(rows).join('circle')
      .attr('cx', (d) => x(d.agent)).attr('cy', (d) => y(d.mode) + y.bandwidth() / 2)
      .attr('r', (d) => 3 + 7 * Math.sqrt(d.act_rate))
      .attr('fill', (d) => colorOf(d.mode))
      .attr('fill-opacity', (d) => 0.25 + 0.75 * d.act_rate)
      .attr('stroke', 'var(--color-panel)').attr('stroke-width', 2);
  });

  dash.draw('err', (el) => {
    const g = guard(el, ['errors']); if (!g) return;
    const keys = [['too_strict', '过严', 'Too strict'], ['too_lenient', '过松', 'Too lenient'],
                  ['other', '其他', 'Other'], ['no_verdict', '没给裁决', 'No verdict']];
    const rows = g[0].map((r) => {
      const o = { mode: r.mode };
      keys.forEach(([k]) => { o[k] = +r[k]; });
      o.total = keys.reduce((s, [k]) => s + o[k], 0);
      return o;
    });
    const h = 34 * rows.length + 52, L0 = 52, R = 50;
    const { svg, tip, w } = stage(el, h);
    const max = d3.max(rows, (r) => r.total);
    const x = d3.scaleLinear().domain([0, max]).range([L0, w - R]);
    const y = d3.scaleBand().domain(rows.map((r) => r.mode)).range([24, h - 24]).padding(0.4);
    const fills = { too_strict: C()[0], too_lenient: C()[1], other: 'var(--cds-chart-muted)', no_verdict: 'var(--cds-chart-muted)' };
    svg.append('g').attr('transform', `translate(0,${h - 24})`)
      .call(d3.axisBottom(x).ticks(4).tickSize(0))
      .call((s) => s.select('.domain').remove());
    rows.forEach((r) => {
      let acc = 0;
      keys.forEach(([k, zh, en]) => {
        const lab = L(zh, en);
        if (!r[k]) return;
        const x0 = x(acc), x1 = x(acc + r[k]); acc += r[k];
        svg.append('rect').attr('x', x0).attr('width', Math.max(0, x1 - x0 - 2))
          .attr('y', y(r.mode)).attr('height', y.bandwidth())
          .attr('rx', 4).attr('fill', fills[k])
          .attr('fill-opacity', k === 'too_strict' ? 1 : 0.55);
        if (x1 - x0 > 34) {
          svg.append('text').attr('class', 'vlbl')
            .attr('x', (x0 + x1) / 2).attr('y', y(r.mode) + y.bandwidth() / 2 + 4)
            .attr('text-anchor', 'middle')
            .attr('fill', k === 'too_strict' ? 'var(--color-bg)' : 'var(--color-fg)')
            .attr('pointer-events', 'none').text(lab + ' ' + r[k]);
        }
      });
      svg.append('text').attr('class', 'axlbl').attr('x', 4)
        .attr('y', y(r.mode) + y.bandwidth() / 2 + 4)
        .attr('fill', 'var(--color-fg)').text(nm(r.mode));
      svg.append('text').attr('class', 'vlbl').attr('x', x(r.total) + 8)
        .attr('y', y(r.mode) + y.bandwidth() / 2 + 4)
        .attr('fill', 'var(--color-fg-muted)').text(L('共 ' + r.total, r.total + ' total'));
    });
  });

  dash.draw('cost', (el) => {
    const g = guard(el, ['cost', 'accuracy']); if (!g) return;
    const [cost, acc] = g;
    const rows = cost.map((c) => {
      const a = acc.find((x) => x.mode === c.mode);
      return { mode: c.mode, per: +c.usd_per_correct, usd: +c.total_usd,
               calls: +c.mean_calls, acc: +a.accuracy, lo: +a.ci_low, hi: +a.ci_high };
    });
    const h = 230, L0 = 50, R = 20, T = 18, B = 44;
    const { svg, tip, w } = stage(el, h);
    const x = d3.scaleLinear().domain([0, d3.max(rows, (r) => r.per) * 1.2]).range([L0, w - R]);
    const y = d3.scaleLinear().domain([0.4, 0.95]).range([h - B, T]);
    svg.append('g').selectAll('line').data(y.ticks(4)).join('line')
      .attr('x1', L0).attr('x2', w - R).attr('y1', y).attr('y2', y)
      .attr('stroke', 'var(--cds-chart-grid)');
    svg.append('g').attr('transform', `translate(${L0},0)`)
      .call(d3.axisLeft(y).ticks(4).tickFormat(fmtPctS).tickSize(0))
      .call((s) => s.select('.domain').remove());
    svg.append('g').attr('transform', `translate(0,${h - B})`)
      .call(d3.axisBottom(x).ticks(4).tickFormat((v) => '$' + v.toFixed(2)).tickSize(0))
      .call((s) => s.select('.domain').remove());
    svg.append('text').attr('class', 'axlbl').attr('x', (L0 + w - R) / 2)
      .attr('y', h - 8).attr('text-anchor', 'middle')
      .text(L('每条正确裁决的成本', 'Dollars per correct verdict'));
    svg.append('g').selectAll('line').data(rows).join('line')
      .attr('x1', (d) => x(d.per)).attr('x2', (d) => x(d.per))
      .attr('y1', (d) => y(d.lo)).attr('y2', (d) => y(d.hi))
      .attr('stroke', (d) => colorOf(d.mode)).attr('stroke-width', 2)
      .attr('stroke-linecap', 'round').attr('opacity', 0.45);
    svg.append('g').selectAll('circle').data(rows).join('circle')
      .attr('cx', (d) => x(d.per)).attr('cy', (d) => y(d.acc)).attr('r', 6)
      .attr('fill', (d) => colorOf(d.mode))
      .attr('stroke', 'var(--color-panel)').attr('stroke-width', 2);
    svg.append('g').selectAll('text').data(rows).join('text').attr('class', 'vlbl')
      .attr('x', (d) => x(d.per)).attr('y', (d) => y(d.acc) - 12)
      .attr('text-anchor', 'middle').attr('fill', 'var(--color-fg)').text((d) => nm(d.mode));
  });

  dash.draw('heat', (el) => {
    const g = guard(el, ['cases']); if (!g) return;
    const rows = g[0].map((r) => ({ ...r, correct_roles: +r.correct_roles, total_roles: +r.total_roles }));
    const cases = [...new Set(rows.map((r) => r.case))];
    const L0 = 62, R = 10, T = 22, cell = 18, gap = 3;
    const w0 = Math.max(240, el.clientWidth || 320);
    const cw = Math.max(5, Math.min(18, (w0 - L0 - R) / cases.length - gap));
    const h = T + MODES.length * (cell + gap) + 30;
    const { svg, tip } = stage(el, h);
    MODES.forEach((m, mi) => {
      svg.append('text').attr('class', 'axlbl').attr('x', 2)
        .attr('y', T + mi * (cell + gap) + cell - 1).attr('fill', 'var(--color-fg)')
        .text(nm(m));
      cases.forEach((c, ci) => {
        const r = rows.find((x) => x.case === c && x.mode === m);
        if (!r) return;
        const frac = r.correct_roles / r.total_roles;
        svg.append('rect')
          .attr('x', L0 + ci * (cw + gap)).attr('y', T + mi * (cell + gap))
          .attr('width', cw).attr('height', cell).attr('rx', 2)
          .attr('fill', frac === 0 ? 'var(--cds-chart-grid)' : C()[0])
          .attr('fill-opacity', frac === 0 ? 1 : 0.25 + 0.75 * frac);
      });
    });
    const ly = T + MODES.length * (cell + gap) + 16;
    svg.append('text').attr('class', 'axlbl').attr('x', 2).attr('y', ly)
      .text(L('全错', 'none right'));
    [0, 0.5, 1].forEach((f, i) => {
      svg.append('rect').attr('x', L0 + 50 + i * 14).attr('y', ly - 9)
        .attr('width', 12).attr('height', 9).attr('rx', 2)
        .attr('fill', f === 0 ? 'var(--cds-chart-grid)' : C()[0])
        .attr('fill-opacity', f === 0 ? 1 : 0.25 + 0.75 * f);
    });
    svg.append('text').attr('class', 'axlbl').attr('x', L0 + 50 + 3 * 14 + 4).attr('y', ly)
      .text(L('全对', 'all right'));
  });

  const HOLDERS = ['ENTJ', 'ESTJ', 'INTJ'];
  dash.draw('lead', (el) => {
    const g = guard(el, ['leaders']); if (!g) return;
    const rows = g[0].map((r) => ({ ...r, closes: +r.closes, runs: +r.runs }));
    const byMode = MODES.map((m) => ({
      mode: m,
      segs: rows.filter((r) => r.mode === m).sort((a, b) => b.closes - a.closes),
      runs: (rows.find((r) => r.mode === m) || { runs: 36 }).runs,
    }));
    const h = 44 * byMode.length + 44, L0 = 52, R = 18;
    const { svg, tip, w } = stage(el, h);
    const x = d3.scaleLinear().domain([0, d3.max(byMode, (b) => b.runs)]).range([L0, w - R]);
    const y = d3.scaleBand().domain(MODES).range([20, h - 24]).padding(0.38);
    svg.append('g').attr('transform', `translate(0,${h - 24})`)
      .call(d3.axisBottom(x).ticks(4).tickFormat((v) => L(v + ' 局', v + ' runs')).tickSize(0))
      .call((s) => s.select('.domain').remove());
    byMode.forEach((b) => {
      let acc = 0;
      b.segs.forEach((s) => {
        const held = HOLDERS.indexOf(s.persona) >= 0;
        const x0 = x(acc), x1 = x(acc + s.closes); acc += s.closes;
        svg.append('rect').attr('x', x0).attr('width', Math.max(0, x1 - x0 - 2))
          .attr('y', y(b.mode)).attr('height', y.bandwidth()).attr('rx', 4)
          .attr('fill', held ? C()[0] : C()[2])
          .attr('fill-opacity', held ? 1 : 0.6);
        if (x1 - x0 > 42) {
          svg.append('text').attr('class', 'vlbl')
            .attr('x', (x0 + x1) / 2).attr('y', y(b.mode) + y.bandwidth() / 2 + 4)
            .attr('text-anchor', 'middle')
            .attr('fill', held ? 'var(--color-bg)' : 'var(--color-fg)')
            .attr('pointer-events', 'none').text(s.persona);
        }
      });
      svg.append('text').attr('class', 'axlbl').attr('x', 4)
        .attr('y', y(b.mode) + y.bandwidth() / 2 + 4)
        .attr('fill', 'var(--color-fg)').text(nm(b.mode));
    });
  });

  dash.draw('bid', (el) => {
    const g = guard(el, ['personas']); if (!g) return;
    const rows = g[0].map((r) => ({ ...r, mean_bid: +r.mean_bid, abstain_rate: +r.abstain_rate,
                                    held: +r.holds_material === 1 }))
      .sort((a, b) => b.mean_bid - a.mean_bid);
    const h = 22 * rows.length + 46, L0 = 54, R = 46;
    const { svg, tip, w } = stage(el, h);
    const x = d3.scaleLinear().domain([0, 10]).range([L0, w - R]);
    const y = d3.scaleBand().domain(rows.map((r) => r.persona)).range([18, h - 26]).padding(0.25);
    svg.append('g').selectAll('line').data(x.ticks(5)).join('line')
      .attr('x1', x).attr('x2', x).attr('y1', 14).attr('y2', h - 28)
      .attr('stroke', 'var(--cds-chart-grid)');
    svg.append('g').attr('transform', `translate(0,${h - 26})`)
      .call(d3.axisBottom(x).ticks(5).tickSize(0))
      .call((s) => s.select('.domain').remove());
    const row = svg.append('g').selectAll('g').data(rows).join('g');
    row.append('rect')
      .attr('x', L0).attr('width', (d) => Math.max(0, x(d.mean_bid) - L0))
      .attr('y', (d) => y(d.persona)).attr('height', y.bandwidth()).attr('rx', 4)
      .attr('fill', (d) => (d.held ? C()[0] : C()[2]))
      .attr('fill-opacity', (d) => (d.held ? 1 : 0.65));
    row.append('text').attr('class', 'axlbl')
      .attr('x', 4).attr('y', (d) => y(d.persona) + y.bandwidth() / 2 + 4)
      .attr('fill', 'var(--color-fg)').text((d) => d.persona);
    row.append('text').attr('class', 'vlbl')
      .attr('x', (d) => x(d.mean_bid) + 7).attr('y', (d) => y(d.persona) + y.bandwidth() / 2 + 4)
      .attr('fill', 'var(--color-fg)').text((d) => d.mean_bid.toFixed(2));
  });

  dash.draw('letter', (el) => {
    const g = guard(el, ['letters']); if (!g) return;
    const rows = g[0].map((r) => ({ ...r, diff: +r.diff, p: +r.p, sig: +r.holds === 1 }));
    const h = 40 * rows.length + 46, L0 = 60, R = 104;
    const { svg, tip, w } = stage(el, h);
    const m = d3.max(rows, (r) => Math.abs(r.diff)) * 1.5 || 1;
    const x = d3.scaleLinear().domain([-m, m]).range([L0, w - R]);
    const y = d3.scaleBand().domain(rows.map((r) => r.letter)).range([16, h - 24]).padding(0.45);
    svg.append('g').attr('transform', `translate(0,${h - 24})`)
      .call(d3.axisBottom(x).ticks(5).tickSize(0))
      .call((s) => s.select('.domain').remove());
    svg.append('line').attr('x1', x(0)).attr('x2', x(0)).attr('y1', 10).attr('y2', h - 26)
      .attr('stroke', 'var(--cds-chart-reference)').attr('stroke-width', 1.5);
    const row = svg.append('g').selectAll('g').data(rows).join('g');
    row.append('line')
      .attr('x1', x(0)).attr('x2', (d) => x(d.diff))
      .attr('y1', (d) => y(d.letter) + y.bandwidth() / 2)
      .attr('y2', (d) => y(d.letter) + y.bandwidth() / 2)
      .attr('stroke', (d) => (d.sig ? C()[0] : 'var(--cds-chart-muted)'))
      .attr('stroke-width', 2).attr('stroke-linecap', 'round');
    row.append('circle')
      .attr('cx', (d) => x(d.diff)).attr('cy', (d) => y(d.letter) + y.bandwidth() / 2)
      .attr('r', 6).attr('fill', (d) => (d.sig ? C()[0] : 'var(--cds-chart-muted)'))
      .attr('stroke', 'var(--color-panel)').attr('stroke-width', 2);
    row.append('text').attr('class', 'axlbl')
      .attr('x', 4).attr('y', (d) => y(d.letter) + y.bandwidth() / 2 + 4)
      .attr('fill', 'var(--color-fg)').text((d) => d.letter);
    row.append('text').attr('class', 'vlbl')
      .attr('x', w - R + 8).attr('y', (d) => y(d.letter) + y.bandwidth() / 2 + 4)
      .attr('fill', (d) => (d.sig ? 'var(--color-fg)' : 'var(--color-fg-muted)'))
      .text((d) => (d.diff >= 0 ? '+' : '') + d.diff.toFixed(2) + (d.sig ? `  p=${d.p}` : '  n.s.'));
  });
})();
