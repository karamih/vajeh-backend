from django import forms
from django.conf import settings

from apps.core.exceptions import InvalidWordFormat
from apps.puzzles.models import StageLevel
from apps.words.normalization import normalize_and_validate
from apps.words.services import is_word_blocked


class PuzzleAdminForm(forms.ModelForm):
    """The admin types the word; the Word row is resolved in the admin's save_model."""

    word_text = forms.CharField(
        label="Word",
        max_length=60,
        help_text=(
            "A single English word, 2-30 letters (a-z). "
            "It is added to the dictionary if it does not exist yet."
        ),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "word_text" in self.fields and self.instance.pk and self.instance.word_id:
            self.fields["word_text"].initial = self.instance.word.text

    def clean_word_text(self) -> str:
        try:
            text = normalize_and_validate(self.cleaned_data["word_text"])
        except InvalidWordFormat as exc:
            raise forms.ValidationError(
                "Enter a single English word: 2-30 letters, a-z only."
            ) from exc
        if is_word_blocked(text):
            raise forms.ValidationError("This word is blocked and cannot be a puzzle target.")
        return text


class BulkStageForm(forms.Form):
    words = forms.CharField(
        label="Words",
        widget=forms.Textarea(attrs={"rows": 14, "cols": 40}),
        help_text="One word per line. Blank lines and lines starting with # are ignored.",
    )
    difficulty = forms.ChoiceField(
        choices=StageLevel.Difficulty.choices,
        initial=StageLevel.Difficulty.EASY,
        help_text="Applied to every stage created by this submission.",
    )
    approve = forms.BooleanField(
        required=False,
        label="Approve immediately",
        help_text="Runs the activation pipeline for each word and assigns stage numbers in order.",
    )

    def clean_words(self) -> list[str]:
        lines = [line.strip() for line in self.cleaned_data["words"].splitlines()]
        lines = [line for line in lines if line and not line.startswith("#")]
        if not lines:
            raise forms.ValidationError("Enter at least one word.")
        limit = settings.ADMIN_BULK_LIMIT
        if len(lines) > limit:
            raise forms.ValidationError(
                f"At most {limit} words per submission (each takes about a second to "
                f"activate). You entered {len(lines)}: submit them in several rounds."
            )
        return lines
