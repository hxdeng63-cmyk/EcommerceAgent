from __future__ import annotations

import json
from pathlib import Path

import test_m6_b5_clarification_flow as flow


def run(phase: str, shared: Path) -> None:
    """Use distinct interpreters and the same synthetic session stores."""
    for mixed in (False, True):
        rig = flow._FlowBase()
        rig.tmp = shared / ('mixed' if mixed else 'direct')
        rig.tmp.mkdir(exist_ok=True)
        rig.conv_root = rig.tmp / 'conversations'
        rig.run_tool = flow.BASE.FakeRunTool()
        receipt = rig.tmp / 'fixture.json'
        previous = None
        if phase == 'restart_prepare':
            rig.conv_id = flow.new_conversation_id()
        else:
            previous = json.loads(receipt.read_text(encoding='utf-8'))
            rig.conv_id = previous['conversation_id']
        orchestrator = flow.T11MixedClarificationViaRealSummaryBridge._orchestrator if mixed else None
        dispatcher, cap, session = rig._open(orchestrator=orchestrator)
        try:
            if phase == 'restart_prepare':
                question = (flow.T11MixedClarificationViaRealSummaryBridge.Q1 if mixed
                            else flow.T10DirectClarificationStateFlow.Q1)
                out = rig._ask(session, question)
                assert out['state'] == 'awaiting_clarification', out['state']
                assert out['clarification']['tool'] == 'abc_product'
                assert out['clarification']['deferred_question'] == question
                assert 'as_of' in out['clarification']['message']
                assert not rig.run_tool.calls
                held = rig._ask(session, '2018年8月。')
                assert held['action'] == out['action'] and held['state'] == 'awaiting_clarification'
                assert held['clarification'] == out['clarification']
                assert not rig.run_tool.calls
                receipt.write_text(json.dumps({'conversation_id': rig.conv_id, 'child_task_id': out['task_id'],
                                               'clarification': out['clarification']}), encoding='utf-8')
            else:
                assert session.history()[-1].pending_clarification == previous['clarification']
                out = rig._ask(session, 'as_of=2018-08-01')
                assert out['state'] == 'succeeded', out['state']
                assert out['task_id'] != previous['child_task_id']
                assert len(rig.run_tool.calls) == 1
                call = rig.run_tool.calls[0]
                assert (call['tool'], call['params']['start'], call['params']['as_of']) == (
                    'abc_product', '2018-01-01', '2018-08-01')
                assert call['connection_factory'].calls == 0
                assert cap.verified_result_ref(rig.conv_id, out['task_id'])['verified']
            print(json.dumps({'phase': phase, 'mixed': mixed, 'state': out['state'],
                              'tool_calls': [{'tool': x['tool'], 'params': x['params']}
                                             for x in rig.run_tool.calls]}, sort_keys=True))
        finally:
            rig._close(dispatcher, session)
