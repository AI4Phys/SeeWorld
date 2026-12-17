"""L1 strict reporting precision: round only GT, never the model's answer."""
from decimal import Decimal, ROUND_HALF_UP, localcontext
from fractions import Fraction
import re


NUMBER = re.compile(
    r"(?P<mant>[+-]?(?:\d+(?:\.\d*)?|\.\d+))"
    r"(?:(?:[eE](?P<e>[+-]?\d+))|"
    r"(?:\s*\*\s*10\s*\*\*\s*(?:\((?P<p>[+-]?\d+)\)|(?P<q>[+-]?\d+))))?"
    r"(?P<unit>.*)", re.S,
)


def rounded_gt(value, n):
    if type(n) is not int or not 3 <= n <= 10:
        raise ValueError("L1 sig_figs must be an integer between 3 and 10")
    number = Decimal(str(value))
    if not number.is_finite() or abs(number.adjusted()) > 308:
        raise ValueError("Invalid full-precision L1 GT")
    if number == 0:
        return Decimal(0)
    with localcontext() as ctx:
        ctx.prec = max(80, len(number.as_tuple().digits) + n + 5)
        result = number.quantize(Decimal(1).scaleb(number.adjusted() - n + 1), rounding=ROUND_HALF_UP)
        # Carry can increase the exponent, e.g. 9.999 -> 10.0 at N=3.
        return result.quantize(Decimal(1).scaleb(result.adjusted() - n + 1), rounding=ROUND_HALF_UP)


def target_value(doc):
    return rounded_gt(doc["answer_value_full_precision"], doc.get("sig_figs"))


def instruction(doc):
    n = doc["sig_figs"]
    if doc.get("language") == "zh":
        return (f"最终答案应保留 {n} 位有效数字。"
                "如果答案恰好为零，请写 0。")
    return (f"The final answer should retain {n} significant figures. "
            "If the answer is exactly zero, write 0.")


def judge(text, doc):
    from lmms_eval.tasks.seeworld.answer_parser import extract_final_candidate, implicit_answer_unit, _unit, _UNITS
    target = target_value(doc)
    result = dict(
        sig_figs=doc["sig_figs"], gt_answer_full_precision=str(doc["answer_value_full_precision"]),
        gt_answer_scoring_text=str(target), pred_answer_text=None, pred_significant_figures=None,
        precision_compliant=False, numeric_match=False, correct=False,
        precision_failure="unparseable_final_answer", pred_answer_exact=None,
        valid_answer=False,
    )
    candidate = extract_final_candidate(text)
    match = NUMBER.fullmatch(candidate or "")
    if not match:
        return result
    mantissa = match["mant"]
    exponent_text = match["e"] or match["p"] or match["q"]
    if exponent_text is not None and len(exponent_text) > 5:
        return result
    exponent = int(exponent_text or 0)
    if len(mantissa) > 256 or abs(exponent) > 308:
        return result
    unit_text = match["unit"].strip()
    result["pred_answer_text"] = candidate[:match.start("unit")].strip()
    expected = _UNITS.get(_unit(doc.get("gt_unit", "")))
    effective_unit = unit_text or implicit_answer_unit(doc) or doc.get('gt_unit', '')
    supplied = _UNITS.get(_unit(effective_unit))
    if not expected or not supplied or supplied[0] != expected[0]:
        result["precision_failure"] = "invalid_or_incompatible_unit"
        return result
    # Decimal prefixes and percentages are converted exactly, without rounding.
    # Degree/radian conversion is irrational: ask for the requested unit instead.
    if supplied[0].startswith("angular_") and supplied[1] != expected[1]:
        result["precision_failure"] = "use_requested_angular_unit"
        return result
    scale = lambda key, entry: Fraction(5, 18) if key == "km/h" else Fraction(str(entry[1]))
    with localcontext() as ctx:
        ctx.prec = 400
        value = Fraction(Decimal(mantissa).scaleb(exponent))
    value *= scale(_unit(effective_unit), supplied)
    value /= scale(_unit(doc.get("gt_unit", "")), expected)
    result.update(valid_answer=True, pred_answer_exact=str(value), numeric_match=value == Fraction(target))
    digits = mantissa.lstrip("+-").replace(".", "").lstrip("0")
    count = len(digits) if digits else None
    result["pred_significant_figures"] = count
    if not digits:
        compliant = mantissa == "0" and exponent_text is None
        failure = "zero_must_be_written_as_0"
    elif exponent_text is None and "." not in mantissa and mantissa.endswith("0"):
        compliant = False
        failure = "ambiguous_integer_trailing_zeros"
    else:
        compliant = count == doc["sig_figs"]
        failure = "wrong_significant_figures"
    result.update(precision_compliant=compliant,
                  correct=compliant and result["numeric_match"],
                  precision_failure=None if compliant else failure)
    return result
