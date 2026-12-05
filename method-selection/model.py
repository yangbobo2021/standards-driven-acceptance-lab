"""Source-linked symbolic paths and independent checks of the stated model."""

import ast
from hashlib import sha256
from itertools import product
from pathlib import Path
import unicodedata

import z3

from concrete import MAX_CENTS, WIDTH_PATTERN, amount, cents, cli, observe

# Any change outside the two modeled expressions fails the AST correspondence check.
MAIN_SHAPE = '''
def main(args: list[str]) -> int:
    if len(args) != 2 or any(not re.fullmatch(PATTERN, value) for value in args):
        print(json.dumps({"error": "INVALID_AMOUNT"}))
        return 2
    difference = Decimal(args[0]) - Decimal(args[1])
    print(json.dumps({
        "difference": f"{difference if difference else 0:.2f}",
        "manual_review": DECISION,
    }))
    return 0
'''

ENTRY_SHAPE = '''
import json
import re
import sys
from decimal import Decimal
if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
'''


def tree_shape(node):
    return ast.dump(node, include_attributes=False)


def source_expressions(path):
    root = ast.parse(path.read_text(encoding="utf-8"))
    statements = root.body[:]
    if isinstance(statements[0], ast.Expr) and isinstance(statements[0].value, ast.Constant):
        statements.pop(0)
    main = next(item for item in statements if isinstance(item, ast.FunctionDef) and item.name == "main")
    entry = ast.Module(body=[item for item in statements if item is not main], type_ignores=[])
    if tree_shape(entry) != tree_shape(ast.parse(ENTRY_SHAPE)):
        raise ValueError("Model does not cover entry or imports")
    pattern_call = main.body[0].test.values[1].args[0].elt.operand
    pattern, = pattern_call.args[:1]
    dictionary = main.body[2].value.args[0].args[0]
    decision = dictionary.values[1]
    pattern_call.args[0] = ast.Name(id="PATTERN", ctx=ast.Load())
    dictionary.values[1] = ast.Name(id="DECISION", ctx=ast.Load())
    if tree_shape(main) != tree_shape(ast.parse(MAIN_SHAPE).body[0]):
        raise ValueError("Model does not cover implementation shape")
    return pattern.value, decision


def regex_repeat(expr, n):
    return z3.Loop(expr, n, n)


def unicode_digit_regex():
    spans = []
    for i in range(0x30000):
        if unicodedata.category(chr(i)) != "Nd":
            continue
        if spans and i == spans[-1][1] + 1:
            spans[-1][1] = i
        else:
            spans.append([i, i])
    # CPython 3.14's category table is used by the executable boundary.
    if any(unicodedata.category(chr(i)) == "Nd" for i in range(0x30000, 0x110000)):
        raise ValueError("An Nd digit exceeds the configured solver character range")
    return z3.Union(*[z3.Range(chr(start), chr(end)) for start, end in spans])


def implementation_regex(pattern):
    if pattern == WIDTH_PATTERN:
        digit = z3.Range("0", "9")
    elif pattern == WIDTH_PATTERN.replace("[0-9]", r"\d"):
        digit = unicode_digit_regex()
    else:
        raise ValueError("Unmapped source regex")
    return z3.Concat(z3.Option(z3.Re("-")), z3.Loop(digit, 1, 12),
                     z3.Re("."), regex_repeat(digit, 2))


def specification_regex():
    sign = z3.Union(z3.Re(""), z3.Re("-"))
    digit = z3.Union(*[z3.Re(str(n)) for n in range(10)])
    widths = [regex_repeat(digit, width) for width in range(1, 13)]
    return z3.Concat(sign, z3.Union(*widths), z3.Re("."), digit, digit)


def magnitude(value):
    return z3.If(value < 0, -value, value)


def numeric(node, env):
    if isinstance(node, ast.Name) and node.id == "difference":
        return env["difference"]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and len(node.args) == 1 and not node.keywords:
        argument, = node.args
        if node.func.id == "abs":
            return magnitude(numeric(argument, env))
        if node.func.id == "Decimal":
            if isinstance(argument, ast.Constant) and isinstance(argument.value, str):
                return z3.IntVal(cents(argument.value))
            if (isinstance(argument, ast.Subscript) and isinstance(argument.value, ast.Name)
                    and argument.value.id == "args" and isinstance(argument.slice, ast.Constant)
                    and type(argument.slice.value) is int and argument.slice.value in (0, 1)):
                return env["inputs"][argument.slice.value]
    raise ValueError(f"Unmapped numeric expression: {ast.unparse(node)}")


def atom(node, env):
    if isinstance(node, ast.Compare) and len(node.ops) == len(node.comparators) == 1:
        left = numeric(node.left, env)
        right = numeric(node.comparators[0], env)
        if isinstance(node.ops[0], ast.Gt):
            return left > right
        if isinstance(node.ops[0], ast.Eq):
            return left == right
    raise ValueError(f"Unmapped predicate: {ast.unparse(node)}")


def paths(node, env):
    """Enumerate short-circuit traces and symbolic path conditions."""
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        for predicate, result, trace in paths(node.operand, env):
            yield predicate, not result, trace
    elif isinstance(node, ast.BoolOp):
        proceed = isinstance(node.op, ast.And)
        prefix = [(z3.BoolVal(True), [])]
        for child in node.values:
            following = []
            for (guard, trace), (branch, answer, events) in product(prefix, paths(child, env)):
                condition = z3.And(guard, branch)
                if answer == proceed:
                    following.append((condition, trace + events))
                else:
                    yield condition, answer, trace + events
            prefix = following
        for condition, trace in prefix:
            yield condition, proceed, trace
    else:
        predicate = atom(node, env)
        label = ast.unparse(node)
        yield predicate, True, [[label, True]]
        yield z3.Not(predicate), False, [[label, False]]


def variables():
    ledger, clearing = z3.Ints("ledger_cents clearing_cents")
    bound = z3.And(*[z3.And(x >= -MAX_CENTS, x <= MAX_CENTS) for x in (ledger, clearing)])
    return {"inputs": [ledger, clearing], "difference": ledger - clearing, "bound": bound}


def string_from_model(model, text):
    size = model.eval(z3.Length(text), model_completion=True).as_long()
    return "".join(chr(model.eval(z3.StrToCode(z3.SubString(text, i, 1)), model_completion=True).as_long())
                   for i in range(size))


def query(directory, key, predicates, make_witness=None):
    solver = z3.Solver()
    solver.set(timeout=6000, random_seed=0)
    solver.add(*predicates)
    path = directory / f"{key}.smt2"
    path.write_text(solver.to_smt2(), encoding="utf-8")
    result = solver.check()
    row = {"id": key, "result": str(result), "smt2": str(path.relative_to(directory.parent.parent)),
           "sha256": sha256(path.read_bytes()).hexdigest()}
    if result == z3.unknown:
        row["reason"] = solver.reason_unknown()
    elif result == z3.sat and make_witness:
        row["witness"] = make_witness(solver.model())
    return row


def values_for(model, env):
    return [amount(model.eval(x, model_completion=True).as_long()) for x in env["inputs"]]


def symbolic(directory, path, pattern, decision):
    env = variables()
    difference = env["difference"]
    taken = list(paths(decision, env))
    lex = implementation_regex(pattern)
    cases = []
    argc, = z3.Ints("argc")
    left, right = z3.Strings("left right")
    is_left = z3.InRe(left, lex)
    is_right = z3.InRe(right, lex)
    no_nul = [z3.Not(z3.Contains(x, z3.StringVal(chr(0)))) for x in (left, right)]
    for key, predicates, witness in (
        ("reject-arity", [argc >= 0, argc != 2],
         lambda m: ["0.00"] * m.eval(argc).as_long()),
        ("reject-left", [argc == 2, z3.Not(is_left), right == z3.StringVal("0.00"), *no_nul],
         lambda m: [string_from_model(m, n) for n in (left, right)]),
        ("reject-right", [argc == 2, left == z3.StringVal("0.00"), is_left, z3.Not(is_right), *no_nul],
         lambda m: [string_from_model(m, n) for n in (left, right)]),
    ):
        row = query(directory, key, predicates, witness)
        row["predicted_exit"] = 2
        cases.append(row)
    for delta in (-11, -10, -9, 0, 9, 10, 11):
        cases.append(query(directory, f"boundary-{delta}", [env["bound"], difference == delta],
                           lambda m: values_for(m, env)))
    for index, (predicate, outcome, trace) in enumerate(taken):
        row = query(directory, f"path-{index}", [env["bound"], predicate],
                    lambda m: values_for(m, env))
        row["predicted_manual_review"] = outcome
        row["trace"] = trace
        cases.append(row)
    for row in cases:
        if "witness" in row:
            row["replay"] = observe(row["id"], row["witness"], cli(path, row["witness"]))
    return cases


def formal(directory, path, pattern, decision, include_language=True):
    env = variables()
    difference = env["difference"]
    size = magnitude(difference)
    left_ok, right_ok = z3.Bools("left_valid right_valid")
    argc = z3.Int("count")
    enter_success = z3.Not(z3.Or(argc != 2, z3.Or(z3.Not(left_ok), z3.Not(right_ok))))
    required_success = z3.And(argc == 2, left_ok, right_ok)
    manual = z3.Or(*[guard for guard, value, _ in paths(decision, env) if value])
    required_manual = z3.Or(difference < -10, difference > 10)

    major, minor = size / 100, size % 100
    tens, units = minor / 10, minor % 10
    displayed_value = (major * 100 + tens * 10 + units) * z3.If(difference < 0, -1, 1)
    sample = lambda m: values_for(m, env)
    formulas = [
        ("REQ01-exact-precision-bound", [env["bound"], size >= 10**15], sample),
        ("REQ01-signed-two-digit-representation", [env["bound"],
          z3.Or(displayed_value != difference, z3.If(difference < 0, -1, 1) * size != difference,
                z3.And(difference == 0, difference < 0), tens < 0, tens > 9, units < 0, units > 9)], sample),
        ("REQ02-threshold-violation", [env["bound"], z3.Xor(manual, required_manual)], sample),
        ("REQ03-dispatch-violation", [argc >= 0, z3.Xor(enter_success, required_success)], None),
    ]
    rows = [query(directory, key, shape, witness) for key, shape, witness in formulas]
    if include_language:
        accepted, spec = implementation_regex(pattern), specification_regex()
        language = query(directory, "REQ03-acceptance-language", [accepted != spec])
        rows.append(language)
    if include_language and language["result"] == "sat":
        left, right = z3.Strings("ledger_text clearing_text")
        different = z3.Xor(z3.InRe(left, accepted), z3.InRe(left, spec))
        rows.append(query(directory, "REQ03-language-counterexample",
                          [different, right == z3.StringVal("0.00"),
                           z3.Not(z3.Contains(left, z3.StringVal(chr(0))))],
                          lambda m: [string_from_model(m, text) for text in (left, right)]))
    for row in rows:
        if "witness" in row:
            row["replay"] = observe(row["id"], row["witness"], cli(path, row["witness"]))
    return rows
