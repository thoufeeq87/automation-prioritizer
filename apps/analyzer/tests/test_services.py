from decimal import Decimal
from types import SimpleNamespace
from unittest import mock

import anthropic
import httpx2 as httpx
from django.test import SimpleTestCase, override_settings

from ..services import llm
from ..services.prompts import TOOL_NAME, build_user_prompt
from ..services.ranking import ScoredTask, rank_tasks, total_hours_saved, yearly_hours

TASKS = [('Invoicing', 3), ('Client calls', 5), ('Social posts', 2)]


def good_payload(**overrides):
    p = {'summary': 'Automate invoicing first.', 'tasks': [
        {'index': 1, 'automation_score': 90, 'hours_saved_per_week': 2.5,
         'rationale': 'Rule based.', 'suggested_approach': 'Stripe invoices.'},
        {'index': 2, 'automation_score': 10, 'hours_saved_per_week': 0.5,
         'rationale': 'Human.', 'suggested_approach': 'Keep manual.'},
        {'index': 3, 'automation_score': 70, 'hours_saved_per_week': 1.5,
         'rationale': 'Schedulable.', 'suggested_approach': 'Buffer.'},
    ]}
    p.update(overrides)
    return p


def fake_client(*results):
    """Each result is a payload dict (returned) or an Exception (raised)."""
    client = mock.Mock()
    effects = []
    for r in results:
        if isinstance(r, Exception):
            effects.append(r)
        else:
            block = SimpleNamespace(type='tool_use', name=TOOL_NAME, input=r)
            effects.append(SimpleNamespace(content=[block]))
    client.messages.create.side_effect = effects
    return client


def api_error(cls, status):
    req = httpx.Request('POST', 'https://api.anthropic.com/v1/messages')
    if cls is anthropic.APIConnectionError:
        return cls(request=req)
    return cls('boom', response=httpx.Response(status, request=req), body=None)


class RankingTests(SimpleTestCase):
    def mk(self, name, saved, score=50, hours=5):
        return ScoredTask(name, Decimal(hours), score, Decimal(saved))

    def test_orders_by_hours_saved_then_score(self):
        ranked = rank_tasks([self.mk('a', 1), self.mk('b', 3, 40), self.mk('c', 3, 80)])
        self.assertEqual([t.name for t in ranked], ['c', 'b', 'a'])
        self.assertEqual([t.rank for t in ranked], [1, 2, 3])

    def test_totals(self):
        tasks = [self.mk('a', '1.5'), self.mk('b', '2.0')]
        self.assertEqual(total_hours_saved(tasks), Decimal('3.5'))
        self.assertEqual(yearly_hours(Decimal('3.5')), Decimal('182.0'))


class ParseTests(SimpleTestCase):
    T = [(n, Decimal(h)) for n, h in TASKS]

    def test_valid(self):
        summary, scored = llm.parse_response(good_payload(), self.T)
        self.assertEqual(summary, 'Automate invoicing first.')
        self.assertEqual(scored[0].hours_saved_per_week, Decimal('2.5'))

    def test_clamps_values(self):
        p = good_payload()
        p['tasks'][0].update(automation_score=250, hours_saved_per_week=99)
        p['tasks'][1].update(automation_score=-5, hours_saved_per_week=-2)
        _, scored = llm.parse_response(p, self.T)
        self.assertEqual((scored[0].automation_score, scored[0].hours_saved_per_week), (100, Decimal('3.0')))
        self.assertEqual((scored[1].automation_score, scored[1].hours_saved_per_week), (0, Decimal('0.0')))

    def test_rejects_bad_shapes(self):
        for bad in [None, {}, {'tasks': 'x'}]:
            with self.assertRaises(ValueError):
                llm.parse_response(bad, self.T)
        p = good_payload(); p['tasks'].pop()
        with self.assertRaises(ValueError):
            llm.parse_response(p, self.T)  # missing
        p = good_payload(); p['tasks'][1]['index'] = 1
        with self.assertRaises(ValueError):
            llm.parse_response(p, self.T)  # duplicate
        p = good_payload(); p['tasks'][0]['index'] = 9
        with self.assertRaises(ValueError):
            llm.parse_response(p, self.T)  # unknown
        p = good_payload(); p['tasks'][0]['automation_score'] = 'high'
        with self.assertRaises(ValueError):
            llm.parse_response(p, self.T)


@override_settings(ANTHROPIC_API_KEY='test-key')
class AnalyzeTests(SimpleTestCase):
    def test_happy_path_ranks_best_first(self):
        client = fake_client(good_payload())
        result = llm.analyze_tasks('Designer', TASKS, client=client)
        self.assertEqual([t.name for t in result.tasks], ['Invoicing', 'Social posts', 'Client calls'])
        self.assertEqual(result.tasks[0].rank, 1)
        kwargs = client.messages.create.call_args.kwargs
        # Forced tool_choice ("tool"/"any") is rejected by some models, so it must stay auto.
        self.assertEqual(kwargs['tool_choice'], {'type': 'auto'})
        self.assertEqual(kwargs['tools'][0]['name'], TOOL_NAME)

    def test_accepts_json_text_reply_when_no_tool_call(self):
        import json
        text = 'Here you go:\n```json\n' + json.dumps(good_payload()) + '\n```'
        client = mock.Mock()
        client.messages.create.return_value = SimpleNamespace(
            content=[SimpleNamespace(type='text', text=text)])
        result = llm.analyze_tasks('Designer', TASKS, client=client)
        self.assertEqual(result.tasks[0].name, 'Invoicing')
        self.assertEqual(client.messages.create.call_count, 1)

    def test_text_reply_without_json_is_retried_then_fails(self):
        client = mock.Mock()
        client.messages.create.return_value = SimpleNamespace(
            content=[SimpleNamespace(type='text', text='Sorry, I cannot help.')])
        with self.assertRaises(llm.AnalysisError):
            llm.analyze_tasks('Designer', TASKS, client=client)
        self.assertEqual(client.messages.create.call_count, 2)

    def test_retries_once_on_malformed_output(self):
        client = fake_client({'tasks': []}, good_payload())
        result = llm.analyze_tasks('Designer', TASKS, client=client)
        self.assertEqual(client.messages.create.call_count, 2)
        self.assertEqual(len(result.tasks), 3)

    def test_gives_up_after_second_malformed_output(self):
        client = fake_client({'tasks': []}, {'tasks': []})
        with self.assertRaises(llm.AnalysisError):
            llm.analyze_tasks('Designer', TASKS, client=client)
        self.assertEqual(client.messages.create.call_count, 2)

    def test_api_errors_become_user_safe_messages_without_retry(self):
        cases = [
            (api_error(anthropic.AuthenticationError, 401), 'unavailable'),
            (api_error(anthropic.RateLimitError, 429), 'busy'),
            (api_error(anthropic.APIConnectionError, 0), 'reach'),
            (api_error(anthropic.InternalServerError, 500), 'error'),
        ]
        for exc, word in cases:
            client = fake_client(exc)
            with self.assertRaises(llm.AnalysisError) as ctx:
                llm.analyze_tasks('Designer', TASKS, client=client)
            self.assertIn(word, str(ctx.exception))
            self.assertEqual(client.messages.create.call_count, 1)

    def test_no_tasks(self):
        with self.assertRaises(llm.AnalysisError):
            llm.analyze_tasks('Designer', [], client=fake_client())

    @override_settings(ANTHROPIC_API_KEY='')
    def test_missing_api_key(self):
        with self.assertRaises(llm.AnalysisError):
            llm.analyze_tasks('Designer', TASKS)

    def test_prompt_lists_numbered_tasks(self):
        text = build_user_prompt('Designer', TASKS)
        self.assertIn('1. Invoicing (3 hours/week)', text)
        self.assertIn('Business type: Designer', text)
