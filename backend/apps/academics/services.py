from decimal import Decimal, ROUND_HALF_UP
from django.core.exceptions import ValidationError
from .models import GradingScale


def calculate_result(mark: Decimal, maximum_mark: Decimal, scale: GradingScale) -> dict:
    if maximum_mark <= 0:
        raise ValidationError("Maximum mark must be greater than zero.")
    if mark < 0 or mark > maximum_mark:
        raise ValidationError("Mark is outside the allowed range.")
    percentage = ((mark / maximum_mark) * Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    band = scale.bands.filter(minimum__lte=percentage, maximum__gte=percentage).order_by("-minimum").first()
    if not band:
        raise ValidationError("The grading scale does not cover this percentage.")
    return {"percentage": percentage, "letter_grade": band.letter, "is_passing": band.is_passing, "gpa": band.gpa}
