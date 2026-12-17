"""Parse a final numeric answer without using the ground-truth value.

Supports decimal/scientific notation, numeric fractions, and explicit common
units for this dataset. Ambiguous ranges and unsupported expressions fail
closed rather than selecting their last digit.
"""
import ast
import math
import re
import json
from decimal import Decimal
from fractions import Fraction


def implicit_answer_unit(doc):
    """Interpret a bare relative decrease as a ratio unless a percentage is requested."""
    question = str(doc.get('prompt_text_sent') or doc.get('prompt_text') or doc.get('problem') or '')
    instructions = question + '\n' + str(doc.get('system_prompt') or '')
    if re.search(r'%|\bpercent(?:age)?\b|\bper\s+cent\b|百分', instructions, re.I):
        return None
    if re.search(r'\brelative decrease\b', question, re.I):
        return 'dimensionless'
    return None


def _structured_final_fields(text):
    """Read a terminal report's named target; never compute auxiliary fields.

    JSON numeric lexemes remain strings, including written trailing zeroes.
    Unknown schemas and duplicate/competing targets remain unsupported.
    """
    xml = re.search(r'(?:^|\n)\s*<output>\s*(.*?)\s*</output>\s*$', text, re.S | re.I)
    if xml:
        target = []
        for line in xml[1].splitlines():
            if not line.strip():
                continue
            main = re.fullmatch(r'\s*(?:absolute change|absolute difference|distance change)\s*:\s*(.+)', line, re.I)
            if main and _quantity(_clean(main[1])):
                target.append(_clean(main[1]))
            elif not re.fullmatch(r'\s*(?:initial distance|final distance|distance at t\s*=\s*[\d.]+s)\s*:\s*[\d.eE+\-]+\s*', line, re.I):
                return text
        if len(target) == 1:
            return text[:xml.start()] + '\nFinal Answer: ' + target[0]
    match = re.search(r'(?:^|\n)\s*(\{[^{}]*\})\s*$', text, re.S)
    if not match:
        return text
    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('Duplicate final report field')
            result[key] = value
        return result
    try:
        obj = json.loads(match[1], parse_float=str, parse_int=str,
                         object_pairs_hook=unique_pairs)
    except (ValueError, TypeError):
        return text
    targets = [key for key in ('answer', 'final_answer', 'result', 'distance', 'distance_change', 'difference') if key in obj]
    if len(targets) != 1:
        return text
    target = targets[0]
    allowed = {target, 'unit'} | ({'distance_a', 'distance_b'} if target == 'difference' else set())
    if set(obj) - allowed or not isinstance(obj[target], str) or not re.fullmatch(_LITERAL, obj[target]):
        return text
    unit = obj.get('unit', '')
    if not isinstance(unit, str) or unit and _unit(unit) not in _UNITS:
        return text
    candidate = obj[target] + (' ' + unit if unit else '')
    prefix = text[:match.start()]
    # A repeated JSON report cannot silently replace a conflicting box or
    # repair its precision (1.2 followed by 1.20 remains the first literal).
    for _, _, body in _box_spans(prefix):
        old, new = _quantity(_clean(body)), _quantity(candidate)
        if not old or not new:
            return text
        same, primary = _repeated_quantity(old, new, False)
        if not same or primary is None:
            return text
        candidate = primary
    return prefix + '\nFinal Answer: ' + candidate


def _presentation(text):
    """Remove display wrappers only; never alter numerical spelling."""
    text = re.sub(r'(?<![\w*])\*\*(?!\*)(.+?)\*\*(?!\*)', r'\1', text, flags=re.S)
    text = re.sub(r'```(?:json)?[ \t]*\n(.*?)```', lambda m: m[1].strip(), text, flags=re.I | re.S)
    text = re.sub(r'(?<!`)`([^`\n]+)`(?!`)', r'\1', text)
    text = re.sub(r'\\[(\[]|(?<!})\\[)\]]', '', text)
    text = re.sub(r'(?<![\\\w])boxed\s*\{', r'\\boxed{', text)
    text = re.sub(r'<(boxed|box|answer)>\s*(.*?)\s*</\1>',
                  lambda m: r'\boxed{' + m[2] + '}', text, flags=re.I | re.S)
    # A terminal mixed XML/LaTeX wrapper still identifies a written answer;
    # repair its delimiter only, never its number, sign, unit or precision.
    text = re.sub(r'(?im)^\s*<(?:boxed|box|answer)>\s*([^<>\n{}]+)\}\s*$',
                  lambda m: r'\boxed{' + m[1] + '}', text)
    text = text.translate(str.maketrans({'（': '(', '）': ')'}))
    text = re.sub(r'\\end\s*\{(?:document|ref)(?:\}|>)', '', text, flags=re.I)
    text = re.sub(r'</(?:body|ref)>', '', text, flags=re.I)
    text = re.sub(r'(?im)^\s*(?:#{1,6}\s*|[✅✔]\s*)+', '', text)
    text = re.sub(r'(?m)^\s*>\s*', '', text)
    text = re.sub(r'(?m)^\s*\${1,2}\s*$', '', text)
    text = re.sub(r'\(\s*(?:(?:rounded\s+)?to\s+)?(?:\d+|one|two|three|four|five)\s+'
                  r'(?:significant figures|s\.?f\.?|decimal places)\s*\)|\(\s*保留\s*\d+\s*位有效数字\s*\)',
                  '', text, flags=re.I)
    # Permit a literal single-field JSON final response, retaining its lexeme.
    text = re.sub(r'(?is)(?:^|\n)\s*(?:json\s*)?\{\s*"(?:answer|final_answer|[a-z_]+)"\s*:\s*'
                  r'("[^"\n]*"|[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*\}\s*$',
                  lambda m: '\nFinal Answer: ' + m[1].strip('"'), text)
    return _structured_final_fields(text.strip()).strip()


def _final_presentation(text):
    text = _presentation(strip_thinking(text))
    # A named final-answer section can contain a plain sentence rather than
    # a box. A leading answer followed by "Key Reasoning" is likewise explicit.
    sections = list(re.finditer(r'(?im)^\s*(?:step\s+\d+\s*:\s*)?final\s+answer[^\n]*:\s*\n', text))
    reasoning = re.search(r'(?im)^\s*key\s+reasoning\s*:', text)
    region = text[sections[-1].end():].strip() if sections else (
        text[:reasoning.start()].strip() if reasoning else text)
    if not _boxes(region) and (sections or reasoning):
        lines = [line.strip() for line in region.splitlines() if line.strip() and line.strip() != '---']
        if lines:
            sentence = lines[0] if sections or reasoning else lines[-1]
            parts = list(re.finditer(r'\b(?:is|equals)\s+(?:approximately\s+|about\s+)?', sentence, re.I))
            if parts and not re.search(r'\b(?:if|unless|either|or|not|unknown)\b', sentence, re.I):
                clause = sentence[parts[-1].end():].strip()
                clause = re.sub(r',?\s*(?:rounded to|which retains)\s+(?:three|3)\s+significant figures[^\d]*$', '', clause, flags=re.I)
                clause = re.sub(r'(?<=[A-Za-z%\}²³])\.$', '', clause)
                if clause.endswith('.') and '.' in clause[:-1]:
                    clause = clause[:-1]
                if _quantity(_clean(clause)):
                    text = 'Final Answer: ' + clause
    # Final headers may be followed by blank lines / a display-math block.
    text = re.sub(r'(?im)^(\s*(?:final\s+answer|最终答案|答案)\s*[:：])\s*\n\s*', r'\1 ', text)
    # Explicit answer declarations are eligible; arbitrary reasoning sentences
    # and simulated tool output are not. Keep the whole declared clause so
    # conflicting alternatives and unresolved formulas still fail closed.
    declarations = list(re.finditer(
        r'(?im)(?:^|(?<=[.!?])\s+)\s*(?:final\s+answer\s*:\s*)?'
        r'(?:(?:rounded to (?:three|3) significant figures|thus|therefore|hence|so)[,:]?\s+)?'
        r'(?:the\s+)?(?:final\s+(?:numerical\s+)?answer|answer|result)\s+is\s*:?\s+([^\n]+)', text))
    if declarations:
        match = declarations[-1]
        later = text[match.end():]
        if _boxes(later) or re.search(r'(?im)^\s*final\s+answer\s*:', later):
            return text
        if re.search(r'\bresult\s+is\s+', match[0], re.I) and later.strip():
            return text  # An intermediate result is not a final declaration.
        clause = match[1].strip()
        # A statement ABOUT the answer cannot overwrite an actual answer.
        if re.match(r'(?:rounded|consistent|based|given|shown|expressed|reported|calculated|obtained|derived|correct|positive|negative|independent)\b', clause, re.I):
            return text
        clause = re.sub(r'\.\s+I hope it is correct\.?\s*$', '', clause, flags=re.I)
        clause = re.sub(r'\s*\(rounded to (?:three|3) significant figures\)\.?$', '', clause, flags=re.I)
        # A sentence period is punctuation, whereas "120." can encode precision.
        clause = re.sub(r'(?<=[A-Za-z%\}])\.$', '', clause)
        if clause.endswith('.') and '.' in clause[:-1]:
            clause = clause[:-1]
        if _boxes(text[:match.start()]) and not _quantity(_clean(clause)):
            return text
        text = text[:match.start()] + '\nFinal Answer: ' + clause
    return text

def strip_thinking(text):
    for tag in ('tool_code', 'tool_result', 'tool_response'):
        text = re.sub(rf'<{tag}>.*?</{tag}>', '', text or '', flags=re.I | re.S)
        text = re.sub(rf'<{tag}>.*$', '', text, flags=re.I | re.S)
    for tag in ('think', 'analysis', 'reasoning'):
        text = re.sub(rf'<{tag}>.*?</{tag}>', '', text or '', flags=re.I | re.S)
        # An unfinished thought has no final answer, even with a boxed number.
        text = re.sub(rf'<{tag}>.*$', '', text, flags=re.I | re.S)
    text = re.sub(r'```(?:python|tool_code|tool_result|tool_response|output)\b[^\n]*\n.*?(?:```|$)',
                  '', text, flags=re.I | re.S)
    if '</think>' in text.lower():
        text = re.split(r'</think>', text, flags=re.I)[-1]
    return text.strip()


def _boxes(text):
    result = []
    for match in re.finditer(r'\\boxed\s*\{', text):
        start = match.end()
        depth = 1
        for i in range(start, len(text)):
            depth += (text[i] == '{') - (text[i] == '}')
            if depth == 0:
                result.append((text[start:i], text[i+1:]))
                break
    return result


def _clean(text):
    text = text.strip().strip('$').replace('−', '-').replace('–', '-')
    text = text.translate(str.maketrans({'（': '(', '）': ')'}))
    superscripts = str.maketrans('⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺', '0123456789-+')
    text = re.sub(r'[⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]+', lambda m: '^' + m.group().translate(superscripts), text)
    for _ in range(5):
        text = re.sub(r'\\(?:mathrm|textrm|text|textbf|operatorname)\{([^{}]*)\}', r' \1 ', text)
    text = re.sub(r'\{\\rm\s+([^{}]+)\}', r' \1 ', text)
    text = re.sub(r'\\mathrm\s+([A-Za-z]+)', r' \1 ', text)
    text = re.sub(r'\\(?:left|right)', '', text)
    text = re.sub(r'\\(?:big|Big|bigg|Bigg)[lr]?\b', '', text)
    text = text.replace(r'\mu', 'μ').replace(r'\approx', '≈').replace(r'\simeq', '≈')
    text = re.sub(r'\\(?:,|;|!|quad|qquad| )', ' ', text)
    text = text.replace('\\%', '%')
    text = text.replace('\\times', '*').replace('\\cdot', '*').replace('×', '*').replace('·', '*')
    text = re.sub(r'(?<=\d)\s*[xX]\s*(?=10\s*\^)', '*', text)
    for _ in range(5):
        new = re.sub(r'\\(?:dfrac|tfrac|frac)\{([^{}]+)\}\{([^{}]+)\}', r'((\1)/(\2))', text)
        if new == text:
            break
        text = new
    text = re.sub(r'\\(?:dfrac|tfrac|frac)(\d)(\d)(?!\d)', r'((\1)/(\2))', text)
    text = re.sub(r'\^\s*\{([+-]?\d+)\}', r'**(\1)', text)
    text = re.sub(r'\^\s*([+-]?\d+)', r'**(\1)', text)
    # Commas are accepted only as conventional thousands separators.
    text = re.sub(r'(?<=\d),(?=\d{3}(?:\D|$))', '', text)
    return text.strip()


def _unit(text):
    text = _clean(text).strip().rstrip('.').strip()
    text = text.replace('**', '^').replace('(', '').replace(')', '')
    text = re.sub(r'\s+', '', text).replace('\\', '')
    return text


_UNITS = {
    'm': ('length', 1), 'cm': ('length', .01), 'mm': ('length', .001),
    '米': ('length', 1), '公尺': ('length', 1), '厘米': ('length', .01), '公分': ('length', .01), '毫米': ('length', .001),
    'ft': ('length', .3048), 'foot': ('length', .3048), 'feet': ('length', .3048),
    's': ('time', 1), 'second': ('time', 1), 'seconds': ('time', 1), 'ms': ('time', .001),
    'm/s': ('speed', 1), 'ms^-1': ('speed', 1), 'cm/s': ('speed', .01), 'mm/s': ('speed', .001), 'km/h': ('speed', 1/3.6),
    'm/s^2': ('acceleration', 1), 'ms^-2': ('acceleration', 1), 'cm/s^2': ('acceleration', .01),
    'J': ('energy', 1), 'j': ('energy', 1), 'mJ': ('energy', .001), 'kJ': ('energy', 1000), 'uJ': ('energy', 1e-6), 'μJ': ('energy', 1e-6), 'µJ': ('energy', 1e-6),
    'N': ('force', 1), 'n': ('force', 1), 'mN': ('force', .001), 'kN': ('force', 1000),
    'kg*m^2': ('inertia', 1), 'kgm^2': ('inertia', 1), 'g*cm^2': ('inertia', 1e-7), 'gcm^2': ('inertia', 1e-7),
    'rad/s': ('angular_speed', 1), 'rads^-1': ('angular_speed', 1), 'deg/s': ('angular_speed', math.pi/180),
    'rad/s^2': ('angular_acceleration', 1), 'rads^-2': ('angular_acceleration', 1), 'deg/s^2': ('angular_acceleration', math.pi/180),
    'Hz': ('frequency', 1), 'hz': ('frequency', 1), 's^-1': ('frequency', 1),
    'ratio': ('ratio', 1), 'dimensionless': ('ratio', 1), '%': ('ratio', .01),
    'percent': ('ratio', .01), 'per cent': ('ratio', .01),
    '1': ('ratio', 1), 'unitless': ('ratio', 1), '无量纲': ('ratio', 1),
    'time': ('ratio', 1), 'times': ('ratio', 1),
    'kg': ('mass', 1), 'g': ('mass', .001), 'mg': ('mass', 1e-6),
    # Impulse and momentum have the same physical dimension.
    'Ns': ('momentum', 1), 'mNs': ('momentum', .001), 'kNs': ('momentum', 1000),
    'kgm/s': ('momentum', 1), 'kgms^-1': ('momentum', 1),
    'gm/s': ('momentum', .001), 'gms^-1': ('momentum', .001),
    'kgcm/s': ('momentum', .01), 'gcm/s': ('momentum', 1e-5),
    'W': ('power', 1), 'mW': ('power', .001), 'kW': ('power', 1000), 'J/s': ('power', 1),
}

# Word spellings are unit aliases, not an inference from the question.
for word, symbol in {
    'joule': 'J', 'watt': 'W', 'newton': 'N', 'meter': 'm', 'metre': 'm',
    'centimeter': 'cm', 'centimetre': 'cm', 'millimeter': 'mm',
    'kilogram': 'kg', 'gram': 'g',
}.items():
    for spelling in (word, word + 's', word.capitalize(), (word + 's').capitalize()):
        _UNITS[spelling] = _UNITS[symbol]

# Explicit product spellings prevent confusing m*s with ms (milliseconds).
for product, compact in {
    'N*s': 'Ns', 'mN*s': 'mNs', 'kN*s': 'kNs',
    'kg*m/s': 'kgm/s', 'kg*m*s^-1': 'kgms^-1',
    'g*m/s': 'gm/s', 'g*m*s^-1': 'gms^-1',
    'kg*cm/s': 'kgcm/s', 'g*cm/s': 'gcm/s',
    'm*s^-1': 'ms^-1', 'm*s^-2': 'ms^-2',
    'rad*s^-1': 'rads^-1', 'rad*s^-2': 'rads^-2',
    'J*s^-1': 'J/s',
}.items():
    _UNITS[product] = _UNITS[compact]

# Normalize registry keys by the same rules as supplied and expected units.
_UNITS = {_unit(key): value for key, value in _UNITS.items()}


def _evaluate_numeric(expression):
    if len(expression) > 256:
        raise ValueError('expression too long')
    tree = ast.parse(expression.strip(), mode='eval')
    if sum(1 for _ in ast.walk(tree)) > 40:
        raise ValueError('expression too complex')
    def evaluate(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return float(node.value)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            return evaluate(node.operand) * (-1 if isinstance(node.op, ast.USub) else 1)
        if isinstance(node, ast.BinOp):
            a, b = evaluate(node.left), evaluate(node.right)
            if isinstance(node.op, ast.Add): return a+b
            if isinstance(node.op, ast.Sub): return a-b
            if isinstance(node.op, ast.Mult): return a*b
            if isinstance(node.op, ast.Div): return a/b
            if isinstance(node.op, ast.Pow) and abs(b) <= 308: return a**b
        raise ValueError('unsupported numeric expression')
    value = evaluate(tree.body)
    if not isinstance(value, (float, int)) or not math.isfinite(value):
        raise ValueError('nonfinite answer')
    return float(value)


def _strip_direction_annotation(candidate):
    """Remove an explicit direction annotation, never another numeric answer."""
    direction = r'(?:left|right|up|down)(?:ward)?|clockwise|counterclockwise|horizontally|vertically|along|toward|opposite'
    lead = rf'(?:(?:directed|moving|pointing|acting)\s+)?(?:to\s+the\s+)?(?:{direction})\b'
    # Parentheses within exponents are not annotations. Only a trailing
    # direction phrase with no digits, equations, alternatives or negation
    # qualifies; retain the written number and sign exactly as supplied.
    pattern = rf'\s*(?:\(\s*({lead}[^()]*)\s*\)|,\s*({lead}.*))\s*[.]?\s*$'
    match = re.search(pattern, candidate, flags=re.I)
    if match:
        annotation = match.group(1) or match.group(2)
        if not re.search(r'[\d=<>]|\b(?:not|neither|either|or|if|unless)\b', annotation, flags=re.I):
            return candidate[:match.start()].rstrip()
    return candidate


def _strip_equivalent_unit(candidate):
    """Accept e.g. N*s (kg*m/s), only with identical dimensions AND scale."""
    match = re.search(r'\s*\(([^()]+)\)\s*$', candidate)
    if not match:
        return candidate
    alias = _UNITS.get(_unit(match.group(1)))
    if alias is None:
        return candidate
    prefix = candidate[:match.start()].rstrip()
    for split in range(1, len(prefix)):
        if _UNITS.get(_unit(prefix[split:])) != alias:
            continue
        try:
            _evaluate_numeric(prefix[:split])
        except (ValueError, SyntaxError, ZeroDivisionError, OverflowError, TypeError):
            continue
        return prefix
    return candidate


def _strip_text_explanation(candidate):
    """Discard a trailing prose-only explanation after a complete value.

    No numbers, formulas, conditional/alternative answers or unit-only
    annotations qualify. This never extracts a number from ordinary prose.
    """
    match = re.search(r'\s+\(\s*([^()]*)\s*\)\s*[.]?\s*$', candidate)
    if not match:
        return candidate
    note = match.group(1)
    if (len(re.findall(r'[A-Za-z]{3,}', note)) < 2
            or re.search(r'[\d=<>\\{}*/^]|\b(?:not|neither|either|or|if|unless|unknown|undetermined|insufficient)\b', note, re.I)
            or _unit(note) in _UNITS):
        return candidate
    prefix = candidate[:match.start()].strip()
    parts = re.fullmatch(r'([\d.eE+\-*/()\s]+)(.*?)', prefix, re.S)
    if not parts:
        return candidate
    numeric, unit = parts.groups()
    if unit.strip() and _unit(unit) not in _UNITS:
        return candidate
    try:
        _evaluate_numeric(numeric)
    except (ValueError, SyntaxError, ZeroDivisionError, OverflowError, TypeError):
        return candidate
    return prefix


_LITERAL = r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:(?:[eE][+-]?\d+)|(?:\s*\*\s*10\s*\*\*\s*\([+-]?\d+\)))?'


def _quantity(text):
    """A complete written quantity, with an exact value for equivalence checks."""
    text = text.strip().rstrip('.,;').strip()
    match = re.fullmatch(rf'({_LITERAL})\s*(.*)', text, re.S)
    if not match:
        return None
    literal, unit = match.groups()
    unit = unit.strip()
    info = _UNITS.get(_unit(unit)) if unit else None
    if unit and info is None:
        return None
    scientific = re.fullmatch(r'(.+?)\s*\*\s*10\s*\*\*\s*\(([+-]?\d+)\)', literal)
    try:
        if scientific:
            mantissa, exponent = scientific.groups()
            if abs(int(exponent)) > 308:
                return None
            value = Fraction(Decimal(mantissa.strip())) * Fraction(10) ** int(exponent)
        else:
            dec = Decimal(literal)
            if abs(dec.adjusted()) > 308:
                return None
            value = Fraction(dec)
    except (ValueError, ArithmeticError):
        return None
    return literal.strip() + (' ' + unit if unit else ''), value, info


def _quantity_prefix(text):
    """A written literal plus a known unit, without swallowing later prose."""
    text = _clean(text)
    match = re.match(rf'^({_LITERAL})(.*)$', text, re.S)
    if not match:
        return None, text
    literal, suffix = match.groups()
    choices = [(0, literal, suffix)]
    for end in range(1, min(len(suffix), 80) + 1):
        unit = suffix[:end].strip()
        if not unit or re.search(r'[(){}\[\]<>]', unit):
            continue
        if end < len(suffix) and suffix[end].isalpha():
            continue
        if _unit(unit) in _UNITS:
            choices.append((end, literal + ' ' + unit, suffix[end:]))
    _, candidate, rest = max(choices, key=lambda x: x[0])
    return candidate, rest.strip()


def _measurement_context(text):
    """Only a locative/time qualifier, never a competing target value."""
    text = text.strip().rstrip('.,;').strip()
    if not text:
        return True
    if re.search(r'\b(?:or|if|unless|either|alternatively|instead|unknown|undetermined|answer)\b', text, re.I):
        return False
    return bool(re.fullmatch(
        r'(?:(?:away\s+)?from\s+(?:the\s+)?(?:camera|center\b[^\n]*)|apart|'
        r'between\s+(?:["“]?before release["”]?|the moment it is released)\s+and\s+[^\n]+)',
        text, re.I))


def _reported_main(text):
    """Last equality in the main clause, never an equality inside a note."""
    depth = 0
    last = 0
    for i, char in enumerate(text):
        if char in '({[':
            depth += 1
        elif char in ')}]':
            depth -= 1
        elif char in '=≈≃' and depth == 0:
            last = i + 1
    main = text[last:].strip()
    main = re.sub(r'^(?:(?:about|approximately|approx\.?|roughly)\s+|[约約]\s*(?=[+-]?(?:\d|\.\d)))', '', main, flags=re.I)
    if main and not re.match(r'[+\-\d.(]', main):
        # Only an explicit prose answer declaration can precede the number.
        # Symbols such as mgh, v_0 and unresolved formulas do not qualify.
        declaration = re.match(
            rf"^[A-Za-z][A-Za-z\s'’.,:()–—-]*?\b(?:approximately|about|roughly|is|equals|magnitude(?: of)?|increase is)\s+({_LITERAL})",
            main, flags=re.I,
        )
        if declaration:
            main = main[declaration.start(1):]
        else:
            declaration = re.search(rf'\bgiving a relative\s+[“"\']?(?:decrease|change)[”"\']?\s+of\s+(?:about|approximately)\s+({_LITERAL})', main, re.I)
            if declaration:
                main = main[declaration.start(1):]
    return main


def _annotation_is_safe(note, quantity, approximate_main=False, allow_rounded_restatement=True):
    """Validate notes without using the question, GT, or a model judge.

    Supporting calculations are not evaluated. Repeated answers must agree
    after unit conversion. An explicitly approximate restatement can differ
    within its written resolution; the main answer is never rounded/changed.
    """
    canonical, value, info = quantity
    # A named camera-angle assumption is not a second distance candidate.
    # Match the whole note; never discard alternative distances or formulas.
    if info and info[0] == 'length' and re.fullmatch(
            r'\(?\s*(?:assuming|using|with)\s+(?:a\s+)?'
            r'(?:(?:typical|horizontal|camera)\s+)*\d+(?:\.\d+)?\s*'
            r'(?:°|degrees?|\^\\circ)\s*'
            r'(?:(?:horizontal|camera)\s+)*(?:field of view|fov)\s*\)?[.]?',
            note.strip(), re.I):
        return canonical
    if re.search(r'\b(?:neither|either|unless|unknown|undetermined|insufficient|alternative|instead|answer)\b|\bif\b', note, re.I):
        return None
    if re.search(r'\bnot\s+(?:the\s+)?(?:answer|final|directed)\b', note, re.I):
        return None
    # Remove known unit aliases only after checking their dimension and scale.
    alias = note.strip().strip('() ,.;')
    if _unit(alias) in _UNITS:
        return canonical if info == _UNITS[_unit(alias)] else None
    # A formula explicitly introduced as a derivation is explanatory; it is
    # not another scalar answer. Never evaluate it or substitute its inputs.
    note = re.split(r'\bgiven by\b', note, maxsplit=1, flags=re.I)[0]
    # A bare power of ten is a written numeric value. Make its implicit
    # coefficient explicit only in the explanatory note, so 10**(-2) is not
    # misread as the competing value 10. Preserve the reported primary.
    note = re.sub(r'(?<![\w.*])10\s*\*\*\s*\(([+-]?\d+)\)', r'1*10**(\1)', note)
    # Fractional coefficients multiplying symbolic variables are formulas,
    # unlike a standalone repeated numerical ratio such as (5/7).
    note = re.sub(r'\(\(\d+\)/\(\d+\)\)\s*(?=[A-Za-z\\])', '', note)
    note = re.sub(r'\(\((\d+)\)/\((\d+)\)\)', r'\1/\2', note)
    support_pattern = r'\b(?:since|using|with|from|corresponding|determined|found|arising|for a measured|for a rise|moves|moving)\b'
    support = bool(re.search(support_pattern, note, re.I))
    direction = bool(re.search(r'\b(?:left|right|leftward|rightward|upward|downward|clockwise|counterclockwise|magnitude|speed|back up|decreases at an average rate)\b', note, re.I))
    # Extract complete numeric quantities in explanations, not subscripts or
    # coefficients in unresolved products such as 3mg or v_0.
    mentions = []
    def resolution(literal):
        if '/' in literal:
            return Fraction(0)  # A fraction is exact, not a decimal rounding.
        scientific = re.fullmatch(r'(.+?)\s*\*\s*10\s*\*\*\s*\(([+-]?\d+)\)', literal)
        if scientific:
            mantissa, exponent = scientific.groups()
            power = Decimal(mantissa.strip()).as_tuple().exponent + int(exponent)
        else:
            power = Decimal(literal).as_tuple().exponent
        return Fraction(10) ** power
    for match in re.finditer(rf'(?<![\w.])((?:\d+\s*/\s*\d+)|(?:{_LITERAL}))(?![\w.])', note):
        after = note[match.end():]
        before = note[:match.start()]
        if re.search(r'(?:\*\*\(|[_^])\s*$', before):
            continue
        if re.match(r'\s*\^\\circ', after):
            continue  # An angle in a direction annotation is not a new speed.
        if re.match(r'\s*\*\s*m\s*g\b', after):
            continue  # e.g. 1.5*mg is a supporting expression, not 1.5 N.
        if re.match(r'\s+m\s+g\b', after):
            continue
        labelled_support = bool(re.search(support_pattern, before, re.I))
        if re.search(r'\b(?:v_\w+|v|h|r|t|a|theta)\s*[=≈]\s*$', before):
            labelled_support = True
        if '/' in match.group(1):
            numerator, denominator = match.group(1).split('/')
            if int(denominator) == 0:
                return None
            other_value = Fraction(int(numerator), int(denominator))
        else:
            other = _quantity(match.group(1))
            if not other:
                return None
            other_value = other[1]
        unit_match = None
        for end in range(1, min(len(after), 35) + 1):
            spelling = after[:end].strip()
            entry = _UNITS.get(_unit(spelling))
            if entry and (end == len(after) or not re.match(r'[A-Za-z*/^\d]', after[end])):
                unit_match = (spelling, entry, end)
        if unit_match:
            unit, entry, unit_end = unit_match
            component = bool(re.search(r'\bv_[xy]\s*[=≈]\s*$', before))
            component |= bool(re.search(r'\bweight\s+mg\s*[=≈]\s*$', before, re.I))
            component |= bool(re.match(r'\s+for\s+[A-Z]\b', after[unit_end:]))
            mentions.append((other_value, entry, labelled_support, component, resolution(match.group(1))))
        elif not labelled_support:
            # Bare repeated numbers (e.g. e≈1) have the main answer's unit.
            entry = ('ratio', 1) if info and info[0] == 'ratio' else info
            mentions.append((other_value, entry, labelled_support, False, resolution(match.group(1))))
    ratio_inferred = info is None and any(entry and entry[0] == 'ratio' for _, entry, _, _, _ in mentions)
    effective = ('ratio', 1) if ratio_inferred else info
    main_literal = re.match(_LITERAL, canonical).group()
    main_resolution = resolution(main_literal) * Fraction(str(effective[1] if effective else 1))
    approximate = approximate_main or bool(re.search(r'≈|≃|\b(?:about|approximately|roughly|approx)\b', note, re.I))
    for other_value, entry, labelled_support, component, other_resolution in mentions:
        if component:
            continue
        if effective and entry and effective[0] != entry[0]:
            if labelled_support or support or re.search(r'\b(?:speed|mass|weight|angle|velocity|radius|height)\b|[=*]', note, re.I):
                continue
            return None
        left = value * Fraction(str(effective[1])) if effective else value
        right = other_value * Fraction(str(entry[1])) if entry else other_value
        if re.search(r'\b(?:increase|increases|grows)\b', note, re.I) and left < 0 and right > 0:
            right = -right
        if left != right and not (direction and abs(left) == abs(right)):
            tolerance = max(main_resolution, other_resolution * Fraction(str(entry[1] if entry else 1))) / 2
            # Direction-qualified magnitudes can restate a signed primary.
            # Compare their magnitudes for equivalence only; never replace
            # the primary with its absolute value or with the secondary.
            distance = abs(abs(left) - abs(right)) if direction else abs(left - right)
            if not allow_rounded_restatement or not approximate or distance > tolerance:
                return None
    if re.search(r'\bor\b', note, re.I) and not mentions:
        return None
    if ratio_inferred:
        canonical += ' dimensionless'
    return canonical


def _structured_box(candidate, allow_rounded_restatement=True):
    """Separate the reported main quantity from explanations structurally."""
    # Bare math mg denotes mass times gravity; a unit written \text{mg}
    # remains milligrams. Keep that distinction in explanatory formulas.
    candidate = re.sub(r'\\[, ]\s*mg\b', ' m g', candidate)
    candidate = re.sub(r'(?<![\w{])(\d+(?:\.\d+)?)mg\b', r'\1 m g', candidate)
    cleaned = _clean(candidate).replace('\\\\', ' ')
    # Sentence punctuation after a unit/direction is not part of the unit.
    # Preserve a numerical trailing dot such as 120. (explicit precision).
    cleaned = re.sub(r'(?<=[A-Za-z%²³])\s*\.$', '', cleaned)
    approximate_main = bool(re.search(r'≈|≃|\b(?:about|approximately|roughly|approx)\b', cleaned, re.I))
    if re.search(r'\bor\b', cleaned.split('(', 1)[0].split(',', 1)[0], re.I):
        return None  # Do not select the last equation from alternative answers.
    # Numeric ratios are explicit numeric answers, not an unresolved formula.
    ratio = re.match(r'^(\d+(?:\.\d*)?)\s*:\s*(\d+(?:\.\d*)?)(?=\s|$)', cleaned)
    if ratio:
        rest = cleaned[ratio.end():]
        if not re.search(r'\d|\b(?:or|if|not)\b', rest, re.I):
            return f'({ratio[1]})/({ratio[2]}) dimensionless'
    # Search for a note boundary only once the preceding main clause is a
    # complete quantity. Exponent parentheses and symbol subscripts stay put.
    for i, char in enumerate(cleaned):
        if char not in '(,;—':
            continue
        primary = _reported_main(cleaned[:i])
        quantity = _quantity(primary)
        if quantity:
            if (char == '(' and _unit(cleaned[i+1:].split(')', 1)[0]) not in _UNITS
                    and re.match(r'\s*(?:[A-Za-z]_[A-Za-z0-9{]|[A-Za-z]\s*[+*/-])', cleaned[i+1:])
                    and not re.match(r'\s*[A-Za-z]_[A-Za-z0-9{}]+\s*[=≈]', cleaned[i+1:])):
                return None  # A coefficient times unresolved symbols is no answer.
            if char == '(' and re.match(r'\s*[+\-\d.]', cleaned[i+1:]) and quantity[2] is None:
                # A product in a calculation, e.g. 2(0.033 kg)(0.25 m/s),
                # must reach its final top-level equality before selection.
                continue
            return _annotation_is_safe(cleaned[i:], quantity, approximate_main, allow_rounded_restatement)
    main = _reported_main(cleaned)
    # A prose suffix starts after an explicitly declared number and known
    # unit. Unknown units and incomplete formulas must not be discarded.
    for match in re.finditer(r'\s+(?=(?:directed|to the|down the|up the|leftward|rightward|clockwise|counterclockwise|of its|of the|upon|before|after|at the|decrease|increase|lower than)\b)', main, re.I):
        quantity = _quantity(main[:match.start()])
        if quantity:
            return _annotation_is_safe(main[match.start():], quantity, approximate_main, allow_rounded_restatement)
    # A hyphenated pair of positive numbers is a range, not subtraction.
    if re.match(rf'^({_LITERAL})\s*(?:--?|to)\s*\d', main):
        return None
    ratio = re.fullmatch(r'(\d+(?:\.\d*)?)\s*:\s*(\d+(?:\.\d*)?)', main)
    if ratio:
        return f'({ratio[1]})/({ratio[2]}) dimensionless'
    # A sole numeric estimate inside a prose declaration's parentheses, e.g.
    # "momentum magnitude equals its initial magnitude (≈0.5 kg*m/s)".
    estimates = list(re.finditer(r'\(\s*[≈≃]\s*([^()]+)\)', main))
    if len(estimates) == 1:
        estimate = estimates[0]
        surrounding = main[:estimate.start()] + main[estimate.end():]
        quantity = _quantity(estimate.group(1))
        if quantity and not re.search(r'[\d=\\{}]|\b(?:or|if|unknown|undetermined)\b', surrounding, re.I):
            return quantity[0]
    return main


def _scalar_restatement(candidate, allow_rounded_restatement):
    """Validate a primary scalar and its restatement without consulting GT.

    Return (matched, value). A matched but conflicting restatement fails closed.
    Decimal rounding uses the secondary notation's resolution, never GT tolerance.
    """
    candidate = re.sub(r'\\[, ]\s*mg\b', ' m g', candidate)
    candidate = re.sub(r'(?<![\w{])(\d+(?:\.\d+)?)mg\b', r'\1 m g', candidate)
    cleaned = _clean(candidate)
    match = re.fullmatch(r'(.+?)\s*\(\s*(.*?)\s*\)\s*[.,;]?\s*', cleaned, re.S)
    if not match:
        return False, None
    primary = _quantity(_reported_main(match[1]))
    if re.search(r'\d\s+m\s+g\b', match[2]):
        return False, None  # A supporting weight formula, not milligrams.
    note = re.sub(r'^(?:or|equivalently|i\.e\.,?|rounded(?:\s+to)?|approximately|about)\s*', '', match[2], flags=re.I)
    note = re.sub(r'^a\s+', '', note, flags=re.I)
    note = re.sub(r'\s+(?:as a fraction|as a ratio|decrease)\s*$', '', note, flags=re.I)
    secondary = _quantity(note)
    if not primary or not secondary:
        return False, None
    canonical, value, info = primary
    _, other, other_info = secondary
    # An explicit percentage paired with its decimal ratio supplies context.
    if info is None and other_info and other_info[0] == 'ratio':
        info = ('ratio', 1)
        canonical += ' dimensionless'
    if other_info is None:
        other_info = ('ratio', 1) if info and info[0] == 'ratio' else info
    if info and other_info and info[0] != other_info[0]:
        return True, None
    left = value * Fraction(str(info[1] if info else 1))
    scale = Fraction(str(other_info[1] if other_info else 1))
    right = other * scale
    if left == right:
        return True, canonical
    if not allow_rounded_restatement:
        return True, None
    literal = re.match(_LITERAL, secondary[0]).group()
    scientific = re.fullmatch(r'(.+?)\s*\*\s*10\s*\*\*\s*\(([+-]?\d+)\)', literal)
    decimal = Decimal(scientific[1].strip() if scientific else literal)
    power = decimal.as_tuple().exponent + (int(scientific[2]) if scientific else 0)
    quantum = Fraction(10) ** power * scale
    scaled = abs(left) / quantum
    rounded = (scaled.numerator * 2 + scaled.denominator) // (2 * scaled.denominator)
    expected = rounded * quantum * (-1 if left < 0 else 1)
    # Only a coarser decimal restatement is allowed; never change the primary.
    first_literal = re.match(_LITERAL, primary[0]).group()
    first_sci = re.fullmatch(r'(.+?)\s*\*\s*10\s*\*\*\s*\(([+-]?\d+)\)', first_literal)
    first_decimal = Decimal(first_sci[1].strip() if first_sci else first_literal)
    first_power = first_decimal.as_tuple().exponent + (int(first_sci[2]) if first_sci else 0)
    primary_quantum = Fraction(10) ** first_power * Fraction(str(info[1] if info else 1))
    if quantum > primary_quantum and right == expected:
        return True, canonical
    if re.search(r'≈|≃|\b(?:about|approximately|roughly|approx)\b', match[1] + ' ' + match[2], re.I) and primary_quantum > quantum:
        scaled_other = abs(right) / primary_quantum
        rounded_other = (scaled_other.numerator * 2 + scaled_other.denominator) // (2 * scaled_other.denominator)
        if rounded_other * primary_quantum * (-1 if right < 0 else 1) == left:
            return True, canonical
    return True, None


def _extract_selected_candidate(text, allow_rounded_restatement=False):
    """Select and normalize the reported answer, preserving decimal zeroes."""
    text = _final_presentation(text)
    if not text:
        return None
    last_line = next((line.strip() for line in reversed(text.splitlines()) if line.strip()), '')
    if (not re.search(r'\d', last_line) and re.search(
            r'\b(?:no (?:unique |numerical |numeric )?(?:final )?answer (?:is )?(?:available|can be determined)|'
            r'(?:unable to|cannot|can\x27t) (?:determine|provide) (?:a |the )?(?:unique |numerical |numeric )?(?:final )?answer|'
            r'(?:the )?(?:unique |numerical |numeric )?final answer cannot be determined)\b', last_line, re.I)):
        return None  # Never fall back to an earlier boxed intermediate quantity.
    final = list(re.finditer(r'(?im)^\s*(?:final\s+answer|最终答案|答案)\s*[:：]\s*', text))
    if final:
        tail = text[final[-1].end():].strip()
        candidate = tail.splitlines()[0] if tail else ''
        boxes = _boxes(tail)
        if len(_boxes(candidate)) > 1:
            joined = candidate
            for body, _ in _boxes(candidate):
                joined = joined.replace('\\boxed{' + body + '}', body, 1)
            joined = re.sub(r'\\[()\[\]]', '', joined)
            matched, equivalent = _scalar_restatement(joined, allow_rounded_restatement)
            return equivalent if matched else None
    else:
        boxes = _boxes(text)
        candidate = text if len(text.splitlines()) == 1 else ''
        # Validate equivalent boxes together rather than rejecting their count.
        final_line = text.splitlines()[-1]
        if len(_boxes(final_line)) > 1:
            joined = final_line
            for body, _ in _boxes(final_line):
                joined = joined.replace('\\boxed{' + body + '}', body, 1)
            joined = re.sub(r'\\[()\[\]]', '', joined)
            matched, equivalent = _scalar_restatement(joined, allow_rounded_restatement)
            return equivalent if matched else None
        if not boxes and not candidate:
            # A complete standalone final line is eligible; do not mine prose.
            tail = _clean(final_line)
            matched, equivalent = _scalar_restatement(tail, allow_rounded_restatement)
            if matched:
                return equivalent
            if _quantity(tail):
                candidate = tail
    if boxes:
        candidate, suffix = boxes[-1]
        # A later explicit answer declaration takes precedence over a calculation.
        later = re.sub(r'\\[()\[\]]', '', suffix).strip()
        declaration = re.fullmatch(r'(?:The\s+)?(?:relative decrease|final answer|answer)\s+is\s+(.+)', later, re.I | re.S)
        if declaration and _quantity(_clean(declaration[1])):
            candidate, suffix = declaration[1], ''
        # An explicitly written energy ratio is dimensionless, even without a
        # unit word. This uses symbolic structure, not the reference magnitude.
        energy_ratio = re.search(r'\\frac\{(K_\{[^{}]+\})-(K_\{[^{}]+\})\}\{\1\}', _clean(candidate))
        if energy_ratio:
            main = _reported_main(_clean(candidate))
            quantity = _quantity(main)
            if quantity and quantity[2] is None:
                candidate = quantity[0] + ' dimensionless'
        # An explicitly written unit after the box must also be respected.
        # A closing math delimiter or sentence punctuation ends the answer;
        # subsequent explanatory prose is not a unit attached to the box.
        suffix = suffix.split('\n', 1)[0]
        suffix = re.sub(r'^\s*(?:\\[,;! ]\s*)*', '', suffix)
        # Closing math delimiters do not hide an immediately attached restatement.
        unwrapped_suffix = re.sub(r'^(?:\\[)\]]|\$)+\s*', '', suffix)
        if unwrapped_suffix.startswith('('):
            suffix = unwrapped_suffix
        if suffix.startswith('('):
            # End at the balanced closing parenthesis, excluding sentence punctuation.
            depth = 0
            end = None
            for i, char in enumerate(suffix):
                depth += (char == '(') - (char == ')')
                if depth == 0:
                    end = i + 1
                    break
            candidate += ' ' + (suffix[:end] if end else suffix)
        elif suffix and not suffix.startswith(('\\)', '\\]', '$', '.', ',', ';', ':')):
            unit_suffix = _clean(suffix.splitlines()[0]).split('. ', 1)[0].strip().rstrip('.,;:').strip()
            if _unit(unit_suffix) in _UNITS:
                candidate += ' ' + unit_suffix
            else:
                primary = _quantity(_reported_main(_clean(candidate)))
                if not primary:
                    return None
                # A known unit outside a bare box may be followed by an
                # equivalent restatement or an explicit locative/time clause.
                if primary[2] is None:
                    joined, rest = _quantity_prefix(primary[0] + ' ' + unit_suffix)
                    if joined and _quantity(joined)[2] is not None:
                        if rest.startswith('('):
                            candidate = joined + ' ' + rest
                        elif _measurement_context(rest):
                            candidate = joined
                        else:
                            return None
                    elif not _measurement_context(unit_suffix):
                        return None
                elif not _measurement_context(unit_suffix):
                    return None
        matched, equivalent = _scalar_restatement(candidate, allow_rounded_restatement)
        if matched:
            return equivalent
        candidate = _structured_box(candidate, allow_rounded_restatement)
        if candidate is None:
            return None
    matched, equivalent = _scalar_restatement(candidate, allow_rounded_restatement)
    if matched:
        return equivalent
    candidate = _clean(candidate)
    candidate = re.sub(r'^(?:(?:about|approximately|approx\.?|roughly)\s+|[约約]\s*(?=[+-]?(?:\d|\.\d)))', '', candidate, flags=re.I)
    if re.match(rf'^({_LITERAL})\s*(?:--?|to)\s*\d', candidate):
        return None
    number = r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?'
    percent_equivalent = re.fullmatch(
        rf'({number})\s*(?:\(\s*|,\s*)(?:(?:or|equivalently|i\.e\.,?)\s+)?'
        rf'(?:about\s+)?(?:a\s+)?({number})\s*%\s*(increase|decrease)?\s*\)?',
        candidate, flags=re.I,
    )
    if percent_equivalent:
        # Accept two representations only when they are exactly equivalent.
        # Keep the first literal (including trailing zeroes) for strict L1;
        # the explicit ratio unit allows exact conversion to a percent GT.
        first, percent, change = percent_equivalent.groups()
        if len(first) > 256 or len(percent) > 256:
            return None
        values = [Decimal(first), Decimal(percent)]
        if any(abs(value.adjusted()) > 308 for value in values):
            return None
        ratio, percentage = map(Fraction, values)
        if change and change.lower() == 'increase' and ratio < 0 and percentage > 0:
            percentage = -percentage
        if ratio != percentage / 100:
            return None
        candidate = first + ' dimensionless'
    candidate = _strip_equivalent_unit(_strip_direction_annotation(candidate))
    candidate = _strip_text_explanation(candidate)
    if re.search(r'\b(?:not|neither|either|or)\b', candidate, flags=re.I):
        return None
    candidate = re.sub(r'\s*\(approximately\)\s*$', '', candidate, flags=re.I)
    candidate = re.sub(r'\s*\((?:clockwise|counterclockwise|upward|downward|leftward|rightward)\)\s*$', '', candidate, flags=re.I)
    candidate = re.sub(r'(?:\s*,\s*|\s+)(?:to the (?:left|right)|clockwise|counterclockwise|upward|downward|leftward|rightward|down the (?:plane|slope|incline)|decrease|increase)\s*$', '', candidate, flags=re.I)
    return candidate


_REFUSAL = re.compile(
    r'\b(?:cannot|can\x27t)\s+(?:be\s+)?(?:(?:uniquely|reliably|definitively|precisely)\s+)?'
    r'(?:determined|calculated|stated|inferred|determine|calculate|state|infer|provide)\b|'
    r'\b(?:do(?:es)?\s+not\s+(?:uniquely\s+)?determine\s+(?:a\s+)?unique|'
    r'not\s+(?:uniquely\s+)?(?:determined|determinable)|'
    r'insufficient\s+(?:information|data)|no\s+unique\s+(?:numerical\s+)?(?:answer|value)|'
    r'unable\s+to\s+(?:determine|calculate|provide))\b', re.I)


def _withdraws_boxed_value(suffix, answer_context):
    """Keep a submitted estimate despite a narrow exact-measurement caveat.

    A refusal without an explicit estimate, a unique-value refusal, or an
    actual withdrawal still invalidates the box. No GT or question is used.
    """
    if re.search(r'\b(?:I\s+(?:retract|withdraw)|(?:retract|withdraw|disregard)\s+'
                 r'(?:the\s+|my\s+|that\s+|this\s+)?(?:estimate|answer|value)|'
                 r'(?:estimate|answer|value)\s+(?:is\s+)?(?:withdrawn|retracted|invalid)|'
                 r'do\s+not\s+use\s+(?:the\s+|my\s+|that\s+|this\s+)?'
                 r'(?:estimate|answer|value))\b', suffix, re.I):
        return True
    if not _REFUSAL.search(suffix):
        return False
    if (re.search(r'\b(?:estimate[ds]?|approximately|roughly|about|approx)\b|\\approx\b|[约約]',
                  answer_context, re.I)
            or re.search(r'\b(?:this|that|my)\s+estimate\b', suffix, re.I)):
        # Remove only the exactness limitation, not the remaining sentence:
        # a subsequent refusal or withdrawal must still be detected.
        suffix = re.sub(
            r'\b(?:the\s+)?(?:exact|precise)\s+(?:distance|value|measurement|answer)\s+'
            r'(?:cannot|can\x27t)\s+be\s+(?:(?:precisely|exactly)\s+)?(?:determined|calculated|measured|known)\b',
            '', suffix, flags=re.I)
    return bool(_REFUSAL.search(suffix))


_CORRECTION = re.compile(
    r'\b(?:correction|corrected\s+(?:answer|value)|more\s+precise\s+calculation|'
    r'recalculating|recalculation|I\s+(?:correct|retract|withdraw)|'
    r'(?:previous|earlier)\s+(?:answer|value|result)\s+(?:was|is)\s+(?:wrong|incorrect))\b', re.I)
_FINAL_HEADER = re.compile(
    r'(?im)^\s*(?:step\s+\d+\s*:\s*)?(?:(?:verification\s+and\s+)?final\s+answer(?:\s+with[^\n:]*)?|最终答案|答案)\s*[:：]?\s*(?:\n|(?=\S))'
    r'|(?im:^\s*answer\s*[:：]\s*)')


def _box_spans(text):
    """Balanced boxes with locations, used for evidence and conflict checks."""
    result = []
    for match in re.finditer(r'\\boxed\s*\{', text):
        depth = 1
        for end in range(match.end(), len(text)):
            depth += (text[end] == '{') - (text[end] == '}')
            if depth == 0:
                result.append((match.start(), end + 1, text[match.end():end]))
                break
    return result


def _answer_label(body):
    """Only explicit LHS labels distinguish auxiliary quantities; no GT lookup."""
    body = _clean(body)
    match = re.match(r'^\s*([^=≈≃]+)[=≈≃]', body)
    if not match:
        return ''
    label = re.sub(r'[\s{}|\\]', '', match[1]).lower()
    return label if len(label) <= 40 and not re.search(r'\d', label.replace('_0', '')) else ''


def _repeated_quantity(first, second, allow_rounded_restatement):
    """Compare explicit repetitions, allowing unit elision but never GT inference."""
    if first[1] == second[1] and (first[2] is None or second[2] is None):
        primary = first[0]
        if first[2] is None and second[2] is not None:
            unit = re.fullmatch(rf'({_LITERAL})\s*(.*)', second[0], re.S).group(2)
            primary += ' ' + unit
        return True, primary
    return _scalar_restatement(first[0] + ' (or ' + second[0] + ')', allow_rounded_restatement)


def _explicit_distance_sentence(sentence, allow_first_person=False):
    """An explicit terminal distance report; do not search earlier workings."""
    sentence = sentence.strip()
    if allow_first_person:
        estimate = re.fullmatch(
            r'(?:(?:so|thus|therefore|hence)[,:]?\s+)?I\s+estimate\s+'
            r'(?:that\s+)?the\s+(?:distance|separation)\s+(?:is|as|to\s+be)\s+(.+)',
            sentence, re.I)
        if estimate:
            candidate, rest = _quantity_prefix(estimate[1])
            return candidate if candidate and _quantity(candidate) and _measurement_context(rest) else None
    if not re.match(r'(?i)^(?:(?:so|thus|therefore|hence)[,:]?\s+)?(?:the\b|given\b|based\b)', sentence):
        return None
    if (not re.search(r'\b(?:center|camera|distance|change|separation|balls)\b', sentence, re.I)
            or re.search(r'\b(?:if|unless|either|alternatively|or|unknown|placeholder|intermediate|substituting)\b', sentence, re.I)):
        return None
    matches = []
    for report in re.finditer(
            r'\b(?:is|are|equals|changes by|decreases by|increases by)\s+'
            r'(?:(?:positive and|best estimated as|estimated as|approximately|about|roughly)\s+)*',
            sentence, re.I):
        candidate, rest = _quantity_prefix(sentence[report.end():])
        if candidate and _measurement_context(rest) and _quantity(candidate):
            matches.append(candidate)
    return matches[0] if len(matches) == 1 else None


def _terminal_sentence(text, allow_rounded_restatement, final_section=False):
    """An explicitly reported final quantity, never a search through derivations."""
    text = re.sub(r'(?m)^\s*---+\s*$', '', text).strip()
    paragraphs = [p.strip() for p in re.split(r'\n\s*\n', text) if p.strip()]
    if not paragraphs:
        return None, ''
    paragraph = paragraphs[-1]
    # A named Conclusion / Answer section is also a final reporting location.
    sections = list(re.finditer(r'(?im)^\s*(?:conclusion|answer)\s*:?[ \t]*\n', text))
    if sections:
        tail = text[sections[-1].end():].strip()
        paragraph = re.split(r'\n\s*\n', tail)[0].strip() if tail else ''
    if not paragraph or len(paragraph) > 1600:
        return None, ''
    if re.search(r'\b(?:if|unless|either|alternatively|placeholder)\b', paragraph, re.I):
        return None, paragraph
    paragraph = re.sub(r',\s*(?:retaining|rounded to)\s+(?:three|3)\s+significant figures\s*,', '', paragraph, flags=re.I)
    sentences = re.split(r'(?<=[.!?])\s+(?=[A-Z])|\n', paragraph)
    matches = []
    for sentence in sentences:
        sentence = sentence.strip()
        # A named final section can report its literal in a precision note.
        # This never rounds a number or fills an empty Final Answer section.
        if final_section:
            note = re.fullmatch(r'[-*]?\s*The value\s+(.+?)\s+is rounded to\s+'
                                r'(?:three|3) significant figures(?:, as required)?[.]?', sentence, re.I)
            if note and _quantity(_clean(note[1])):
                matches.append((_clean(note[1]), sentence))
                continue
        # First-person estimates must occupy the entire terminal paragraph or
        # an explicit final section, never a step within a working paragraph.
        natural = _explicit_distance_sentence(sentence, allow_first_person=sentence == paragraph or final_section)
        if natural:
            matches.append((natural, sentence))
            continue
        if not re.match(r'(?i)^(?:(?:thus|therefore|hence|so)[,:]?\s+)?(?:the\s+)?'
                        r'(?:(?:final|average|net|total|relative|calculated|initial|maximum|minimum)\s+)*'
                        r'(?:answer|result|speed|velocity|acceleration|momentum|impulse|force|power|energy|'
                        r'kinetic energy|coefficient|ratio|decrease|increase|magnitude|tension|mass|height|'
                        r'distance|displacement|period|frequency|work|weight|left ball|right ball|ball|pendulum)\b', sentence):
            continue
        if not re.search(r'\b(?:is|equals|of approximately|of about)\b', sentence, re.I):
            continue
        reported_sentence = sentence.replace('$', '')
        magnitude = re.search(r'\b(?:so|therefore|thus)\s+(?:its|the)\s+magnitude\s+is\s+(.+)$', reported_sentence, re.I)
        if magnitude:
            # The model explicitly states the magnitude; do not compute abs().
            reported_sentence = 'The magnitude is ' + magnitude[1]
        candidate = _structured_box(reported_sentence, allow_rounded_restatement)
        if candidate and candidate.endswith('.') and re.search(r'\d\.\d', candidate[:-1]):
            candidate = candidate[:-1]
        if candidate and _quantity(candidate):
            matches.append((candidate, sentence))
    if len(matches) == 1:
        return matches[0]
    return None, paragraph


def final_answer_audit(text, allow_rounded_restatement=False):
    """GT-blind selection trace. No rounding, tool execution or model calls.

    Boxed values are not automatically authoritative: an unresolved choice,
    explicit placeholder, or later withdrawal invalidates them. Earlier
    calculations outside an explicit final section are not competing answers.
    """
    def result(candidate=None, reason='no_explicit_final_answer', source=None, evidence=''):
        return dict(candidate=candidate, reason=reason, source=source, evidence=evidence)
    if '[LMMS_EVAL_TRUNCATED]' in (text or '') or '[LMMS_EVAL_REQUEST_FAILED' in (text or ''):
        return result(reason='generation_incomplete_or_failed')
    public = _presentation(strip_thinking(text or ''))
    if not public:
        return result(reason='no_public_answer')
    declarations = list(re.finditer(r'(?im)^\s*the\s+(?:final\s+)?answer\s+is\s*:?[ \t]*([^\n]+)', public))
    parsed_declarations = []
    primary_report = None
    for declaration in declarations:
        quantity = _quantity(_extract_selected_candidate(declaration.group(0), allow_rounded_restatement) or '')
        if quantity:
            parsed_declarations.append((declaration, quantity))
    if len(parsed_declarations) > 1:
        final_declaration, final_quantity = parsed_declarations[-1]
        for declaration, quantity in parsed_declarations[:-1]:
            between = public[declaration.end():final_declaration.start()]
            if not _CORRECTION.search(between):
                matched, equivalent = _repeated_quantity(quantity, final_quantity, allow_rounded_restatement)
                if not matched or equivalent is None:
                    return result(reason='conflicting_final_declarations', evidence=public)
                if primary_report is None:
                    primary_report = equivalent
    headers = list(_FINAL_HEADER.finditer(public))
    primary_declaration = None
    if len(headers) > 1:
        current = _quantity(_extract_selected_candidate('Final Answer: ' + public[headers[-1].end():], allow_rounded_restatement) or '')
        for index, header in enumerate(headers[:-1]):
            segment = public[header.end():headers[index + 1].start()]
            previous = _quantity(_extract_selected_candidate('Final Answer: ' + segment, allow_rounded_restatement) or '')
            if previous and current and not _CORRECTION.search(segment):
                matched, equivalent = _repeated_quantity(previous, current, allow_rounded_restatement)
                if not matched or equivalent is None:
                    return result(reason='conflicting_final_declarations', evidence=public)
                if primary_declaration is None:
                    primary_declaration = equivalent
    region = public[headers[-1].end():].strip() if headers else public
    boxes = _box_spans(region)
    # Only a withdrawal AFTER the selected box invalidates an earlier value.
    # Ordinary physical assumptions and approximate measurements remain valid.
    suffix = region[boxes[-1][1]:] if boxes else region
    answer_context = region[:boxes[-1][1]].split('\n\n')[-1] if boxes else ''
    if boxes and _withdraws_boxed_value(suffix, answer_context):
        return result(reason='final_value_withdrawn_or_undetermined', evidence=suffix)
    if re.search(r'\bplaceholder\b', region, re.I):
        clauses = [x for x in re.split(r'(?<=[.!?])\s+|\n', region)
                   if re.search(r'\bplaceholder\b', x, re.I)
                   and not re.search(r'\b(?:not|never)\s+(?:a\s+)?placeholder\b', x, re.I)]
        if clauses:
            return result(reason='explicit_placeholder', evidence='\n'.join(clauses))
    if len(boxes) > 1:
        last_start, _, last_body = boxes[-1]
        between = region[boxes[-2][1]:last_start]
        if not _CORRECTION.search(between):
            last = _quantity(_extract_selected_candidate('\\boxed{' + last_body + '}', allow_rounded_restatement) or '')
            last_label = _answer_label(last_body)
            for _, _, body in boxes[:-1]:
                previous = _quantity(_extract_selected_candidate('\\boxed{' + body + '}', allow_rounded_restatement) or '')
                label = _answer_label(body)
                if not previous or not last:
                    continue
                if label and last_label and label != last_label:
                    continue  # Explicitly named different quantities.
                if previous[2] and last[2] and previous[2][0] != last[2][0]:
                    continue
                # Existing exact / rounded unit restatements retain the PRIMARY
                # written literal. In particular 1.2 + 1.20 does not repair L1.
                equivalent = _repeated_quantity(previous, last, allow_rounded_restatement)
                if not equivalent[0] or equivalent[1] is None:
                    if re.search(r'\b(?:if\b[^\n]{0,160}\b(?:means|instead|refers)|alternatively|another interpretation)\b', between, re.I):
                        return result(reason='multiple_conditional_answers', evidence=region)
                    return result(reason='conflicting_final_values', evidence=region)
    selection_region = region
    if len(boxes) > 1 and _CORRECTION.search(region[boxes[-2][1]:boxes[-1][0]]):
        selection_region = region[boxes[-1][0]:]
    candidate = _extract_selected_candidate(('Final Answer:\n' + selection_region) if headers else selection_region, allow_rounded_restatement)
    if headers and not _quantity(candidate or '') and not boxes:
        lines = [line.strip() for line in selection_region.splitlines() if line.strip()]
        # A named final field may place its scalar on the next line (including
        # a JSON display fence already unwrapped above). No derivation search.
        if (len(lines) == 2 and re.fullmatch(r'(?:The\s+)?[A-Za-z\s]+\bis\s*:\s*(?:</ref>)?', lines[0], re.I)
                and _quantity(_clean(lines[1]))):
            candidate = _clean(lines[1])
    if candidate and primary_declaration is not None:
        candidate = primary_declaration
    elif candidate and primary_report is not None and not headers and not boxes:
        candidate = primary_report
    if candidate and (_quantity(candidate) or re.fullmatch(r'[\d.eE+\-*/()\s]+(?:\s+dimensionless)?', candidate)):
        if len(boxes) > 1 and not _CORRECTION.search(region[boxes[-2][1]:boxes[-1][0]]):
            # Preserve the primary spelling for equivalent unlabelled repeats.
            first = _quantity(_extract_selected_candidate('\\boxed{' + boxes[0][2] + '}', allow_rounded_restatement) or '')
            last = _quantity(candidate)
            if first and last and not _answer_label(boxes[0][2]) and not _answer_label(boxes[-1][2]):
                matched, primary = _repeated_quantity(first, last, allow_rounded_restatement)
                if matched and primary is not None:
                    candidate = primary
        return result(candidate, 'selected_explicit_final_answer',
                      'final_section' if headers else ('boxed' if boxes else 'explicit_or_standalone'), region)
    # Retain all legacy supported numerical expressions and unit-bearing
    # answers; the numerical parser / strict precision judge validates them.
    if candidate and re.match(r'^[+\-\d.(]', candidate) and not re.search(r'\b(?:if|or|undefined|unknown)\b', candidate, re.I):
        return result(candidate, 'selected_expression_or_quantity', 'final_section' if headers else 'boxed_or_standalone', region)
    # Never replace an explicit but nonnumeric boxed answer with prose values.
    if boxes:
        return result(reason='nonscalar_or_unsupported_boxed_answer', evidence=region)
    if _REFUSAL.search(region):
        return result(reason='no_unique_numeric_answer', evidence=region)
    natural, evidence = _terminal_sentence(region, allow_rounded_restatement, final_section=bool(headers))
    if natural:
        return result(natural, 'selected_explicit_final_sentence', 'final_sentence', evidence)
    return result(reason='no_explicit_final_answer', evidence=evidence or region)


def extract_final_candidate(text, allow_rounded_restatement=False):
    return final_answer_audit(text, allow_rounded_restatement)['candidate']


def extract_numeric(text, target_unit=None, implicit_unit=None):
    candidate = extract_final_candidate(text, allow_rounded_restatement=True)
    if not candidate:
        return None
    # A numeric unit must be separated from the value; do not consume it as
    # part of the numeric expression (e.g. "1.5 1" means dimensionless 1.5).
    dimensionless = re.fullmatch(r'(.+?)\s+1', candidate, flags=re.S)
    if dimensionless:
        try:
            value = _evaluate_numeric(dimensionless.group(1))
        except (ValueError, SyntaxError, ZeroDivisionError, OverflowError, TypeError):
            pass  # It may be a numeric expression ending in 1, e.g. "2 + 1".
        else:
            expected = _UNITS.get(_unit(target_unit or ''))
            converted = value / expected[1] if expected and expected[0] == 'ratio' else None
            return converted if converted is not None and math.isfinite(converted) else None
    match = re.fullmatch(r'([\d.eE+\-*/()\s]+)(.*?)', candidate, flags=re.S)
    if not match:
        return None
    expression, unit_text = match.groups()
    try:
        value = _evaluate_numeric(expression)
        if unit_text.strip() or implicit_unit:
            supplied = _UNITS.get(_unit(unit_text.strip() or implicit_unit))
            expected = _UNITS.get(_unit(target_unit or ''))
            if supplied is None or expected is None or supplied[0] != expected[0]:
                return None
            value *= supplied[1] / expected[1]
        return value if math.isfinite(value) else None
    except (ValueError, SyntaxError, ZeroDivisionError, OverflowError, TypeError):
        return None
