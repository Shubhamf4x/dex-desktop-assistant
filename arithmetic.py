import ast
import operator
import re
from fractions import Fraction

OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}


def evaluate(source):
    if len(source) > 140:
        raise ValueError("Split that expression into shorter pieces.")

    def value(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return Fraction(ast.get_source_segment(source, node))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            number = value(node.operand)
            return -number if isinstance(node.op, ast.USub) else number
        if isinstance(node, ast.BinOp) and type(node.op) in OPS:
            return OPS[type(node.op)](value(node.left), value(node.right))
        raise ValueError("Use numbers, parentheses and the four basic arithmetic operators.")

    return value(ast.parse(source, mode="eval").body)


def arithmetic_reply(text):
    expression = re.sub(r"^(?:calculate|what is|what's|is)\s+", "", text, flags=re.IGNORECASE)
    expression = expression.replace("×", "*").replace("÷", "/").replace("−", "-")
    if not re.fullmatch(r"[\d\s.+*/()=\-]+", expression) or not re.search(r"\d", expression):
        return None
    sides = expression.split("=")
    try:
        if len(sides) > 2:
            raise ValueError("Compare two expressions with one equals sign.")
        computed = evaluate(sides[0].strip())
        if len(sides) == 2:
            claimed = evaluate(sides[1].strip())
            if computed != claimed:
                return f"Bold arithmetic. {sides[0].strip()} equals {computed}. Your right-hand side equals {claimed}."
            return f"Correct. Both sides equal {computed}."
        return f"{expression} = {computed}."
    except ZeroDivisionError:
        return "Dividing by zero? Even I can't rescue that. Use a nonzero divisor."
    except SyntaxError:
        return "Your arithmetic is missing a piece. Check the operators and parentheses."
    except ValueError as exc:
        return str(exc)
