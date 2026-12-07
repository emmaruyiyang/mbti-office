
(function () {
  const C = () => dash.colors;
  const fmtPct = (x) => (x * 100).toFixed(1) + '%';
  const fmtPctS = (x) => (x * 100).toFixed(0) + '%';
  const fmtSig = (x) => (x >= 0 ? '+' : '') + (x * 100).toFixed(1) + '%';
  const MODES = ['market', 'team', 'swarm'];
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
  function show(tip, el, ev, html) {
    const b = el.getBoundingClientRect();
    tip.style('opacity', 1).html(null).node().textContent = '';
    html.forEach((line) => {
      const d = document.createElement('div');
      d.textContent = line;
      tip.node().appendChild(d);
    });
    const x = ev.clientX - b.left, y = ev.clientY - b.top;
    const tw = tip.node().offsetWidth, th = tip.node().offsetHeight;
    tip.style('left', Math.min(Math.max(4, x + 12), b.width - tw - 4) + 'px')
       .style('top', Math.max(4, y - th - 10) + 'px');
  }
  function fail(el, msg) {
    el.classList.remove('dash-skeleton');
    el.replaceChildren();
    const p = document.createElement('div');
    p.style.color = 'var(--color-fg-muted)';
    p.style.fontSize = 'var(--cds-font-size-caption)';
    p.textContent = msg;
    el.appendChild(p);
  }
  function guard(el, ids) {
    for (const id of ids) {
      const s = dash.data(id);
      if (s.status === 'error') { fail(el, '这张图的数据没能读出来。'); return null; }
      if (s.status !== 'ok' || !s.data.length) { return null; }
    }
    return ids.map((id) => dash.data(id).data);
  }

  // 一、正确率 + 置信区间
  dash.draw('acc', (el) => {
    const g = guard(el, ['accuracy']); if (!g) return;
    const rows = g[0].map((r) => ({ ...r, accuracy: +r.accuracy, ci_low: +r.ci_low, ci_high: +r.ci_high }));
    const h = 36 * rows.length + 46, L = 52, R = 56;
    const { svg, tip, w } = stage(el, h);
    svg.attr('aria-label', '三种结构的角色裁决正确率与 95% 自助置信区间');
    const x = d3.scaleLinear().domain([0.35, 1]).range([L, w - R]);
    const y = d3.scaleBand().domain(rows.map((r) => r.mode_cn)).range([24, h - 22]).padding(0.45);
    svg.append('g').attr('transform', `translate(0,${h - 22})`)
      .call(d3.axisBottom(x).ticks(5).tickFormat(fmtPctS).tickSize(0))
      .call((s) => s.select('.domain').remove());
    svg.append('g').selectAll('line').data(x.ticks(5)).join('line')
      .attr('x1', x).attr('x2', x).attr('y1', 18).attr('y2', h - 24)
      .attr('stroke', 'var(--cds-chart-grid)');
    const row = svg.append('g').selectAll('g').data(rows).join('g');
    row.append('line')
      .attr('x1', (d) => x(d.ci_low)).attr('x2', (d) => x(d.ci_high))
      .attr('y1', (d) => y(d.mode_cn) + y.bandwidth() / 2)
      .attr('y2', (d) => y(d.mode_cn) + y.bandwidth() / 2)
      .attr('stroke', (d) => colorOf(d.mode)).attr('stroke-width', 2)
      .attr('stroke-linecap', 'round');
    row.append('circle')
      .attr('cx', (d) => x(d.accuracy)).attr('cy', (d) => y(d.mode_cn) + y.bandwidth() / 2)
      .attr('r', 5.5).attr('fill', (d) => colorOf(d.mode))
      .attr('stroke', 'var(--color-panel)').attr('stroke-width', 2);
    row.append('text').attr('class', 'axlbl')
      .attr('x', 4).attr('y', (d) => y(d.mode_cn) + y.bandwidth() / 2 + 4)
      .attr('fill', 'var(--color-fg)').text((d) => d.mode_cn);
    row.append('text').attr('class', 'vlbl')
      .attr('x', (d) => x(d.ci_high) + 8).attr('y', (d) => y(d.mode_cn) + y.bandwidth() / 2 + 4)
      .attr('fill', 'var(--color-fg)').text((d) => fmtPct(d.accuracy));
    row.append('rect').attr('x', L).attr('width', w - L - R)
      .attr('y', (d) => y(d.mode_cn)).attr('height', y.bandwidth())
      .attr('fill', 'transparent')
      .on('mousemove', (ev, d) => show(tip, el, ev,
        [`${d.mode_cn}：${fmtPct(d.accuracy)}`,
         `95% 区间 ${fmtPct(d.ci_low)} – ${fmtPct(d.ci_high)}`,
         `${d.n} 条角色裁决`]))
      .on('mouseleave', () => tip.style('opacity', 0));
  });

  // 二、两两差值 forest
  dash.draw('forest', (el) => {
    const g = guard(el, ['pairs']); if (!g) return;
    const rows = g[0].map((r) => ({ ...r, diff: +r.diff, ci_low: +r.ci_low, ci_high: +r.ci_high, p_perm: +r.p_perm }));
    const h = 40 * rows.length + 48, L = 96, R = 92;
    const { svg, tip, w } = stage(el, h);
    svg.attr('aria-label', '三组两两比较的正确率差值与 95% 置信区间');
    const lo = d3.min(rows, (r) => r.ci_low), hi = d3.max(rows, (r) => r.ci_high);
    const x = d3.scaleLinear().domain([Math.min(-0.08, lo - 0.03), Math.max(0.05, hi + 0.03)]).range([L, w - R]);
    const y = d3.scaleBand().domain(rows.map((r) => r.pair)).range([18, h - 24]).padding(0.45);
    svg.append('g').attr('transform', `translate(0,${h - 24})`)
      .call(d3.axisBottom(x).ticks(5).tickFormat(fmtPctS).tickSize(0))
      .call((s) => s.select('.domain').remove());
    svg.append('line').attr('x1', x(0)).attr('x2', x(0)).attr('y1', 12).attr('y2', h - 26)
      .attr('stroke', 'var(--cds-chart-reference)').attr('stroke-width', 1.5);
    const row = svg.append('g').selectAll('g').data(rows).join('g');
    const col = (d) => (d.ci_low > 0 || d.ci_high < 0 ? C()[0] : 'var(--cds-chart-muted)');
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
      .attr('fill', 'var(--color-fg)').text((d) => d.pair);
    row.append('text').attr('class', 'vlbl')
      .attr('x', w - R + 8).attr('y', (d) => y(d.pair) + y.bandwidth() / 2 + 4)
      .attr('fill', 'var(--color-fg)')
      .text((d) => fmtSig(d.diff) + (d.ci_low > 0 || d.ci_high < 0 ? '' : ' n.s.'));
    row.append('rect').attr('x', L).attr('width', w - L - R)
      .attr('y', (d) => y(d.pair)).attr('height', y.bandwidth()).attr('fill', 'transparent')
      .on('mousemove', (ev, d) => show(tip, el, ev,
        [`${d.pair}：${fmtSig(d.diff)}`,
         `95% 区间 ${fmtSig(d.ci_low)} – ${fmtSig(d.ci_high)}`,
         `置换 p = ${d.p_perm}`,
         `只有前者对 ${d.only_a} 条 · 只有后者对 ${d.only_b} 条`]))
      .on('mouseleave', () => tip.style('opacity', 0));
  });

  dash.draw('mtverdict', (el) => {
    const s = dash.data('pairs');
    if (s.status !== 'ok' || !s.data.length) return;
    const r = s.data.find((v) => v.pair.indexOf('市场') === 0);
    if (!r) return;
    el.textContent = (+r.ci_low <= 0 && +r.ci_high >= 0) ? '压住了 0' : '没有压住 0';
  });

  // 三、参与度
  dash.draw('part', (el) => {
    const g = guard(el, ['participation']); if (!g) return;
    const rows = g[0].map((r) => ({ ...r, act_rate: +r.act_rate }));
    const agents = rows.filter((r) => r.mode === 'market').map((r) => r.agent);
    const h = 30 * MODES.length + 60, L = 52, R = 14, T = 26;
    const { svg, tip, w } = stage(el, h);
    svg.attr('aria-label', '16 个人格在三种结构下的出手率');
    const x = d3.scalePoint().domain(agents).range([L + 10, w - R - 10]);
    const y = d3.scaleBand().domain(MODES).range([T, h - 34]).padding(0.3);
    svg.append('g').selectAll('text').data(MODES).join('text').attr('class', 'axlbl')
      .attr('x', 4).attr('y', (m) => y(m) + y.bandwidth() / 2 + 4)
      .attr('fill', 'var(--color-fg)')
      .text((m) => ({ market: '市场', team: '团队', swarm: '蜂群' })[m]);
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
    svg.append('g').selectAll('circle.hit').data(rows).join('circle')
      .attr('cx', (d) => x(d.agent)).attr('cy', (d) => y(d.mode) + y.bandwidth() / 2)
      .attr('r', 11).attr('fill', 'transparent')
      .on('mousemove', (ev, d) => show(tip, el, ev,
        [`${d.agent} · ${d.mode_cn}`, `出手率 ${fmtPctS(d.act_rate)}`]))
      .on('mouseleave', () => tip.style('opacity', 0));
  });

  function one(id, field, where) {
    return (el) => {
      const s = dash.data(id);
      if (s.status !== 'ok' || !s.data.length) return;
      const [k, v] = where;
      const r = s.data.find((x) => x[k] === v);
      if (r) el.textContent = field === 'gini' ? (+r[field]).toFixed(2) : r[field];
    };
  }
  dash.draw('gini_market', one('concentration', 'gini', ['mode', 'market']));
  dash.draw('gini_team', one('concentration', 'gini', ['mode', 'team']));
  dash.draw('gini_swarm', one('concentration', 'gini', ['mode', 'swarm']));
  dash.draw('silent', one('concentration', 'silent_agents', ['mode', 'swarm']));
  dash.draw('swarmmsg', one('concentration', 'mean_messages', ['mode', 'swarm']));

  // 四、错误方向
  dash.draw('err', (el) => {
    const g = guard(el, ['errors']); if (!g) return;
    const keys = [['too_strict', '过严'], ['too_lenient', '过松'], ['other', '其他'], ['no_verdict', '没给裁决']];
    const rows = g[0].map((r) => {
      const o = { mode: r.mode, mode_cn: r.mode_cn };
      keys.forEach(([k]) => { o[k] = +r[k]; });
      o.total = keys.reduce((s, [k]) => s + o[k], 0);
      return o;
    });
    const h = 34 * rows.length + 52, L = 52, R = 50;
    const { svg, tip, w } = stage(el, h);
    svg.attr('aria-label', '三种结构答错时的方向构成');
    const max = d3.max(rows, (r) => r.total);
    const x = d3.scaleLinear().domain([0, max]).range([L, w - R]);
    const y = d3.scaleBand().domain(rows.map((r) => r.mode_cn)).range([24, h - 24]).padding(0.4);
    const fills = { too_strict: C()[0], too_lenient: C()[1], other: 'var(--cds-chart-muted)', no_verdict: 'var(--cds-chart-muted)' };
    svg.append('g').attr('transform', `translate(0,${h - 24})`)
      .call(d3.axisBottom(x).ticks(4).tickSize(0))
      .call((s) => s.select('.domain').remove());
    rows.forEach((r) => {
      let acc = 0;
      keys.forEach(([k, lab]) => {
        if (!r[k]) return;
        const x0 = x(acc), x1 = x(acc + r[k]); acc += r[k];
        svg.append('rect').attr('x', x0).attr('width', Math.max(0, x1 - x0 - 2))
          .attr('y', y(r.mode_cn)).attr('height', y.bandwidth())
          .attr('rx', 4).attr('fill', fills[k])
          .attr('fill-opacity', k === 'too_strict' ? 1 : 0.55)
          .on('mousemove', (ev) => show(tip, el, ev, [`${r.mode_cn} · ${lab}`, `${r[k]} 条，占错误的 ${fmtPctS(r[k] / r.total)}`]))
          .on('mouseleave', () => tip.style('opacity', 0));
        if (x1 - x0 > 34) {
          svg.append('text').attr('class', 'vlbl')
            .attr('x', (x0 + x1) / 2).attr('y', y(r.mode_cn) + y.bandwidth() / 2 + 4)
            .attr('text-anchor', 'middle').attr('fill', 'var(--color-bg)')
            .attr('pointer-events', 'none').text(lab + ' ' + r[k]);
        }
      });
      svg.append('text').attr('class', 'axlbl').attr('x', 4)
        .attr('y', y(r.mode_cn) + y.bandwidth() / 2 + 4)
        .attr('fill', 'var(--color-fg)').text(r.mode_cn);
      svg.append('text').attr('class', 'vlbl').attr('x', x(r.total) + 8)
        .attr('y', y(r.mode_cn) + y.bandwidth() / 2 + 4)
        .attr('fill', 'var(--color-fg-muted)').text('共 ' + r.total);
    });
  });

  dash.draw('totunder', (el) => {
    const s = dash.data('errors');
    if (s.status !== 'ok' || !s.data.length) return;
    el.textContent = d3.sum(s.data, (r) => +r.too_lenient);
  });

  // 五、代价 vs 正确率
  dash.draw('cost', (el) => {
    const g = guard(el, ['cost', 'accuracy']); if (!g) return;
    const [cost, acc] = g;
    const rows = cost.map((c) => {
      const a = acc.find((x) => x.mode === c.mode);
      return { mode: c.mode, mode_cn: c.mode_cn, per: +c.usd_per_correct, usd: +c.total_usd,
               calls: +c.mean_calls, acc: +a.accuracy, lo: +a.ci_low, hi: +a.ci_high };
    });
    const h = 230, L = 50, R = 20, T = 18, B = 44;
    const { svg, tip, w } = stage(el, h);
    svg.attr('aria-label', '每条正确裁决的成本与正确率的关系');
    const x = d3.scaleLinear().domain([0, d3.max(rows, (r) => r.per) * 1.2]).range([L, w - R]);
    const y = d3.scaleLinear().domain([0.4, 0.95]).range([h - B, T]);
    svg.append('g').selectAll('line').data(y.ticks(4)).join('line')
      .attr('x1', L).attr('x2', w - R).attr('y1', y).attr('y2', y)
      .attr('stroke', 'var(--cds-chart-grid)');
    svg.append('g').attr('transform', `translate(${L},0)`)
      .call(d3.axisLeft(y).ticks(4).tickFormat(fmtPctS).tickSize(0))
      .call((s) => s.select('.domain').remove());
    svg.append('g').attr('transform', `translate(0,${h - B})`)
      .call(d3.axisBottom(x).ticks(4).tickFormat((v) => '$' + v.toFixed(2)).tickSize(0))
      .call((s) => s.select('.domain').remove());
    svg.append('text').attr('class', 'axlbl').attr('x', (L + w - R) / 2)
      .attr('y', h - 8).attr('text-anchor', 'middle').text('每条正确裁决的成本');
    svg.selectAll('line.ci').data(rows).join('line')
      .attr('x1', (d) => x(d.per)).attr('x2', (d) => x(d.per))
      .attr('y1', (d) => y(d.lo)).attr('y2', (d) => y(d.hi))
      .attr('stroke', (d) => colorOf(d.mode)).attr('stroke-width', 2)
      .attr('stroke-linecap', 'round').attr('opacity', 0.45);
    svg.selectAll('circle.pt').data(rows).join('circle')
      .attr('cx', (d) => x(d.per)).attr('cy', (d) => y(d.acc)).attr('r', 6)
      .attr('fill', (d) => colorOf(d.mode))
      .attr('stroke', 'var(--color-panel)').attr('stroke-width', 2);
    svg.selectAll('text.lbl').data(rows).join('text').attr('class', 'vlbl')
      .attr('x', (d) => x(d.per)).attr('y', (d) => y(d.acc) - 12)
      .attr('text-anchor', 'middle').attr('fill', 'var(--color-fg)').text((d) => d.mode_cn);
    svg.selectAll('circle.hit').data(rows).join('circle')
      .attr('cx', (d) => x(d.per)).attr('cy', (d) => y(d.acc)).attr('r', 14)
      .attr('fill', 'transparent')
      .on('mousemove', (ev, d) => show(tip, el, ev,
        [`${d.mode_cn}`, `正确率 ${fmtPct(d.acc)}`,
         `每条正确裁决 $${d.per.toFixed(3)}`,
         `36 道题共 $${d.usd.toFixed(2)} · 平均 ${d.calls} 次调用`]))
      .on('mouseleave', () => tip.style('opacity', 0));
  });

  // 六、逐题热力图
  dash.draw('heat', (el) => {
    const g = guard(el, ['cases']); if (!g) return;
    const rows = g[0].map((r) => ({ ...r, correct_roles: +r.correct_roles, total_roles: +r.total_roles }));
    const cases = [...new Set(rows.map((r) => r.case))];
    const L = 46, R = 10, T = 22, cell = 11, gap = 2;
    const w0 = Math.max(240, el.clientWidth || 320);
    const cw = Math.max(5, Math.min(14, (w0 - L - R) / cases.length - gap));
    const h = T + MODES.length * (cell + gap) + 30;
    const { svg, tip, w } = stage(el, h);
    svg.attr('aria-label', '每道题在三种结构下做对的角色比例');
    const ramp = d3.scaleLinear().domain([0, 1]).range(['var(--cds-chart-grid)', C()[0]]);
    MODES.forEach((m, mi) => {
      svg.append('text').attr('class', 'axlbl').attr('x', 2)
        .attr('y', T + mi * (cell + gap) + cell - 1).attr('fill', 'var(--color-fg)')
        .text({ market: '市场', team: '团队', swarm: '蜂群' }[m]);
      cases.forEach((c, ci) => {
        const r = rows.find((x) => x.case === c && x.mode === m);
        if (!r) return;
        const frac = r.correct_roles / r.total_roles;
        svg.append('rect')
          .attr('x', L + ci * (cw + gap)).attr('y', T + mi * (cell + gap))
          .attr('width', cw).attr('height', cell).attr('rx', 2)
          .attr('fill', frac === 0 ? 'var(--cds-chart-grid)' : C()[0])
          .attr('fill-opacity', frac === 0 ? 1 : 0.25 + 0.75 * frac)
          .on('mousemove', (ev) => show(tip, el, ev,
            [`${r.case} · ${r.mode_cn}`, `${r.correct_roles} / ${r.total_roles} 个角色裁决正确`]))
          .on('mouseleave', () => tip.style('opacity', 0));
      });
    });
    const ly = T + MODES.length * (cell + gap) + 16;
    svg.append('text').attr('class', 'axlbl').attr('x', L).attr('y', ly).text('全错');
    [0, 0.5, 1].forEach((f, i) => {
      svg.append('rect').attr('x', L + 34 + i * 14).attr('y', ly - 9)
        .attr('width', 12).attr('height', 9).attr('rx', 2)
        .attr('fill', f === 0 ? 'var(--cds-chart-grid)' : C()[0])
        .attr('fill-opacity', f === 0 ? 1 : 0.25 + 0.75 * f);
    });
    svg.append('text').attr('class', 'axlbl').attr('x', L + 34 + 3 * 14 + 4).attr('y', ly).text('全对');
  });

  // 七、表格
  function table(id, cols) {
    return (el) => {
      const s = dash.data(id);
      if (s.status !== 'ok') { el.replaceChildren(); return; }
      el.replaceChildren();
      s.data.forEach((r) => {
        const tr = document.createElement('tr');
        cols.forEach((c) => {
          const td = document.createElement('td');
          td.textContent = c.fmt ? c.fmt(r[c.k]) : r[c.k];
          tr.appendChild(td);
        });
        el.appendChild(tr);
      });
    };
  }
  dash.draw('tbl_acc', table('accuracy', [
    { k: 'mode_cn' }, { k: 'accuracy', fmt: (v) => fmtPct(+v) },
    { k: 'ci_low', fmt: (v) => fmtPct(+v) }, { k: 'ci_high', fmt: (v) => fmtPct(+v) }, { k: 'n' }]));
  dash.draw('tbl_con', table('concentration', [
    { k: 'mode_cn' }, { k: 'gini', fmt: (v) => (+v).toFixed(2) },
    { k: 'silent_agents' }, { k: 'mean_messages' }]));
})();
