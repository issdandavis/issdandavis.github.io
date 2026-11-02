(() => {
  'use strict';

  const root = document.querySelector('[data-training-monitor]');
  if (!root) return;

  const colors = ['#135fbd', '#b8442e', '#167850', '#7b4fb5', '#c47f00', '#237d91'];
  const elements = {
    status: root.querySelector('[data-feed-status]'),
    feedTime: root.querySelector('[data-feed-time]'),
    boundary: root.querySelector('[data-publication-boundary]'),
    refresh: root.querySelector('[data-refresh]'),
    autoRefresh: root.querySelector('[data-auto-refresh]'),
    metric: root.querySelector('[data-metric-select]'),
    smoothing: root.querySelector('[data-smoothing]'),
    smoothingValue: root.querySelector('[data-smoothing-value]'),
    reset: root.querySelector('[data-reset-view]'),
    lossStage: root.querySelector('[data-loss-stage]'),
    lossCanvas: root.querySelector('[data-loss-canvas]'),
    lossTooltip: root.querySelector('[data-loss-tooltip]'),
    chartEmpty: root.querySelector('[data-chart-empty]'),
    chartReadout: root.querySelector('[data-chart-readout]'),
    runList: root.querySelector('[data-run-list]'),
    stepLedger: root.querySelector('[data-step-ledger]'),
    detailLabel: root.querySelector('[data-detail-label]'),
    bitStage: root.querySelector('[data-bit-stage]'),
    bitCanvas: root.querySelector('[data-bit-canvas]'),
    bitTooltip: root.querySelector('[data-bit-tooltip]'),
    bitEmpty: root.querySelector('[data-bit-empty]'),
    resetByte: root.querySelector('[data-reset-byte-view]'),
    byteInspector: root.querySelector('[data-byte-inspector]'),
    bitTable: root.querySelector('[data-bit-table]'),
    topBytes: root.querySelector('[data-top-bytes]'),
  };

  const state = {
    index: null,
    runs: [],
    visible: new Set(),
    metric: 'loss',
    smoothing: 0,
    xView: null,
    selectedPoint: null,
    hoverPoint: null,
    drag: null,
    detail: null,
    selectedByte: null,
    bitView: null,
    bitDrag: null,
    refreshTimer: null,
  };

  const formatNumber = (value) => {
    if (!Number.isFinite(Number(value))) return '—';
    const number = Number(value);
    if (Math.abs(number) > 0 && Math.abs(number) < 0.001) return number.toExponential(3);
    return number.toLocaleString(undefined, { maximumFractionDigits: 6 });
  };

  const formatTime = (value) => {
    if (!value) return '—';
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString();
  };

  const escapeHtml = (value) =>
    String(value)
      .replaceAll('&', '&amp;')
      .replaceAll('<', '&lt;')
      .replaceAll('>', '&gt;')
      .replaceAll('"', '&quot;')
      .replaceAll("'", '&#039;');

  const byteLabel = (value) => {
    const byte = Number(value);
    const hex = `0x${byte.toString(16).padStart(2, '0').toUpperCase()}`;
    if (byte >= 32 && byte <= 126) return `${hex} “${String.fromCharCode(byte)}”`;
    if (byte === 10) return `${hex} newline`;
    if (byte === 9) return `${hex} tab`;
    return hex;
  };

  async function fetchJson(url) {
    const separator = url.includes('?') ? '&' : '?';
    const response = await fetch(`${url}${separator}published=${Date.now()}`, { cache: 'no-store' });
    if (!response.ok) throw new Error(`${response.status} ${response.statusText}`);
    return response.json();
  }

  function availableMetrics() {
    return [...new Set(state.runs.flatMap((run) => run.available_metrics || []))].sort((a, b) => {
      const order = ['loss', 'total_loss', 'language_loss', 'probe_cross_entropy', 'gradient_norm', 'learning_rate'];
      const ai = order.indexOf(a);
      const bi = order.indexOf(b);
      if (ai !== -1 || bi !== -1) return (ai === -1 ? 999 : ai) - (bi === -1 ? 999 : bi);
      return a.localeCompare(b);
    });
  }

  function setMetricOptions() {
    const metrics = availableMetrics();
    if (!metrics.includes(state.metric)) state.metric = metrics.includes('loss') ? 'loss' : metrics[0] || '';
    elements.metric.innerHTML = metrics
      .map((metric) => `<option value="${escapeHtml(metric)}">${escapeHtml(metric.replaceAll('_', ' '))}</option>`)
      .join('');
    elements.metric.value = state.metric;
  }

  function renderRunList() {
    elements.runList.innerHTML = state.runs
      .map((run, index) => {
        const checked = state.visible.has(run.id) ? 'checked' : '';
        const metrics = (run.available_metrics || []).map((metric) => metric.replaceAll('_', ' ')).join(', ') || 'summary only';
        return `<label class="run-item" style="--run-color:${colors[index % colors.length]}">
          <input type="checkbox" value="${escapeHtml(run.id)}" ${checked} aria-label="Show ${escapeHtml(run.label)}" />
          <span>
            <strong>${escapeHtml(run.label)}</strong>
            <span class="run-status" data-status="${escapeHtml(run.status)}">${escapeHtml(run.status)}</span>
            <small>${escapeHtml(run.model)} · ${run.series_points} point${run.series_points === 1 ? '' : 's'}</small>
            ${run.summary?.verdict ? `<small>${escapeHtml(run.summary.verdict.replaceAll('_', ' '))}</small>` : ''}
            <small>${escapeHtml(metrics)}</small>
          </span>
        </label>`;
      })
      .join('');
    elements.runList.querySelectorAll('input').forEach((input) => {
      input.addEventListener('change', () => {
        if (input.checked) state.visible.add(input.value);
        else state.visible.delete(input.value);
        state.xView = null;
        drawLossChart();
      });
    });
  }

  function smoothSeries(points) {
    if (!state.smoothing || points.length < 2) return points.map((point) => ({ ...point, display: point.value }));
    const alpha = state.smoothing;
    let smoothed = points[0].value;
    return points.map((point, index) => {
      if (index) smoothed = alpha * smoothed + (1 - alpha) * point.value;
      return { ...point, display: smoothed };
    });
  }

  function chartSeries() {
    return state.runs
      .map((run, index) => {
        const points = (run.series || [])
          .filter((row) => Number.isFinite(Number(row.metrics?.[state.metric])))
          .map((row) => ({
            step: Number(row.step),
            value: Number(row.metrics[state.metric]),
            metrics: row.metrics,
            run,
          }));
        return { run, color: colors[index % colors.length], points: smoothSeries(points) };
      })
      .filter((series) => state.visible.has(series.run.id) && series.points.length);
  }

  function fullXDomain(series = chartSeries()) {
    const steps = series.flatMap((row) => row.points.map((point) => point.step));
    if (!steps.length) return [0, 1];
    const min = Math.min(...steps);
    const max = Math.max(...steps);
    return min === max ? [min - 1, max + 1] : [min, max];
  }

  function fitCanvas(canvas, stage) {
    const rect = stage.getBoundingClientRect();
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.max(1, Math.round(rect.width * ratio));
    canvas.height = Math.max(1, Math.round(rect.height * ratio));
    const context = canvas.getContext('2d');
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    return { context, width: rect.width, height: rect.height };
  }

  function niceTicks(min, max, count = 5) {
    if (!Number.isFinite(min) || !Number.isFinite(max)) return [];
    if (min === max) return [min];
    const rough = (max - min) / Math.max(1, count);
    const magnitude = 10 ** Math.floor(Math.log10(Math.abs(rough)));
    const normalized = rough / magnitude;
    const nice = normalized >= 5 ? 5 : normalized >= 2 ? 2 : 1;
    const step = nice * magnitude;
    const start = Math.ceil(min / step) * step;
    const ticks = [];
    for (let value = start; value <= max + step * 0.1; value += step) ticks.push(value);
    return ticks;
  }

  function drawLossChart() {
    const { context, width, height } = fitCanvas(elements.lossCanvas, elements.lossStage);
    context.clearRect(0, 0, width, height);
    const series = chartSeries();
    if (!series.length) {
      elements.chartEmpty.hidden = false;
      elements.chartEmpty.textContent = `No visible run records “${state.metric.replaceAll('_', ' ')}”. Select another metric or series.`;
      return;
    }
    elements.chartEmpty.hidden = true;
    const full = fullXDomain(series);
    if (!state.xView) state.xView = [...full];
    const xMin = state.xView[0];
    const xMax = state.xView[1];
    const visiblePoints = series.flatMap((row) => row.points.filter((point) => point.step >= xMin && point.step <= xMax));
    const values = visiblePoints.map((point) => point.display);
    let yMin = Math.min(...values);
    let yMax = Math.max(...values);
    const yPadding = Math.max((yMax - yMin) * 0.12, Math.abs(yMax || 1) * 0.025, 1e-9);
    yMin -= yPadding;
    yMax += yPadding;
    const margin = { left: 70, right: 24, top: 24, bottom: 48 };
    const plot = { x: margin.left, y: margin.top, w: width - margin.left - margin.right, h: height - margin.top - margin.bottom };
    const xScale = (step) => plot.x + ((step - xMin) / (xMax - xMin || 1)) * plot.w;
    const yScale = (value) => plot.y + plot.h - ((value - yMin) / (yMax - yMin || 1)) * plot.h;
    context.font = '11px Consolas, monospace';
    context.textBaseline = 'middle';
    context.lineWidth = 1;
    const yTicks = niceTicks(yMin, yMax, 5);
    context.strokeStyle = '#d6e0e8';
    context.fillStyle = '#536477';
    yTicks.forEach((tick) => {
      const y = yScale(tick);
      context.beginPath(); context.moveTo(plot.x, y); context.lineTo(plot.x + plot.w, y); context.stroke();
      context.textAlign = 'right'; context.fillText(formatNumber(tick), plot.x - 10, y);
    });
    const xTicks = niceTicks(xMin, xMax, 6);
    xTicks.forEach((tick) => {
      const x = xScale(tick);
      context.beginPath(); context.moveTo(x, plot.y); context.lineTo(x, plot.y + plot.h); context.stroke();
      context.textAlign = 'center'; context.fillText(formatNumber(Math.round(tick)), x, plot.y + plot.h + 20);
    });
    context.fillStyle = '#10233a';
    context.textAlign = 'center';
    context.fillText('training step', plot.x + plot.w / 2, height - 12);
    context.save();
    context.translate(15, plot.y + plot.h / 2);
    context.rotate(-Math.PI / 2);
    context.fillText(state.metric.replaceAll('_', ' '), 0, 0);
    context.restore();
    series.forEach((row) => {
      context.beginPath();
      let started = false;
      row.points.forEach((point) => {
        if (point.step < xMin || point.step > xMax) return;
        const x = xScale(point.step);
        const y = yScale(point.display);
        if (!started) { context.moveTo(x, y); started = true; }
        else context.lineTo(x, y);
      });
      context.strokeStyle = row.color;
      context.lineWidth = 2;
      context.stroke();
      row.points.forEach((point) => {
        if (point.step < xMin || point.step > xMax) return;
        if (row.points.length < 20 || point === state.selectedPoint || point === state.hoverPoint) {
          context.beginPath();
          context.arc(xScale(point.step), yScale(point.display), point === state.selectedPoint ? 5 : 2.5, 0, Math.PI * 2);
          context.fillStyle = row.color;
          context.fill();
        }
      });
    });
    const marker = state.hoverPoint || state.selectedPoint;
    if (marker && marker.step >= xMin && marker.step <= xMax) {
      const x = xScale(marker.step);
      context.strokeStyle = '#10233a';
      context.setLineDash([4, 4]);
      context.beginPath(); context.moveTo(x, plot.y); context.lineTo(x, plot.y + plot.h); context.stroke();
      context.setLineDash([]);
    }
    elements.lossCanvas._chart = { plot, xScale, yScale, xMin, xMax, series, full };
  }

  function nearestPoint(clientX, clientY) {
    const chart = elements.lossCanvas._chart;
    if (!chart) return null;
    const rect = elements.lossCanvas.getBoundingClientRect();
    const x = clientX - rect.left;
    const y = clientY - rect.top;
    if (x < chart.plot.x || x > chart.plot.x + chart.plot.w || y < chart.plot.y || y > chart.plot.y + chart.plot.h) return null;
    let nearest = null;
    let distance = Infinity;
    chart.series.forEach((row) => row.points.forEach((point) => {
      if (point.step < chart.xMin || point.step > chart.xMax) return;
      const dx = chart.xScale(point.step) - x;
      const dy = chart.yScale(point.display) - y;
      const score = dx * dx + dy * dy;
      if (score < distance) { distance = score; nearest = point; }
    }));
    return nearest;
  }

  function positionTooltip(tooltip, stage, clientX, clientY) {
    const rect = stage.getBoundingClientRect();
    const left = Math.min(Math.max(clientX - rect.left + 14, 8), rect.width - 290);
    const top = Math.min(Math.max(clientY - rect.top + 14, 8), rect.height - 100);
    tooltip.style.left = `${left}px`;
    tooltip.style.top = `${top}px`;
  }

  function updateLossTooltip(point, event) {
    if (!point) { elements.lossTooltip.hidden = true; return; }
    elements.lossTooltip.innerHTML = `<strong>${escapeHtml(point.run.label)}</strong><br>step ${point.step.toLocaleString()}<br>raw ${escapeHtml(state.metric)}: ${formatNumber(point.value)}${state.smoothing ? `<br>smoothed: ${formatNumber(point.display)}` : ''}`;
    positionTooltip(elements.lossTooltip, elements.lossStage, event.clientX, event.clientY);
    elements.lossTooltip.hidden = false;
  }

  function updateStepLedger(point) {
    const rows = elements.stepLedger.querySelectorAll('dd');
    if (!point) {
      rows.forEach((row) => { row.textContent = '—'; });
      return;
    }
    rows[0].textContent = point.run.label;
    rows[1].textContent = point.step.toLocaleString();
    rows[2].textContent = `${state.metric}: ${formatNumber(point.value)}`;
    rows[3].textContent = Object.keys(point.metrics).join(', ');
    elements.chartReadout.textContent = `${point.run.label} · step ${point.step.toLocaleString()} · raw ${state.metric.replaceAll('_', ' ')} ${formatNumber(point.value)}`;
  }

  async function selectPoint(point) {
    state.selectedPoint = point;
    updateStepLedger(point);
    drawLossChart();
    if (!point) return;
    const snapshots = point.run.detail_snapshots || [];
    const exact = snapshots.find((snapshot) => Number(snapshot.step) === Number(point.step));
    if (!exact) {
      clearDetail(`No byte snapshot was recorded for ${point.run.label} at step ${point.step.toLocaleString()}.`);
      return;
    }
    await loadDetail(exact, point.run);
  }

  function clearDetail(message) {
    state.detail = null;
    state.selectedByte = null;
    state.bitView = null;
    elements.detailLabel.textContent = 'No detail snapshot selected';
    elements.bitEmpty.textContent = message;
    elements.bitEmpty.hidden = false;
    drawBitChart();
    renderByteInspector();
  }

  async function loadDetail(snapshot, run) {
    elements.detailLabel.textContent = `Loading ${snapshot.label}…`;
    try {
      const detail = await fetchJson(snapshot.data_url);
      state.detail = detail;
      state.selectedByte = detail.rows?.[0] || null;
      state.bitView = null;
      elements.detailLabel.textContent = `${run.label} · step ${Number(snapshot.step).toLocaleString()} · ${detail.rows.length} positions`;
      elements.bitEmpty.hidden = true;
      drawBitChart();
      renderByteInspector();
    } catch (error) {
      clearDetail(`Byte detail could not be loaded: ${error.message}`);
    }
  }

  function bitDomain() {
    const count = state.detail?.rows?.length || 0;
    if (!count) return [0, 1];
    if (!state.bitView) state.bitView = [0, count];
    return state.bitView;
  }

  function drawBitChart() {
    const { context, width, height } = fitCanvas(elements.bitCanvas, elements.bitStage);
    context.clearRect(0, 0, width, height);
    const rows = state.detail?.rows || [];
    if (!rows.length) return;
    const [start, end] = bitDomain();
    const margin = { left: 70, right: 20, top: 36, bottom: 42 };
    const plot = { x: margin.left, y: margin.top, w: width - margin.left - margin.right, h: height - margin.top - margin.bottom };
    const laneHeight = plot.h / 9;
    const columnWidth = plot.w / Math.max(1, end - start);
    const visible = rows.filter((row) => row.position >= start && row.position < end);
    const losses = visible.map((row) => Number(row.loss));
    const lossMax = Math.max(...losses, 1e-9);
    context.font = '11px Consolas, monospace';
    context.textBaseline = 'middle';
    visible.forEach((row) => {
      const x = plot.x + (row.position - start) * columnWidth;
      const lossRatio = Math.min(1, Number(row.loss) / lossMax);
      context.fillStyle = `rgba(184,68,46,${0.12 + lossRatio * 0.82})`;
      context.fillRect(x, plot.y, Math.max(1, columnWidth + 0.3), laneHeight - 1);
      row.bit_probability_one.forEach((probability, lane) => {
        const target = Number(row.target_bits[lane]);
        const predicted = Number(probability) >= 0.5 ? 1 : 0;
        const confidence = Math.abs(Number(probability) - 0.5) * 2;
        const rgb = predicted === target ? '19,95,189' : '184,68,46';
        context.fillStyle = `rgba(${rgb},${0.10 + confidence * 0.88})`;
        context.fillRect(x, plot.y + (lane + 1) * laneHeight, Math.max(1, columnWidth + 0.3), laneHeight - 1);
      });
    });
    context.fillStyle = '#10233a';
    context.textAlign = 'right';
    context.fillText('loss', plot.x - 10, plot.y + laneHeight / 2);
    for (let lane = 0; lane < 8; lane += 1) context.fillText(`b${7 - lane}`, plot.x - 10, plot.y + (lane + 1.5) * laneHeight);
    context.strokeStyle = '#cbd5df';
    context.lineWidth = 1;
    for (let lane = 0; lane <= 9; lane += 1) {
      const y = plot.y + lane * laneHeight;
      context.beginPath(); context.moveTo(plot.x, y); context.lineTo(plot.x + plot.w, y); context.stroke();
    }
    const tickStride = Math.max(1, Math.ceil((end - start) / 8));
    context.textAlign = 'center';
    for (let position = Math.ceil(start / tickStride) * tickStride; position < end; position += tickStride) {
      const x = plot.x + (position - start + 0.5) * columnWidth;
      context.fillText(String(position), x, plot.y + plot.h + 20);
    }
    if (state.selectedByte && state.selectedByte.position >= start && state.selectedByte.position < end) {
      const x = plot.x + (state.selectedByte.position - start) * columnWidth;
      context.strokeStyle = '#10233a';
      context.lineWidth = 2;
      context.strokeRect(x, plot.y, Math.max(2, columnWidth), plot.h);
    }
    elements.bitCanvas._chart = { plot, start, end, columnWidth, laneHeight, rows };
  }

  function byteAtEvent(event) {
    const chart = elements.bitCanvas._chart;
    if (!chart) return null;
    const rect = elements.bitCanvas.getBoundingClientRect();
    const x = event.clientX - rect.left;
    if (x < chart.plot.x || x >= chart.plot.x + chart.plot.w) return null;
    const position = Math.floor(chart.start + (x - chart.plot.x) / chart.columnWidth);
    return chart.rows.find((row) => row.position === position) || null;
  }

  function updateBitTooltip(row, event) {
    if (!row) { elements.bitTooltip.hidden = true; return; }
    elements.bitTooltip.innerHTML = `<strong>position ${row.position}</strong><br>target ${escapeHtml(byteLabel(row.target_byte))}<br>predicted ${escapeHtml(byteLabel(row.predicted_byte))}<br>loss ${formatNumber(row.loss)}`;
    positionTooltip(elements.bitTooltip, elements.bitStage, event.clientX, event.clientY);
    elements.bitTooltip.hidden = false;
  }

  function renderByteInspector() {
    const summary = elements.byteInspector.querySelector('.byte-summary');
    const row = state.selectedByte;
    if (!row) {
      summary.querySelector('strong').textContent = '—';
      summary.querySelector('p').textContent = 'Select a column in the bit view.';
      elements.bitTable.innerHTML = '';
      elements.topBytes.innerHTML = '';
      return;
    }
    summary.querySelector('strong').textContent = row.position.toLocaleString();
    summary.querySelector('p').innerHTML = `input ${escapeHtml(byteLabel(row.input_byte))}<br>target ${escapeHtml(byteLabel(row.target_byte))}<br>prediction ${escapeHtml(byteLabel(row.predicted_byte))}<br>target p ${formatNumber(row.target_probability)} · loss ${formatNumber(row.loss)}`;
    elements.bitTable.innerHTML = row.bit_probability_one
      .map((probability, index) => {
        const predicted = Number(probability) >= 0.5 ? 1 : 0;
        const target = Number(row.target_bits[index]);
        const confidence = Math.max(Number(probability), 1 - Number(probability));
        return `<tr data-correct="${predicted === target}"><td>b${7 - index}</td><td>${target}</td><td>${predicted}</td><td>${formatNumber(probability)}</td><td>${(confidence * 100).toFixed(1)}%</td></tr>`;
      })
      .join('');
    elements.topBytes.innerHTML = (row.top_bytes || [])
      .map((candidate) => `<li>${escapeHtml(byteLabel(candidate.byte))} · ${(Number(candidate.probability) * 100).toFixed(2)}%</li>`)
      .join('');
  }

  function resetLossView() {
    state.xView = null;
    drawLossChart();
  }

  function resetBitView() {
    state.bitView = null;
    drawBitChart();
  }

  async function loadFeed({ quiet = false } = {}) {
    if (!quiet) elements.status.textContent = 'Loading published telemetry…';
    root.dataset.feedState = 'loading';
    try {
      const index = await fetchJson(root.dataset.indexUrl);
      const oldVisibility = new Set(state.visible);
      const runs = await Promise.all(index.runs.map(async (summary, indexPosition) => {
        const run = await fetchJson(summary.data_url);
        run.color = colors[indexPosition % colors.length];
        return run;
      }));
      state.index = index;
      state.runs = runs;
      state.visible = new Set(runs.filter((run) => oldVisibility.has(run.id) || (!oldVisibility.size && run.available_metrics?.includes('loss'))).map((run) => run.id));
      if (!state.visible.size && runs[0]) state.visible.add(runs[0].id);
      elements.status.textContent = `${runs.length} published runs · ${runs.filter((run) => run.status === 'RUNNING').length} active`;
      elements.feedTime.textContent = formatTime(index.generated_at);
      elements.feedTime.dateTime = index.generated_at;
      elements.boundary.textContent = index.publication_boundary;
      root.dataset.feedState = 'ready';
      setMetricOptions();
      renderRunList();
      drawLossChart();
      if (!state.detail) {
        const detailRun = runs.find((run) => run.detail_snapshots?.length);
        if (detailRun) {
          const snapshot = detailRun.detail_snapshots[0];
          await loadDetail(snapshot, detailRun);
        }
      }
      scheduleRefresh();
    } catch (error) {
      root.dataset.feedState = 'error';
      elements.status.textContent = `Telemetry unavailable: ${error.message}`;
      elements.chartEmpty.hidden = false;
      elements.chartEmpty.textContent = 'The published snapshot could not be loaded.';
    }
  }

  function scheduleRefresh() {
    if (state.refreshTimer) window.clearTimeout(state.refreshTimer);
    if (!elements.autoRefresh.checked || !state.index) return;
    state.refreshTimer = window.setTimeout(() => loadFeed({ quiet: true }), Number(state.index.refresh_seconds || 30) * 1000);
  }

  elements.metric.addEventListener('change', () => {
    state.metric = elements.metric.value;
    state.xView = null;
    state.selectedPoint = null;
    updateStepLedger(null);
    drawLossChart();
  });
  elements.smoothing.addEventListener('input', () => {
    state.smoothing = Number(elements.smoothing.value) / 100;
    elements.smoothingValue.value = `${elements.smoothing.value}%`;
    drawLossChart();
  });
  elements.reset.addEventListener('click', resetLossView);
  elements.resetByte.addEventListener('click', resetBitView);
  elements.refresh.addEventListener('click', () => loadFeed());
  elements.autoRefresh.addEventListener('change', scheduleRefresh);

  elements.lossCanvas.addEventListener('pointermove', (event) => {
    if (state.drag) {
      const chart = elements.lossCanvas._chart;
      const delta = event.clientX - state.drag.clientX;
      if (Math.abs(delta) > 2) state.drag.moved = true;
      const stepDelta = -(delta / chart.plot.w) * (state.drag.view[1] - state.drag.view[0]);
      const width = state.drag.view[1] - state.drag.view[0];
      const full = chart.full;
      let min = state.drag.view[0] + stepDelta;
      min = Math.max(full[0], Math.min(min, full[1] - width));
      state.xView = [min, min + width];
      drawLossChart();
      return;
    }
    state.hoverPoint = nearestPoint(event.clientX, event.clientY);
    updateLossTooltip(state.hoverPoint, event);
    drawLossChart();
  });
  elements.lossCanvas.addEventListener('pointerleave', () => {
    if (!state.drag) { state.hoverPoint = null; elements.lossTooltip.hidden = true; drawLossChart(); }
  });
  elements.lossCanvas.addEventListener('pointerdown', (event) => {
    if (!elements.lossCanvas._chart) return;
    elements.lossCanvas.setPointerCapture(event.pointerId);
    state.drag = { clientX: event.clientX, view: [...state.xView], moved: false, point: nearestPoint(event.clientX, event.clientY) };
  });
  elements.lossCanvas.addEventListener('pointerup', (event) => {
    if (state.drag && !state.drag.moved && state.drag.point) selectPoint(state.drag.point);
    state.drag = null;
    elements.lossCanvas.releasePointerCapture(event.pointerId);
  });
  elements.lossCanvas.addEventListener('wheel', (event) => {
    const chart = elements.lossCanvas._chart;
    if (!chart) return;
    event.preventDefault();
    const rect = elements.lossCanvas.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(1, (event.clientX - rect.left - chart.plot.x) / chart.plot.w));
    const currentWidth = chart.xMax - chart.xMin;
    const fullWidth = chart.full[1] - chart.full[0];
    const nextWidth = Math.max(fullWidth / 200, Math.min(fullWidth, currentWidth * Math.exp(event.deltaY * 0.0015)));
    const anchor = chart.xMin + ratio * currentWidth;
    let min = anchor - ratio * nextWidth;
    min = Math.max(chart.full[0], Math.min(min, chart.full[1] - nextWidth));
    state.xView = [min, min + nextWidth];
    drawLossChart();
  }, { passive: false });
  elements.lossCanvas.addEventListener('dblclick', resetLossView);

  elements.bitCanvas.addEventListener('pointermove', (event) => updateBitTooltip(byteAtEvent(event), event));
  elements.bitCanvas.addEventListener('pointerleave', () => { elements.bitTooltip.hidden = true; });
  elements.bitCanvas.addEventListener('pointerdown', (event) => {
    if (!elements.bitCanvas._chart) return;
    elements.bitCanvas.setPointerCapture(event.pointerId);
    state.bitDrag = { clientX: event.clientX, view: [...bitDomain()], moved: false, row: byteAtEvent(event) };
  });
  elements.bitCanvas.addEventListener('pointermove', (event) => {
    if (!state.bitDrag) return;
    const chart = elements.bitCanvas._chart;
    const delta = event.clientX - state.bitDrag.clientX;
    if (Math.abs(delta) > 2) state.bitDrag.moved = true;
    const span = state.bitDrag.view[1] - state.bitDrag.view[0];
    const shift = -(delta / chart.plot.w) * span;
    const count = state.detail.rows.length;
    let start = state.bitDrag.view[0] + shift;
    start = Math.max(0, Math.min(start, count - span));
    state.bitView = [start, start + span];
    drawBitChart();
  });
  elements.bitCanvas.addEventListener('pointerup', (event) => {
    if (state.bitDrag && !state.bitDrag.moved && state.bitDrag.row) {
      state.selectedByte = state.bitDrag.row;
      renderByteInspector();
      drawBitChart();
    }
    state.bitDrag = null;
    elements.bitCanvas.releasePointerCapture(event.pointerId);
  });
  elements.bitCanvas.addEventListener('wheel', (event) => {
    const chart = elements.bitCanvas._chart;
    if (!chart || !state.detail) return;
    event.preventDefault();
    const rect = elements.bitCanvas.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(1, (event.clientX - rect.left - chart.plot.x) / chart.plot.w));
    const span = chart.end - chart.start;
    const count = state.detail.rows.length;
    const nextSpan = Math.max(8, Math.min(count, span * Math.exp(event.deltaY * 0.0015)));
    const anchor = chart.start + ratio * span;
    let start = anchor - ratio * nextSpan;
    start = Math.max(0, Math.min(start, count - nextSpan));
    state.bitView = [start, start + nextSpan];
    drawBitChart();
  }, { passive: false });
  elements.bitCanvas.addEventListener('dblclick', resetBitView);

  const resize = new ResizeObserver(() => { drawLossChart(); drawBitChart(); });
  resize.observe(elements.lossStage);
  resize.observe(elements.bitStage);

  loadFeed();
})();
