"""Small per-request arithmetic tool. No state, task-specific logic or implicit unit conversions."""
import json
import math
import re

LENGTH = 256
DEPTH = 12
LIMIT = 64

SCHEMA = dict(
    name='panel_compute',
    description=(
        '仅计算你提供的单个表达式。ASCII 十进制或科学计数、pi、+ - * /、括号、'
        'square(x) 平方、sqrt(x) 非负实数平方根、abs(x)、sin(x)、cos(x)。'
        '角度用弧度，其他单位自行统一。双精度浮点，结果须有限。'
        f'最多 {LENGTH} 字符、{DEPTH} 层括号或一元运算、{LIMIT} 次运算。'
        '错误为参数、语法、长度、嵌套、次数、除零、定义域或非有限数。'
    ),
    inputSchema=dict(type='object', required=['expression'], additionalProperties=False,
                     properties=dict(expression=dict(type='string', minLength=1, maxLength=LENGTH))))

_NUMBER = re.compile(r'(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?')
_WORD = re.compile('[a-z]+')
_FUNCTIONS = {'square': lambda x: x*x, 'sqrt': math.sqrt, 'abs': abs,
              'sin': math.sin, 'cos': math.cos}


class _Invalid(Exception):
    pass


def _finite(value):
    if not math.isfinite(value):
        raise _Invalid('non_finite')
    return value


class _Parser:
    """A fixed grammar with bounded recursion and a fresh counter for every call."""
    def __init__(self, text):
        self.text = text
        self.pos = 0
        self.operations = 0

    def peek(self):
        while self.pos < len(self.text) and self.text[self.pos] in ' \r\n\t':
            self.pos += 1
        return self.text[self.pos:self.pos+1]

    def use(self):
        self.operations += 1
        if self.operations > LIMIT:
            raise _Invalid('operation_limit')

    def atom(self, depth):
        if depth > DEPTH:
            raise _Invalid('depth_limit')
        c = self.peek()
        if c in ('+', '-'):
            self.pos += 1
            self.use()
            value = self.atom(depth+1)
            return value if c == '+' else -value
        number = _NUMBER.match(self.text, self.pos)
        if number:
            self.pos = number.end()
            return _finite(float(number.group()))
        word = _WORD.match(self.text, self.pos)
        name = None
        if word:
            self.pos = word.end()
            name = word.group()
            if name == 'pi':
                return math.pi
            if name not in _FUNCTIONS:
                raise _Invalid('syntax')
        if self.peek() != '(':
            raise _Invalid('syntax')
        self.pos += 1
        value = self.expression(depth+1)
        if self.peek() != ')':
            raise _Invalid('syntax')
        self.pos += 1
        if not name:
            return value
        self.use()
        if name == 'sqrt' and value < 0:
            raise _Invalid('domain')
        return _finite(_FUNCTIONS[name](value))

    def product(self, depth):
        value = self.atom(depth)
        while (op := self.peek()) in ('*', '/'):
            self.pos += 1
            self.use()
            right = self.atom(depth)
            if op == '/' and right == 0:
                raise _Invalid('division_by_zero')
            value = _finite(value * right if op == '*' else value / right)
        return value

    def expression(self, depth=0):
        value = self.product(depth)
        while (op := self.peek()) in ('+', '-'):
            self.pos += 1
            self.use()
            right = self.product(depth)
            value = _finite(value + right if op == '+' else value - right)
        return value


def compute(expression=None, **extra):
    try:
        if extra or type(expression) is not str:
            raise _Invalid('invalid_arguments')
        if len(expression) > LENGTH:
            raise _Invalid('length_limit')
        parser = _Parser(expression)
        value = parser.expression()
        if parser.peek():
            raise _Invalid('syntax')
        body = dict(ok=True, value=value, operations=parser.operations)
    except _Invalid as err:
        body = dict(ok=False, reason=str(err))
    return dict(isError=not body['ok'],
                content=[dict(type='text', text=json.dumps(body, separators=(',', ':'), allow_nan=False))])
