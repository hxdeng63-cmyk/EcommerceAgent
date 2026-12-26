import { AlertTriangle, ShieldAlert } from 'lucide-react';
import type { ApiDecompositionRow, ApiTerminalResponse, RowCategory } from '../api/contract';
import { categoryLabel, rowLabel, ratioLabel, ratioValue, formatDelta, formatMetricValue, responseUnit } from '../utils/format';

export type CategoryFilter = 'ALL' | RowCategory;

interface PriceVolumeChartProps {
  response: ApiTerminalResponse | null;
  selectedCategory: CategoryFilter;
  onSelectCategory: (cat: CategoryFilter) => void;
}

interface WaterfallBar {
  label: string;
  start: number;
  end: number;
  displayValue: string;
  color: string;
  kind: 'base' | 'volume' | 'price' | 'final';
}

function WaterfallSvg({
  title,
  desc,
  bars,
  unit,
}: {
  title: string;
  desc: string;
  bars: WaterfallBar[];
  unit: string;
}) {
  const width = 560;
  const height = 240;
  const padLeft = 76;
  const padRight = 22;
  const padTop = 34;
  const padBottom = 46;
  const plotW = width - padLeft - padRight;
  const plotH = height - padTop - padBottom;

  const allVals = bars.flatMap((bar) => [bar.start, bar.end, 0]);
  const rawMax = Math.max(...allVals, 100);
  const rawMin = Math.min(...allVals, 0);
  const magnitude = Math.max(Math.abs(rawMax), Math.abs(rawMin), 1);
  const roughStep = magnitude / 4;
  const power = 10 ** Math.floor(Math.log10(roughStep));
  const normalized = roughStep / power;
  const niceFactor = normalized <= 1 ? 1 : normalized <= 2 ? 2 : normalized <= 5 ? 5 : 10;
  const niceStep = niceFactor * power;
  const yMax = Math.ceil((rawMax * 1.08) / niceStep) * niceStep;
  const yMin = rawMin < 0 ? Math.floor((rawMin * 1.08) / niceStep) * niceStep : 0;

  const toY = (val: number) => padTop + ((yMax - val) / Math.max(yMax - yMin, 1)) * plotH;
  const stepW = plotW / bars.length;
  const barW = Math.min(72, stepW * 0.56);
  const tickValues: number[] = [];
  for (let tick = yMin; tick <= yMax; tick += niceStep) {
    tickValues.push(Number(tick.toFixed(10)));
  }

  return (
    <div className="chart-svg-wrap">
      <svg
        className="chart-svg"
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label={`${title}：${desc}`}
      >
        <title>{title}</title>
        <desc>{desc}</desc>
        {tickValues.map((tick) => {
          const y = toY(tick);
          return (
            <g key={tick}>
              <line
                x1={padLeft}
                x2={width - padRight}
                y1={y}
                y2={y}
                stroke="rgba(15, 23, 42, 0.08)"
                strokeDasharray={tick === 0 ? undefined : '4 4'}
              />
              <text
                x={padLeft - 8}
                y={y + 4}
                textAnchor="end"
                fill="#566275"
                fontSize="12"
                style={{ fontVariantNumeric: 'tabular-nums' }}
              >
                {formatMetricValue(tick, unit)}
              </text>
            </g>
          );
        })}
        {bars.map((bar, index) => {
          const cx = padLeft + stepW * index + stepW / 2;
          const x = cx - barW / 2;
          const y1 = toY(bar.start);
          const y2 = toY(bar.end);
          const isZeroDelta = bar.start === bar.end && (bar.kind === 'volume' || bar.kind === 'price');
          const top = Math.min(y1, y2);
          const rectH = isZeroDelta ? 4 : Math.max(Math.abs(y2 - y1), 4);
          const rectY = isZeroDelta ? y1 - 2 : top;
          const labelY = Math.max(16, rectY - 8);
          const nextBar = bars[index + 1];
          const connectorX2 = nextBar ? padLeft + stepW * (index + 1) + stepW / 2 - barW / 2 : 0;
          return (
            <g key={bar.label}>
              {nextBar && (
                <line
                  x1={x + barW}
                  x2={connectorX2}
                  y1={y2}
                  y2={y2}
                  stroke="rgba(15, 23, 42, 0.22)"
                  strokeWidth="1.2"
                  strokeDasharray="3 3"
                />
              )}
              <rect x={x} y={rectY} width={barW} height={rectH} rx="6" fill={bar.color} />
              <text
                x={cx}
                y={labelY}
                textAnchor="middle"
                fill="#111827"
                fontSize="13.5"
                fontWeight="700"
                style={{ fontVariantNumeric: 'tabular-nums' }}
              >
                {bar.displayValue}
              </text>
              <text x={cx} y={height - 16} textAnchor="middle" fill="#3f4a5c" fontSize="13" fontWeight="500">
                {bar.label}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

function EmptyChart({ response }: { response: ApiTerminalResponse | null }) {
  const isDenied = response?.status === 'denied';
  return (
    <div className="drawer-panel">
      <div className={`info-block ${isDenied ? 'gap' : ''}`} role="region" aria-label="暂无可绘制数据">
        <h3 className="info-block-title">
          <ShieldAlert size={15} aria-hidden="true" />
          {isDenied ? '权限受限：当前响应不包含可展示图表' : '当前回复未返回结构化数据行'}
        </h3>
        <p className="answer-text" style={{ fontSize: '13px' }}>
          {response
            ? response.answer
            : '请先发起提问，工作台将完全依据接口返回的 rows 与 evidence 渲染。'}
        </p>
      </div>
    </div>
  );
}

function isCompleteDecomposition(row: ApiDecompositionRow): boolean {
  return (
    row.before !== null &&
    row.after !== null &&
    row.volume !== null &&
    row.price !== null
  );
}

function MetricComparison({
  response,
  activeRow,
  onSelectCategory,
}: {
  response: ApiTerminalResponse;
  activeRow: ApiDecompositionRow;
  onSelectCategory: (category: CategoryFilter) => void;
}) {
  const unit = responseUnit(response);
  const maxAbs = Math.max(1, ...response.rows.map((row) => Math.abs(row.after ?? 0)));
  const visibleRows = response.rows.slice(0, 12);

  return (
    <>
      <div className="kpi-grid cols-3 num">
        <div className="kpi-tile">
          <span className="kpi-label">{rowLabel(activeRow)}</span>
          <span className="kpi-value">{formatMetricValue(activeRow.after, unit)}</span>
          {ratioLabel(activeRow) && <span className="kpi-sub">{ratioLabel(activeRow)} {ratioValue(activeRow)}</span>}
        </div>
        <div className="kpi-tile">
          <span className="kpi-label">返回结构</span>
          <span className="kpi-value">{response.rows.length} 行</span>
          <span className="kpi-sub">{unit ? `单位：${unit}` : '单位以服务端口径为准'}</span>
        </div>
      </div>

      <section className="panel-card" aria-label={`${categoryLabel(activeRow.category)}指标值对比`}>
        <div className="panel-card-head">
          <div>
            <h3 className="panel-card-title">指标值对比</h3>
            <div className="panel-card-sub">
              按本次返回行展示{unit ? `（${unit}）` : ''}；点击行可切换焦点，不补造缺失值。
            </div>
          </div>
          <span className="status-pill verified">接口返回值</span>
        </div>
        <div className="metric-compare-list">
          {visibleRows.map((row) => {
            const percent = row.after === null ? 0 : Math.min(100, (Math.abs(row.after) / maxAbs) * 100);
            return (
              <button
                key={rowLabel(row)}
                type="button"
                className={`metric-compare-row ${row === activeRow ? 'selected' : ''}`}
                onClick={() => onSelectCategory(rowLabel(row))}
                aria-pressed={row === activeRow}
              >
                <span className="metric-compare-name">{rowLabel(row)}</span>
                <span className="metric-bar-track" aria-hidden="true">
                  <span
                    className="metric-bar-fill"
                    style={{
                      width: `${percent}%`,
                      background: row.after !== null && row.after < 0 ? '#b91c1c' : '#0066cc',
                    }}
                  />
                </span>
                <span className={`metric-compare-value num ${row.after === null ? 'text-warn' : ''}`}>
                  {formatMetricValue(row.after, unit)}
                </span>
              </button>
            );
          })}
        </div>
        {response.rows.length > visibleRows.length && (
          <p className="panel-card-sub">
            图表展示前 {visibleRows.length} 行；完整 {response.rows.length} 行请在表格视图查看。
          </p>
        )}
      </section>
    </>
  );
}

export function PriceVolumeChart({
  response,
  selectedCategory,
  onSelectCategory,
}: PriceVolumeChartProps) {
  if (!response || response.rows.length === 0) {
    return <EmptyChart response={response} />;
  }

  const rows = response.rows;
  const activeRow =
    selectedCategory === 'ALL'
      ? rows.find((row) => row.category === 'TOTAL') ?? rows[0]
      : rows.find((row) => rowLabel(row) === selectedCategory) ?? rows[0];
  const unit = responseUnit(response);
  const isDecomposition = rows.some(
    (row) => row.before !== null && (row.volume !== null || row.price !== null),
  );

  if (!isDecomposition) {
    return (
      <div className="drawer-panel">
        <MetricComparison
          response={response}
          activeRow={activeRow}
          onSelectCategory={onSelectCategory}
        />
      </div>
    );
  }

  const { delta, pctText } = formatDelta(activeRow.before, activeRow.after);
  const complete = isCompleteDecomposition(activeRow);
  const bars: WaterfallBar[] | null = complete
    ? [
        {
          label: '期初',
          start: 0,
          end: activeRow.before as number,
          displayValue: formatMetricValue(activeRow.before, unit),
          color: '#334155',
          kind: 'base',
        },
        {
          label: '销量贡献',
          start: activeRow.before as number,
          end: (activeRow.before as number) + (activeRow.volume as number),
          displayValue: formatMetricValue(activeRow.volume, unit, { signed: true }),
          color: (activeRow.volume as number) >= 0 ? '#0066cc' : '#b91c1c',
          kind: 'volume',
        },
        {
          label: '单价贡献',
          start: (activeRow.before as number) + (activeRow.volume as number),
          end: activeRow.after as number,
          displayValue: formatMetricValue(activeRow.price, unit, { signed: true }),
          color: (activeRow.price as number) >= 0 ? '#0f766e' : '#b91c1c',
          kind: 'price',
        },
        {
          label: '期末',
          start: 0,
          end: activeRow.after as number,
          displayValue: formatMetricValue(activeRow.after, unit),
          color: '#1d4ed8',
          kind: 'final',
        },
      ]
    : null;
  const chartTitle = `${categoryLabel(activeRow.category)} · 量价桥拆解`;
  const chartDesc = bars
    ? bars.map((bar) => `${bar.label} ${bar.displayValue}`).join('；')
    : '存在缺失字段，未绘制完整量价桥。';

  return (
    <div className="drawer-panel">
      <div className="kpi-grid cols-3 num">
        <div className="kpi-tile">
          <span className="kpi-label">{categoryLabel(activeRow.category)} · 期初</span>
          <span className="kpi-value">{formatMetricValue(activeRow.before, unit)}</span>
          <span className="kpi-sub">来自接口 rows</span>
        </div>
        <div className={`kpi-tile ${activeRow.after === null ? 'warn' : ''}`}>
          <span className="kpi-label">{categoryLabel(activeRow.category)} · 期末</span>
          <span className="kpi-value">{formatMetricValue(activeRow.after, unit)}</span>
          <span className="kpi-sub">
            {delta === null ? '字段缺失，未补零' : `${formatMetricValue(delta, unit, { signed: true })}（${pctText}）`}
          </span>
        </div>
        <div className="kpi-tile">
          <span className="kpi-label">量 / 价贡献</span>
          <span className="kpi-value">
            {formatMetricValue(activeRow.volume, unit, { signed: true })} /{' '}
            {formatMetricValue(activeRow.price, unit, { signed: true })}
          </span>
          <span className="kpi-sub">先量后价 · 算术恒等式</span>
        </div>
      </div>

      <section className="panel-card" aria-label={chartTitle}>
        <div className="panel-card-head">
          <div>
            <h3 className="panel-card-title">{chartTitle}</h3>
            <div className="panel-card-sub">
              公式：销量贡献=(新量-旧量)×旧价；单价贡献=新量×(新价-旧价)（仅算术拆解）
            </div>
          </div>
          <span className={`status-pill ${bars ? 'verified' : 'missing'}`}>
            {bars ? '恒等式已闭合' : '存在缺口 · 禁止补零'}
          </span>
        </div>
        {bars ? (
          <WaterfallSvg title={chartTitle} desc={chartDesc} bars={bars} unit={unit} />
        ) : (
          <div className="info-block gap" role="region" aria-label="缺失数据阻断图表提示">
            <h4 className="info-block-title">
              <AlertTriangle size={15} aria-hidden="true" />
              「{categoryLabel(activeRow.category)}」存在缺失字段，未绘制完整量价桥
            </h4>
            <p className="answer-text" style={{ fontSize: '13px' }}>
              {response.gaps.length > 0
                ? response.gaps.join(' ')
                : '返回行包含 null 字段；未补零，也未使用本地数据填补。'}
            </p>
          </div>
        )}
      </section>

      {rows.length > 1 && (
        <section className="panel-card" aria-label="返回行下钻">
          <div className="panel-card-head">
            <div>
              <h3 className="panel-card-title">已授权返回行下钻</h3>
              <div className="panel-card-sub">仅展示接口本次返回的 {rows.length} 行数据</div>
            </div>
            {selectedCategory !== 'ALL' && (
              <button type="button" className="notice-link-btn" onClick={() => onSelectCategory('ALL')}>
                返回默认视角
              </button>
            )}
          </div>
          <div className="cat-cards">
            {rows.map((row) => {
              const incomplete = !isCompleteDecomposition(row);
              const rowDelta = formatDelta(row.before, row.after);
              return (
                <button
                  key={rowLabel(row)}
                  type="button"
                  className={`cat-card num ${activeRow.category === row.category ? 'selected' : ''} ${incomplete ? 'missing' : ''}`}
                  onClick={() => onSelectCategory(rowLabel(row))}
                  aria-pressed={activeRow.category === row.category}
                >
                  <div className="cat-card-top">
                    <span className="cat-name">{rowLabel(row)}</span>
                    <span className={`status-pill ${incomplete ? 'missing' : 'verified'}`}>
                      {incomplete ? '字段缺失' : rowDelta.pctText}
                    </span>
                  </div>
                  <div className="cat-metrics">
                    <div>
                      {formatMetricValue(row.before, unit)} →{' '}
                      <strong className={incomplete ? 'text-warn' : ''}>
                        {formatMetricValue(row.after, unit)}
                      </strong>
                    </div>
                    <div>
                      量 {formatMetricValue(row.volume, unit, { signed: true })} · 价{' '}
                      {formatMetricValue(row.price, unit, { signed: true })}
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        </section>
      )}
    </div>
  );
}
