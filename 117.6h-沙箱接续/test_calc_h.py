import json
import unittest
from calc_h import SCHEMA, LIMIT, LENGTH, DEPTH, compute


class Arithmetic(unittest.TestCase):
    def answer(self, expression=None, **extra):
        result = compute(expression, **extra)
        value = json.loads(result['content'][0]['text'])
        self.assertEqual(result['isError'], not value['ok'])
        return value

    def reject(self, expression, reason='syntax', **kw):
        self.assertEqual(self.answer(expression, **kw), dict(ok=False, reason=reason))

    def test_schema(self):
        self.assertEqual(SCHEMA['name'], 'panel_compute')
        spec = SCHEMA['inputSchema']
        self.assertEqual(spec['required'], ['expression'])
        self.assertFalse(spec['additionalProperties'])
        self.assertEqual(spec['properties']['expression']['maxLength'], LENGTH)

    def test_normal(self):
        self.assertEqual(self.answer('2+3*4'), dict(ok=True, value=14., operations=2))
        self.assertEqual(self.answer('10 / 2 / (1+1)')['value'], 2.5)
        self.assertEqual(self.answer('abs(-2) - 2.5e-1 + .25')['value'], 2.)
        self.assertEqual(self.answer('sqrt(square(3) + square(4))')['value'], 5.)
        self.assertAlmostEqual(self.answer('sin(pi/2) + cos(pi)')['value'], 0.)
        self.assertEqual(self.answer('2 * -3 - -4')['value'], -2.)
        self.assertEqual(self.answer(' 1.\n')['value'], 1.)

    def test_limits(self):
        self.assertTrue(self.answer('1'+' '*(LENGTH-1))['ok'])
        self.reject('1'+' '*LENGTH, 'length_limit')
        self.assertTrue(self.answer('('*DEPTH+'1'+')'*DEPTH)['ok'])
        self.reject('('*13+'1'+')'*13, 'depth_limit')
        self.reject('-'*13+'1', 'depth_limit')
        self.reject('sqrt('*13+'1'+')'*13, 'depth_limit')
        self.assertEqual(self.answer('1+'*LIMIT+'1')['operations'], LIMIT)
        self.reject('1+'*(LIMIT+1)+'1', 'operation_limit')
        self.assertEqual(self.answer('1+1')['operations'], 1)

    def test_numbers(self):
        self.reject('sqrt(-1)', 'domain')
        self.reject('1/(-0.0)', 'division_by_zero')
        self.reject('3/(4-4)', 'division_by_zero')
        for text in ('1e309', '-1e309', '1e308 * 2', 'square(1e308)', '1e308 / 1e-308'):
            self.reject(text, 'non_finite')

    def test_grammar(self):
        for obj in ('', '  ', '1e', '01..2', '3 4', '()', '2(3)', '2**3', '2^3', '5//2',
                    '4%3', '2+3)', 'abs()', 'abs(2,3)', 'pi()', 'x', 'nan', 'inf', '[1]',
                    '0x1f', '３', 'x=1', '__dict__', 'a.b', '1#2', '1;2', 'sin', '1_000'):
            self.reject(obj)
        for obj in (None, [], 1, True, {}, 3.0):
            self.reject(obj, 'invalid_arguments')
        self.reject('3', 'invalid_arguments', stage='repair')


if __name__=='__main__':
    unittest.main()
