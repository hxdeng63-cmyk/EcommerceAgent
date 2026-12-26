import { ShieldAlert } from 'lucide-react';
import type { ApiTerminalResponse, RowCategory } from '../api/contract';
import {
  categoryLabel, rowLabel, ratioLabel, ratioValue,
  formatDelta,
  formatMetricValue,
  responseUnit,
} from '../utils/format';

interface DataTableViewProps {
  response: ApiTerminalResponse | null;
  selectedCategory: 'ALL' | RowCategory;
  onSelectCategory: (cat: 'ALL' | RowCategory) => void;
}

export function DataTableView({
  response,
  selectedCategory,
  onSelectCategory,
}: DataTableViewProps) {
  if (!response || response.rows.length === 0) {
    return (
      <div className="drawer-panel">
        <div className={`info-block ${response?.status === 'denied' ? 'gap' : ''}`}>
          <h3 className="info-block-title">
            <ShieldAlert size={15} aria-hidden="true" />
            无可展示表格行
          </h3>
          <p className="answer-text" style={{ fontSize: '13px' }}>
            {response ? response.answer : '暂无接口返回数据。表格仅渲染返回 rows，不会本地补全。'}
          </p>
        </div>
      </div>
    );
  }

  const displayRows =
    selectedCategory === 'ALL'
      ? response.rows
      : response.rows.filter((r) => rowLabel(r) === selectedCategory);

  const visibleRows = displayRows.length > 0 ? displayRows : response.rows;
  const unit = responseUnit(response);
  const ratio = ratioLabel(visibleRows[0]);
  const hasPeriod = visibleRows.some(r => r.period);
  const isDecomposition = response.rows.some(
    (r) => r.volume !== null || r.price !== null || r.before !== null,
  );

  return (
    <div className="drawer-panel">
      <div className="table-card-wrap">
        <div className="table-caption-bar" id="decomp-table-caption">
          等价数据表 · 严格按接口返回 rows 渲染（{response.scope}）
        </div>
        <div className="table-scroll" role="region" aria-labelledby="decomp-table-caption">
          <table className="data-table num">
            <caption className="sr-only">
              等价数据表：{response.scope}
            </caption>
            <thead>
              <tr>
                <th scope="col" className="left">类别</th>
                {hasPeriod && <th scope="col">月份</th>}
                {isDecomposition && <th scope="col">期初</th>}
                <th scope="col">{unit === 'BRL' ? '金额' : '指标值'}{unit ? '（' + unit + '）' : ''}</th>
                {ratio && <th scope="col">{ratio}（%）</th>}
                {isDecomposition && <th scope="col">变动额</th>}
                {isDecomposition && <th scope="col">销量贡献</th>}
                {isDecomposition && <th scope="col">单价贡献</th>}
              </tr>
            </thead>
            <tbody>
              {visibleRows.map((row) => {
                const missing = row.after === null || (isDecomposition && (row.volume === null || row.price === null));
                const { delta, pctText } = formatDelta(row.before, row.after);
                return (
                  <tr
                    key={rowLabel(row)}
                    className={`${missing ? 'missing-row' : ''} ${row.category === 'TOTAL' ? 'total-row' : ''}`}
                  >
                    <th scope="row" className="left">
                      <button
                        type="button"
                        className="notice-link-btn"
                        style={{ padding: '2px 4px', marginLeft: '-4px' }}
                        onClick={() => onSelectCategory(rowLabel(row))}
                      >
                        {categoryLabel(row.category)}
                      </button>
                    </th>
                    {hasPeriod && <td>{row.period ?? '—'}</td>}
                    {isDecomposition && <td>{formatMetricValue(row.before, unit)}</td>}
                    <td className={row.after === null ? 'text-warn' : ''}>
                      {formatMetricValue(row.after, unit)}
                    </td>
                    {ratio && <td>{ratioValue(row)}</td>}
                    {isDecomposition && <td className={delta === null ? 'text-warn' : delta < 0 ? 'text-neg' : delta > 0 ? 'text-pos' : ''}>
                      {delta === null ? (
                        '不可计算'
                      ) : (
                        <>
                          {formatMetricValue(delta, unit, { signed: true })}
                          <span className="cell-sub">{pctText}</span>
                        </>
                      )}
                    </td>}
                    {isDecomposition && (
                      <td className={row.volume === null ? 'text-warn' : row.volume < 0 ? 'text-neg' : row.volume > 0 ? 'text-pos' : ''}>
                        {formatMetricValue(row.volume, unit, { signed: true })}
                      </td>
                    )}
                    {isDecomposition && (
                      <td className={row.price === null ? 'text-warn' : row.price < 0 ? 'text-neg' : row.price > 0 ? 'text-pos' : ''}>
                        {formatMetricValue(row.price, unit, { signed: true })}
                      </td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      <div className="info-block">
        <h3 className="info-block-title">口径与约束</h3>
        <p className="answer-text" style={{ fontSize: '13px' }}>{response.scope}</p>
        {response.gaps.length > 0 && (
          <ul className="info-list" style={{ fontSize: '12.5px', color: '#78350f' }}>
            {response.gaps.map((g) => (
              <li key={g}>{g}</li>
            ))}
          </ul>
        )}
        <p className="answer-text" style={{ fontSize: '12.5px', color: '#566275' }}>
          严格说明：表格仅显示本次接口返回的授权行与数值；缺失字段保持 null（显示「缺失/不可算」），绝不补零、绝不从汇总或本地静态数据反推受限品类。
        </p>
      </div>
    </div>
  );
}
