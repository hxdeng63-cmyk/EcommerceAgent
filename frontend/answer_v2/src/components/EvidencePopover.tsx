import { Popover } from '@base-ui/react/popover';
import { FileCheck2, AlertTriangle, BookOpen, X } from 'lucide-react';
import type { ApiEvidenceItem } from '../api/contract';

interface EvidencePopoverProps {
  record: ApiEvidenceItem;
}

export function EvidencePopover({ record }: EvidencePopoverProps) {
  const isMissing = /缺失|未知|缺口/.test(record.source) || /未知|缺失/.test(record.detail);
  const isPublic = Boolean(record.source.includes('公开') || record.source.includes('行业') || record.source.includes('白皮书') || record.id.startsWith('PUB-'));

  return (
    <Popover.Root>
      <Popover.Trigger
        className={`evidence-chip ${isMissing ? 'partial' : isPublic ? 'public' : ''}`}
        aria-label={`查看证据 ${record.id}（${record.source}）`}
      >
        {isMissing ? (
          <AlertTriangle size={12} aria-hidden="true" />
        ) : isPublic ? (
          <BookOpen size={12} aria-hidden="true" />
        ) : (
          <FileCheck2 size={12} aria-hidden="true" />
        )}
        <span>{record.id}</span>
      </Popover.Trigger>

      <Popover.Portal>
        <Popover.Positioner className="popover-positioner" sideOffset={8} collisionPadding={12}>
          <Popover.Popup className="popover-popup">
            <div className="popover-head">
              <Popover.Title className="popover-title">证据 {record.id}</Popover.Title>
              <Popover.Close className="popover-close" aria-label="关闭证据详情">
                <X size={14} aria-hidden="true" />
              </Popover.Close>
            </div>

            <Popover.Description className="sr-only">
              {record.source}：{record.detail}
            </Popover.Description>

            <div>
              <span className={`status-pill ${isMissing ? 'missing' : isPublic ? 'neutral' : 'verified'}`}>
                {isMissing ? '字段缺口（未补零）' : isPublic ? '公共资料' : '已返回证据'}
              </span>
            </div>

            <dl className="popover-kv">
              <dt>来源</dt>
              <dd>{record.source}</dd>
              <dt>明细</dt>
              <dd>{record.detail}</dd>
              {record.published_at && (
                <>
                  <dt>发布日期</dt>
                  <dd className="num">{record.published_at}</dd>
                </>
              )}
              {record.retrieved_at && (
                <>
                  <dt>检索日期</dt>
                  <dd className="num">{record.retrieved_at}</dd>
                </>
              )}
            </dl>
          </Popover.Popup>
        </Popover.Positioner>
      </Popover.Portal>
    </Popover.Root>
  );
}
