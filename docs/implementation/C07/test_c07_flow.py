"""C07 offline regressions through the actual session/dispatcher/worker stack."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import test_m6_b5_clarification_flow as flow
from agent.unified.budget import TurnBudget, TurnDeadline
from agent.unified.contract import new_conversation_id, new_turn_id

BASE = flow.BASE
CASES = {
    'rfm_segment': 'rfm_segment start=2018-01-01 as_of=2018-08-01',
    'customer_cohort_retention': 'customer_cohort_retention cohort_start=2018-01-01 cohort_end=2018-03-01 as_of=2018-08-01',
    'abc_product': 'abc_product start=2018-01-01 as_of=2018-08-01',
    'abc_category': 'abc_category start=2018-01-01 as_of=2018-08-01',
    'abc_seller': 'abc_seller start=2018-01-01 as_of=2018-08-01',
    'logistics_compare': 'logistics_compare start=2018-01-01 as_of=2018-08-01',
    'anomaly_scan': 'anomaly_scan target_month=2018-06 start=2018-01-01 as_of=2018-08-01',
    'sales_decomp': 'sales_decomp 2018-05 2018-06 as_of=2018-08-01',
}
CLARIFY = 'abc_product start=2018-01-01'
MIXED = '，并解释一下口径'


class TestC07(flow._FlowBase):
    def open(self, mixed=False):
        orchestrator = flow.T11MixedClarificationViaRealSummaryBridge._orchestrator if mixed else None
        dispatcher, cap, session = self._open(orchestrator=orchestrator)
        self.addCleanup(self._close, dispatcher, session)
        return cap, session

    @staticmethod
    def metadata(cap, session, out):
        child = out['task_id']
        return cap.verified_result_ref(session.conversation_id, child)

    def test_eight_tools_run_through_each_route_and_each_fact_is_verified(self):
        cap, session = self.open(mixed=True)
        self.assertEqual(set(CASES), set(BASE.AS.TOOLS))
        for tool, question in CASES.items():
            for mixed in (False, True):
                with self.subTest(tool=tool, mixed=mixed):
                    date = '2018-09-01' if mixed else '2018-08-01'
                    question0 = question.replace('2018-08-01', date) + MIXED if mixed else question
                    out = self._ask(session, question0)
                    self.assertEqual(out['action'], 'mixed' if mixed else 'commerce')
                    self.assertEqual(out['state'], 'succeeded', self._diag(cap, out))
                    v = self.metadata(cap, session, out)
                    self.assertTrue(v['verified'])
                    projection = BASE.UAP.project_analysis_facts(
                        Path(v['result_ref']), expect_task_id=out['task_id'], expect_sha=v['report_sha256'])
                    facts = projection['fact_objects']
                    self.assertTrue(facts)
                    self.assertTrue(all(BASE.UFG.verify_fact(f).ok for f in facts))
                    self.assertEqual(self.run_tool.calls[-1]['tool'], tool)
                    self.assertEqual(self.run_tool.calls[-1]['params']['as_of'], date)
                    self.assertEqual(self.run_tool.calls[-1]['connection_factory'].calls, 0)
                    if tool == 'logistics_compare':
                        self.assertTrue(all(f.filters.get('exploratory') is True for f in facts))
                    wrong_fact = replace(facts[0], metric_id='unrelated_metric')
                    self.assertFalse(BASE.UFG.verify_fact(wrong_fact).ok)
        self.assertEqual(len(self.run_tool.calls), 16)
        print('route_calls=' + json.dumps([
            {'tool': c['tool'], 'params': c['params']} for c in self.run_tool.calls], sort_keys=True))

    def test_mixed_without_any_dates_requests_analysis_parameters(self):
        cap, session = self.open(mixed=True)
        out = self._ask(session, 'abc_product' + MIXED)
        self.assertEqual(out['action'], 'mixed')
        self.assertEqual(out['state'], 'awaiting_clarification', self._diag(cap, out))
        self.assertEqual(out['clarification']['code'], 'ANALYSIS_PARAM_MISSING')
        self.assertEqual(out['clarification']['tool'], 'abc_product')
        self.assertEqual(self.run_tool.calls, [])

    def test_verified_followups_keep_dimension_window_and_mixed_intent(self):
        cap, session = self.open(mixed=True)
        initial = self._ask(session, CASES['abc_product'])
        self.assertEqual(initial['state'], 'succeeded')
        switched = self._ask(session, '换成类目')
        self.assertEqual(switched['state'], 'succeeded', self._diag(cap, switched))
        self.assertEqual(self.run_tool.calls[-1]['tool'], 'abc_category')
        self.assertEqual(self.run_tool.calls[-1]['params']['as_of'], '2018-08-01')
        mixed = self._ask(session, CASES['abc_seller'] + MIXED)
        self.assertEqual(mixed['action'], 'mixed')
        self.assertEqual(mixed['state'], 'succeeded')
        pending = self._ask(session, '换成2018年9月')
        self.assertEqual(pending['action'], 'mixed')
        self.assertEqual(pending['state'], 'awaiting_clarification', self._diag(cap, pending))
        self.assertEqual(pending['clarification']['code'], 'ANALYSIS_PARAM_AMBIGUOUS')
        self.assertEqual(pending['clarification']['tool'], 'abc_seller')
        self.assertEqual(len(self.run_tool.calls), 3)
        next_month = self._ask(session, 'as_of=2018-09-01')
        self.assertEqual(next_month['action'], 'mixed')
        self.assertEqual(next_month['state'], 'succeeded', self._diag(cap, next_month))
        self.assertEqual(len(self.run_tool.calls), 4)
        call = self.run_tool.calls[-1]
        self.assertEqual((call['tool'], call['params']['start'], call['params']['as_of']),
                         ('abc_seller', '2018-01-01', '2018-09-01'))

    def test_date_followup_preserves_types_and_window_for_all_tools(self):
        for tool, question in CASES.items():
            with self.subTest(tool=tool):
                self.conv_id = new_conversation_id()
                cap, session = self.open()
                self.assertEqual(self._ask(session, question)['state'], 'succeeded')
                previous = self.run_tool.calls[-1]['params']
                updated = self._ask(session, 'as_of=2018-09-01')
                self.assertEqual(updated['state'], 'succeeded', self._diag(cap, updated))
                call = self.run_tool.calls[-1]
                self.assertEqual(call['tool'], tool)
                self.assertEqual(call['params'], {**previous, 'as_of': '2018-09-01'})
                if tool == 'rfm_segment':
                    self.assertIsNone(call['params']['lookback_days'])
                if tool == 'anomaly_scan':
                    self.assertEqual(call['params']['k'], '2.5')

    def test_bare_month_preserves_pending_tool_and_mixed_route(self):
        for mixed in (False, True):
            with self.subTest(mixed=mixed):
                self.conv_id = new_conversation_id()
                cap, session = self.open(mixed=mixed)
                question = '商品 ABC 分级 start=2018-01-01' + (MIXED if mixed else '')
                first = self._ask(session, question)
                self.assertEqual(first['state'], 'awaiting_clarification')
                self.assertEqual(first['clarification']['tool'], 'abc_product')
                next_turn = self._ask(session, '2018年8月。')
                self.assertEqual(next_turn['state'], 'awaiting_clarification')
                self.assertEqual(next_turn['action'], 'mixed' if mixed else 'commerce')
                self.assertEqual(next_turn['clarification']['tool'], 'abc_product')
                self.assertEqual(next_turn['clarification']['deferred_question'], question)
                self.assertTrue(session.history()[-1].clarify_pending)
                self.assertEqual(next_turn['clarification']['child_task_id'], first['task_id'])
                for ambiguous in ('8月', '2018-08'):
                    held = self._ask(session, ambiguous)
                    self.assertEqual(held['clarification'], next_turn['clarification'])
                    self.assertEqual(held['action'], next_turn['action'])
                settled = self._ask(session, 'as_of=2018-08-01')
                self.assertEqual(settled['state'], 'succeeded', self._diag(cap, settled))
                self.assertEqual(settled['action'], 'mixed' if mixed else 'commerce')
                call = self.run_tool.calls[-1]
                self.assertEqual((call['tool'], call['params']['start'], call['params']['as_of']),
                                 ('abc_product', '2018-01-01', '2018-08-01'))
        self.assertEqual(len(self.run_tool.calls), 2)

    def test_anomaly_accepts_complete_target_month_while_pending(self):
        seed = 'anomaly_scan start=2018-01-01 as_of=2018-08-01'
        for mixed in (False, True):
            for reply in ('2018-06', '2018年6月。'):
                with self.subTest(mixed=mixed, reply=reply):
                    self.conv_id = new_conversation_id()
                    cap, session = self.open(mixed=mixed)
                    out = self._ask(session, seed + (MIXED if mixed else ''))
                    self.assertEqual(out['state'], 'awaiting_clarification')
                    self.assertEqual(out['clarification']['tool'], 'anomaly_scan')
                    self.assertEqual(out['clarification']['code'], 'ANALYSIS_PARAM_MISSING')
                    self.assertIn('缺少：target_month', out['clarification']['message'])
                    previous_calls = len(self.run_tool.calls)
                    short = self._ask(session, '6月')
                    self.assertEqual(short['clarification'], out['clarification'])
                    self.assertEqual(len(self.run_tool.calls), previous_calls)
                    resolved = self._ask(session, reply)
                    self.assertEqual(resolved['action'], 'mixed' if mixed else 'commerce')
                    self.assertEqual(resolved['state'], 'succeeded', self._diag(cap, resolved))
                    self.assertEqual(len(self.run_tool.calls), previous_calls + 1)
                    call = self.run_tool.calls[-1]
                    self.assertEqual(call['tool'], 'anomaly_scan')
                    self.assertEqual({k: call['params'][k] for k in ('start', 'as_of', 'target_month')},
                                     {'start': '2018-01-01', 'as_of': '2018-08-01', 'target_month': '2018-06'})

    def test_anomaly_with_target_month_still_requires_as_of_date(self):
        seed = 'anomaly_scan start=2018-01-01 target_month=2018-06'
        for mixed in (False, True):
            with self.subTest(mixed=mixed):
                self.conv_id = new_conversation_id()
                cap, session = self.open(mixed=mixed)
                out = self._ask(session, seed + (MIXED if mixed else ''))
                self.assertEqual(out['state'], 'awaiting_clarification')
                self.assertIn('缺少：as_of', out['clarification']['message'])
                previous_calls = len(self.run_tool.calls)
                held = self._ask(session, '2018-07')
                self.assertEqual(held['action'], 'mixed' if mixed else 'commerce')
                self.assertEqual(held['state'], 'awaiting_clarification')
                self.assertEqual(held['clarification'], out['clarification'])
                self.assertEqual(len(self.run_tool.calls), previous_calls)
                ready = self._ask(session, 'as_of=2018-08-01')
                self.assertEqual(ready['state'], 'succeeded', self._diag(cap, ready))
                self.assertEqual(len(self.run_tool.calls), previous_calls + 1)
                self.assertEqual(self.run_tool.calls[-1]['params']['target_month'], '2018-06')

    def test_unpunctuated_mixed_analysis_and_pure_knowledge(self):
        cap, session = self.open(mixed=True)
        question = '请做商品 ABC 分级 start=2018-01-01 as_of=2018-08-01并解释一下口径'
        out = self._ask(session, question)
        self.assertEqual(out['action'], 'mixed')
        self.assertEqual(out['state'], 'succeeded', self._diag(cap, out))
        self.assertEqual(self.run_tool.calls[-1]['tool'], 'abc_product')
        for question in ('商品 ABC 分级是什么意思并解释一下口径', '订单差评率怎么算并解释一下口径'):
            with self.subTest(question=question):
                out = self._ask(session, question)
                self.assertEqual(out['action'], 'knowledge')
        self.assertEqual(len(self.run_tool.calls), 1)

    def test_foreign_conversation_has_no_task_access_or_analysis_context(self):
        cap, session = self.open()
        out = self._ask(session, CASES['abc_product'])
        v = self.metadata(cap, session, out)
        foreign = new_conversation_id()
        for access in (cap.get, cap.cancel, cap.verified_result_ref, cap.may_admit_next_reply,
                       lambda conv, tid: cap.wait_settled(conv, tid, timeout_s=0.01)):
            with self.assertRaises(flow.UT.TaskNotInConversation):
                access(foreign, out['task_id'])
        context = {'verified_result_refs': [v]}
        self.assertIsNotNone(flow.USPEC._analysis_context_from_refs(cap, context, session.conversation_id))
        self.assertIsNone(flow.USPEC._analysis_context_from_refs(cap, context, foreign))
        self.assertEqual(len(self.run_tool.calls), 1)

    def test_inconsistent_clarification_artifacts_are_ignored(self):
        cap, session = self.open()
        out = self._ask(session, CLARIFY)
        v = self.metadata(cap, session, out)
        self.assertEqual(v['clarification']['tool'], 'abc_product')
        self.assertEqual(v['clarification']['deferred_question'], CLARIFY)
        space = cap.space(session.conversation_id)
        p = Path(space.tasks.get(out['task_id'])['plan_ref'])
        raw = p.read_bytes()
        with self.subTest('changed bytes in correct task directory'):
            altered = json.loads(raw)
            altered.update(tool='abc_category', question_raw='synthetic unrelated question')
            p.write_text(json.dumps(altered), encoding='utf-8')
            u = self.metadata(cap, session, out)
            self.assertNotIn('tool', u['clarification'])
            self.assertEqual(u['clarification']['deferred_question'], CLARIFY)
        p.write_bytes(raw)
        with self.subTest('artifact outside task directory'):
            elsewhere = self.tmp / 'unrelated.json'
            elsewhere.write_bytes(raw)
            with sqlite3.connect(space.tasks_db) as conn:
                conn.execute('update commerce_tasks set plan_ref=?, result_ref=? where task_id=?',
                             (str(elsewhere), str(elsewhere), out['task_id']))
            u = self.metadata(cap, session, out)
            self.assertNotIn('tool', u['clarification'])
            self.assertIsNone(u['report_sha256'])
            self.assertFalse(u['verified'])

    def test_mixed_only_persists_clarification_from_owned_current_task(self):
        cap, session = self.open(mixed=True)
        old = self._ask(session, '经营概况 ' + CLARIFY + MIXED)
        expected = old['commerce_summary']
        other = flow.UCOV.ConversationSession(
            self.conv_root, new_conversation_id(), capability=cap,
            orchestrator=lambda *a: {'commerce_summary': expected})
        out = self._ask(other, '经营概况 abc_category start=2018-01-01' + MIXED)
        self.assertIsNone(out.get('task_id'))
        self.assertFalse(other.history()[-1].clarify_pending)
        self.assertEqual(self.run_tool.calls, [])

    def test_observer_event_precedes_atomic_clarification_with_many_events(self):
        cap, session = self.open()
        space = cap.space(session.conversation_id)
        runner = space.runner
        seen, allow = threading.Event(), threading.Event()
        running = {}

        def paused(q, tid, **kw):
            observe = kw['observer']
            def intercept(event):
                if event.get('type') == 'plan_clarify':
                    for i in range(1001):
                        space.events.append(tid, {'type': 'analysis_ok', 'node': 'analysis',
                                                  'event_id': f'pad-{i}', 'task_id': tid})
                    observe(event)
                    running['tid'] = tid
                    seen.set()
                    if not allow.wait(12):
                        raise AssertionError('observation checkpoint did not resume')
                else:
                    observe(event)
            kw['observer'] = intercept
            return runner(q, tid, **kw)

        space.runner = paused
        with ThreadPoolExecutor() as pool:
            fut = pool.submit(self._ask, session, CLARIFY)
            try:
                self.assertTrue(seen.wait(12))
                row = space.tasks.get(running['tid'])
                self.assertEqual(row['state'], 'running')
                self.assertIsNone(row['plan_ref'])
                self.assertFalse(fut.done())
                self.assertNotIn('clarification', cap.verified_result_ref(session.conversation_id, running['tid']))
            finally:
                allow.set()
            out = fut.result(timeout=12)
        self.assertEqual(out['state'], 'awaiting_clarification')
        self.assertEqual(out['clarification']['code'], 'ANALYSIS_PARAM_MISSING')
        self.assertEqual(out['clarification']['tool'], 'abc_product')
        events = space.events.query(out['task_id'], limit=1100)
        self.assertEqual(sum(e['type'] == 'plan_clarify' for e in events), 1)
        cap.cancel(session.conversation_id, out['task_id'])
        self.assertEqual(cap.get(session.conversation_id, out['task_id'])['state'], 'cancelled')
        self.assertFalse(self.metadata(cap, session, out)['verified'])
        self.assertEqual(self.run_tool.calls, [])


    def test_same_question_retains_execution_owner_and_rejects_missing_budget(self):
        cap, session = self.open()
        cap.require_turn_budget = True
        question = CASES['abc_product']
        owner = TurnBudget(new_turn_id())
        alias = TurnBudget(new_turn_id())
        out = session.ask(question, budget=owner, deadline=TurnDeadline(owner.turn_id))
        self.assertEqual(out['state'], 'succeeded', self._diag(cap, out))
        repeated = session.ask(question, budget=alias, deadline=TurnDeadline(alias.turn_id))
        self.assertEqual(repeated['task_id'], out['task_id'])
        self.assertEqual(repeated['outcome'], 'dedup_existing')
        self.assertEqual(repeated['owner_turn_id'], owner.turn_id)
        self.assertEqual(len(self.run_tool.calls), 1)
        self.assertEqual(owner.snapshot()['chat_role_used'].get('commerce_analysis', 0), 0)
        self.assertEqual(alias.snapshot()['chat_role_used'].get('commerce_analysis', 0), 0)
        with self.assertRaisesRegex(ValueError, 'budget binding required'):
            cap.submit(conversation_id=session.conversation_id, turn_id=new_turn_id(),
                       user_utterance=CASES['abc_category'], resolved_question=CASES['abc_category'])
        self.assertEqual(len(self.run_tool.calls), 1)

    def test_expired_turn_refuses_without_a_tool_or_success(self):
        cap, session = self.open()
        budget = flow._Budget(new_turn_id())
        out = session.ask(CASES['abc_product'], budget=budget,
                          deadline=TurnDeadline(budget.turn_id, deadline_seconds=0))
        self.assertEqual(out['cutoff']['reason'], 'deadline_already_exceeded')
        self.assertEqual(cap.wait_settled(session.conversation_id, out['task_id'], timeout_s=10), 'cancelled')
        self.assertEqual(self.run_tool.calls, [])
        self.assertFalse(self.metadata(cap, session, out)['verified'])

    def test_cancel_during_queue_dispatch_sets_worker_flag(self):
        cap, session = self.open()
        space = cap.space(session.conversation_id)
        dispatch = threading.Event()
        worker_started = threading.Event()
        resume = threading.Event()
        runner = space.runner
        cancel_terminal = space.atomic.cancel_terminal

        def submit_hook(submit):
            def paused(*args, **kwargs):
                if not dispatch.wait(8):
                    raise AssertionError('dispatch gate timed out')
                return submit(*args, **kwargs)
            return paused

        def paused_runner(*args, **kwargs):
            worker_started.set()
            if not resume.wait(8):
                raise AssertionError('worker gate timed out')
            return runner(*args, **kwargs)

        def interleaved_cancel(tid, event):
            dispatch.set()
            self.assertTrue(worker_started.wait(8))
            self.assertEqual(space.tasks.get(tid)['state'], 'running')
            return cancel_terminal(tid, event)

        cap.dispatcher._submit_hook = submit_hook
        space.runner = paused_runner
        space.atomic.cancel_terminal = interleaved_cancel
        question = CASES['abc_product']
        try:
            sub = cap.submit(conversation_id=session.conversation_id, turn_id=new_turn_id(),
                             user_utterance=question, resolved_question=question)
            tid = sub['task_id']
            self.assertEqual(space.tasks.get(tid)['state'], 'queued')
            cancel = cap.cancel(session.conversation_id, tid)
            self.assertTrue(cancel['applied'])
            self.assertEqual(cancel['action'], 'cancel_terminal_from_queued')
            self.assertEqual(cancel['state_after'], 'cancelled')
            self.assertTrue(space.tasks.is_cancel_requested(tid))
        finally:
            dispatch.set()
            resume.set()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and not cap.dispatcher.observation(tid)['worker_future_done']:
            time.sleep(0.01)
        self.assertTrue(cap.dispatcher.observation(tid)['worker_future_done'])
        self.assertEqual(self.run_tool.calls, [])
        self.assertFalse(cap.verified_result_ref(session.conversation_id, tid)['verified'])
        self.assertEqual(sum(e['type'] == 'task_cancelled' for e in space.events.query(tid)), 1)

    def test_running_timeout_after_last_graph_step_never_publishes_success(self):
        cap, session = self.open()
        space = cap.space(session.conversation_id)
        runner = space.runner
        reached, allow = threading.Event(), threading.Event()
        seen = {}

        def paused(q, tid, **kw):
            result = runner(q, tid, **kw)
            seen['status'] = result['status']
            reached.set()
            if not allow.wait(12):
                raise AssertionError('finish checkpoint did not resume')
            return result

        space.runner = paused
        budget = flow._Budget(new_turn_id())
        with ThreadPoolExecutor() as pool:
            f = pool.submit(session.ask, CASES['abc_product'], budget=budget,
                            deadline=TurnDeadline(budget.turn_id, deadline_seconds=3))
            try:
                self.assertTrue(reached.wait(6))
                out = f.result(timeout=6)
                self.assertIn(seen['status'], ('complete_verified', 'partial_with_limitations'))
                self.assertEqual(out['cutoff']['reason'], 'turn_deadline_wait_timeout')
                self.assertEqual(out['state'], 'running')
                self.assertIsNone(out['result_ref'])
                self.assertTrue(cap.get(session.conversation_id, out['task_id'])['cancel_requested'])
            finally:
                allow.set()
        terminal = cap.wait_settled(session.conversation_id, out['task_id'], timeout_s=6)
        self.assertEqual(terminal, 'cancelled')
        self.assertFalse(self.metadata(cap, session, out)['verified'])
        self.assertFalse(any(e['type'] == 'task_succeeded' for e in space.events.query(out['task_id'])))
