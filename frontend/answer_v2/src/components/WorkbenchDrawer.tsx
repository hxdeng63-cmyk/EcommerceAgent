import { type RefObject } from 'react';
import { Drawer } from '@base-ui/react/drawer';
import { Tabs } from '@base-ui/react/tabs';
import { X, BarChart3, Table2, ShieldCheck, AlertTriangle, FileCheck2, BookOpen } from 'lucide-react';
import type { ApiTerminalResponse, DemoRole, RowCategory } from '../api/contract';
import { categoryLabel, rowLabel, roleLabel, statusLabel } from '../utils/format';
import { PriceVolumeChart, type CategoryFilter } from './PriceVolumeChart';
import { DataTableView } from './DataTableView';

export type WorkbenchTab = 'chart' | 'table' | 'evidence';

interface WorkbenchDrawerProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  isDesktop: boolean;
  role: DemoRole;
  response: ApiTerminalResponse | null;
  activeTab: WorkbenchTab;
  onTabChange: (tab: WorkbenchTab) => void;
  selectedCategory: CategoryFilter;
  onSelectCategory: (cat: CategoryFilter) => void;
  returnFocusRef: RefObject<HTMLElement | null>;
}

export function WorkbenchDrawer({
  open,
  onOpenChange,
  isDesktop,
  role,
  response,
  activeTab,
  onTabChange,
  selectedCategory,
  onSelectCategory,
  returnFocusRef,
}: WorkbenchDrawerProps) {
  const rows = response?.rows ?? [];
  const availableCategories: RowCategory[] = rows.map(rowLabel);
  const evidences = response?.evidence ?? [];
  const isWarn = response?.status === 'partial' || response?.status === 'denied' || response?.status === 'error';

  return (
    <Drawer.Root
      open={open}
      onOpenChange={onOpenChange}
      swipeDirection={isDesktop ? 'right' : 'down'}
      modal={true}
    >
      <Drawer.Portal>
        <Drawer.Backdrop className="drawer-backdrop" />
        <Drawer.Viewport className="drawer-viewport">
          <Drawer.VirtualKeyboardProvider>
            <Drawer.Popup
              className="drawer-popup"
              data-testid="workbench-drawer"
              finalFocus={returnFocusRef}
            >
              <div className="drawer-grab-handle" aria-hidden="true" />

              <header className="drawer-header">
                <div className="drawer-title-group">
                  <div className="drawer-title-row">
                    <Drawer.Title className="drawer-title">分析工作台</Drawer.Title>
                    <span className={`status-pill ${isWarn ? 'missing' : 'verified'}`}>
                      {response ? statusLabel(response.status) : '等待返回数据'}
                    </span>
                  </div>
                  <Drawer.Description className="drawer-desc">
                    {roleLabel(role)} · 真实只读模式（仅由接口返回驱动）
                  </Drawer.Description>
                </div>

                <Drawer.Close className="drawer-close-btn" aria-label="关闭分析工作台" data-testid="drawer-close">
                  <X size={18} aria-hidden="true" />
                </Drawer.Close>
              </header>

              <Tabs.Root
                value={activeTab}
                onValueChange={(val) => onTabChange(val as WorkbenchTab)}
                style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0 }}
              >
                <div className="drawer-toolbar">
                  <Tabs.List className="segmented full" aria-label="工作台视图切换">
                    <Tabs.Tab value="chart" className="segmented-tab">
                      <BarChart3 size={14} aria-hidden="true" />
                      <span>数据图表</span>
                    </Tabs.Tab>
                    <Tabs.Tab value="table" className="segmented-tab">
                      <Table2 size={14} aria-hidden="true" />
                      <span>指标表格</span>
                    </Tabs.Tab>
                    <Tabs.Tab value="evidence" className="segmented-tab">
                      <ShieldCheck size={14} aria-hidden="true" />
                      <span>证据与口径</span>
                    </Tabs.Tab>
                  </Tabs.List>

                  {availableCategories.length > 0 && (
                    <div className="drawer-toolbar-row">
                      <Tabs.Root
                        value={
                          selectedCategory === 'ALL' || availableCategories.includes(selectedCategory)
                            ? selectedCategory
                            : 'ALL'
                        }
                        onValueChange={(val) => onSelectCategory(val as CategoryFilter)}
                      >
                        <Tabs.List className="segmented" aria-label="已返回行下钻切换">
                          <Tabs.Tab value="ALL" className="segmented-tab">
                            {availableCategories.length === 1 ? '全部返回行' : '总览'}
                          </Tabs.Tab>
                          {availableCategories.map((cat) => (
                            <Tabs.Tab key={cat} value={cat} className="segmented-tab">
                              {categoryLabel(cat)}
                            </Tabs.Tab>
                          ))}
                        </Tabs.List>
                      </Tabs.Root>
                    </div>
                  )}
                </div>

                <div className="drawer-body">
                  <Tabs.Panel value="chart">
                    <PriceVolumeChart
                      response={response}
                      selectedCategory={selectedCategory}
                      onSelectCategory={onSelectCategory}
                    />
                  </Tabs.Panel>

                  <Tabs.Panel value="table">
                    <DataTableView
                      response={response}
                      selectedCategory={selectedCategory}
                      onSelectCategory={onSelectCategory}
                    />
                  </Tabs.Panel>

                  <Tabs.Panel value="evidence">
                    <div className="drawer-panel">
                      <section className="info-block">
                        <h3 className="info-block-title">返回口径（scope）与边界说明</h3>
                        <p className="answer-text" style={{ fontSize: '13px' }}>
                          {response?.scope || '暂无返回口径。'}
                        </p>
                        {response && response.gaps.length > 0 && (
                          <div style={{ marginTop: 4 }}>
                            <strong style={{ fontSize: 12.5, color: '#92400e' }}>缺口 / 冲突：</strong>
                            <ul className="info-list" style={{ fontSize: '12.5px' }}>
                              {response.gaps.map((g) => (
                                <li key={g}>{g}</li>
                              ))}
                            </ul>
                          </div>
                        )}
                        {response && response.hypotheses.length > 0 && (
                          <div style={{ marginTop: 4 }}>
                            <strong style={{ fontSize: 12.5, color: '#3f4a5c' }}>待证假设（未验证）：</strong>
                            <ul className="info-list" style={{ fontSize: '12.5px' }}>
                              {response.hypotheses.map((h) => (
                                <li key={h}>{h}</li>
                              ))}
                            </ul>
                          </div>
                        )}
                        {response && response.needed.length > 0 && (
                          <div style={{ marginTop: 4 }}>
                            <strong style={{ fontSize: 12.5, color: '#3f4a5c' }}>所需补充数据：</strong>
                            <ul className="info-list" style={{ fontSize: '12.5px' }}>
                              {response.needed.map((n) => (
                                <li key={n}>{n}</li>
                              ))}
                            </ul>
                          </div>
                        )}
                      </section>

                      <section className="panel-card" aria-label="证据记录列表">
                        <div className="panel-card-head">
                          <h3 className="panel-card-title">证据明细（{evidences.length} 条）</h3>
                          <span className="panel-card-sub">严格仅显示接口返回的授权证据</span>
                        </div>

                        {evidences.length === 0 ? (
                          <p className="answer-text" style={{ fontSize: '13px' }}>
                            当前响应未附带底层证据条目。
                          </p>
                        ) : (
                          <div className="evidence-grid">
                            {evidences.map((ev) => {
                              const isMissing = /缺失|未知|缺口/.test(ev.source) || /未知|缺失/.test(ev.detail);
                              const isPublic = ev.id.startsWith('PUB-') || ev.source.includes('公开') || ev.source.includes('行业') || ev.source.includes('白皮书');
                              return (
                                <article
                                  key={ev.id}
                                  className={`evidence-card ${isMissing ? 'partial' : ''}`}
                                >
                                  <div className="cat-card-top">
                                    <span className="mono" style={{ fontWeight: 700, fontSize: 13.5 }}>
                                      {isMissing ? (
                                        <AlertTriangle size={13} style={{ verticalAlign: -2, marginRight: 4 }} aria-hidden="true" />
                                      ) : isPublic ? (
                                        <BookOpen size={13} style={{ verticalAlign: -2, marginRight: 4 }} aria-hidden="true" />
                                      ) : (
                                        <FileCheck2 size={13} style={{ verticalAlign: -2, marginRight: 4 }} aria-hidden="true" />
                                      )}
                                      {ev.id}
                                    </span>
                                    <span className={`status-pill ${isMissing ? 'missing' : isPublic ? 'neutral' : 'verified'}`}>
                                      {isMissing ? '缺口' : isPublic ? '公共资料' : '已核实'}
                                    </span>
                                  </div>
                                  <div style={{ fontSize: 12.5, color: '#111827', fontWeight: 600 }}>
                                    {ev.source}
                                  </div>
                                  <div style={{ fontSize: 12.5, color: '#3f4a5c' }}>{ev.detail}</div>
                                  {(ev.published_at || ev.retrieved_at) && (
                                    <div className="num" style={{ fontSize: 11.5, color: '#566275' }}>
                                      {ev.published_at ? `发布：${ev.published_at}` : ''}
                                      {ev.published_at && ev.retrieved_at ? ' · ' : ''}
                                      {ev.retrieved_at ? `检索：${ev.retrieved_at}` : ''}
                                    </div>
                                  )}
                                </article>
                              );
                            })}
                          </div>
                        )}
                      </section>
                    </div>
                  </Tabs.Panel>
                </div>
              </Tabs.Root>
            </Drawer.Popup>
          </Drawer.VirtualKeyboardProvider>
        </Drawer.Viewport>
      </Drawer.Portal>
    </Drawer.Root>
  );
}
