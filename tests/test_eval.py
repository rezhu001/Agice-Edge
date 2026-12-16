"""Offline checks for both evaluation modes, with no model or network."""
import contextlib
import io
import json
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

here = Path(__file__).resolve().parent
script = here / 'agice_eval.py'
if not script.is_file():
    script = here.parent / 'eval' / 'agice_eval.py'
evaluation = runpy.run_path(str(script))


class EvalTests(unittest.TestCase):
    def requests(self, *options):
        payloads = []

        def capture(request, timeout):
            payloads.append(json.loads(request.data))
            return io.BytesIO(b'{"choices":[{"message":{"content":"{}"}}]}')

        args = ['agice_eval.py', '--url', 'http://localhost/v1/chat/completions', *options]
        with patch('urllib.request.urlopen', capture), patch('sys.argv', args), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(evaluation['main'](), 0)
        self.assertEqual(len(payloads), 12)
        return payloads

    def test_only_schema_changes(self):
        schemas = {}
        for case, plain, structured in zip(evaluation['questions'](), self.requests(), self.requests('--structured')):
            form = structured.pop('response_format')
            self.assertEqual(form['type'], 'json_object')
            self.assertEqual(plain, structured)
            self.assertEqual(plain['messages'], [{'role': 'user', 'content': case['prompt']}])
            self.assertNotIn('expected', plain)
            schema = form['schema']
            self.assertEqual(schema, schemas.setdefault(case['category'], schema))
            self.assertFalse(schema['additionalProperties'])
            self.assertCountEqual(schema['required'], case['expected'])
        self.assertEqual(len(schemas), 3)
        for group, field in [('选工具', 'action'), ('判证据', 'suspect')]:
            options = schemas[group]['properties'][field]['enum']
            self.assertEqual(len(options), 4)
        self.assertEqual(schemas['提字段']['properties']['p95_ms']['type'], ['number', 'null'])

    def test_grade_is_strict(self):
        grade = evaluation['grade']
        self.assertEqual(grade('{"sent":1}', {'sent': 1}), '通过')
        for reply in ('{"sent":true}', '{"sent":1,"sent":1}', '```{"sent":1}```'):
            self.assertEqual(grade(reply, {'sent': 1}), '格式错误')
        self.assertEqual(grade('{"sent":0}', {'sent': 1}), '答案错误')


if __name__ == '__main__':
    unittest.main()
