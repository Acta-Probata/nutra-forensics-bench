"""Vitamin A (preformed retinol) versus beta-carotene (provitamin A) in the bench constants.

The same split is implemented in the site audit engine (src/lib/audit-engine.mjs) and in
acta-probata-mcp (constants.py + tools.py): beta-carotene has no EFSA UL, is never counted against the
3 000 ug RE retinol UL nor the Swiss retinol prohibition, and accepts only mass units.
"""

from nutra_forensics.constants import (
    BETA_CAROTENE_FRANCE_REFERENCE_MG,
    BETA_CAROTENE_SWITZERLAND_REFERENCE_MG,
    EFSA_UL,
    GENERIC_VITAMIN_A_IU_NOTE,
    NATIONAL_LIMITS,
    NUTRIENT_UNITS,
)


def test_vitamin_a_ul_is_the_retinol_ul_and_beta_carotene_has_none():
    assert EFSA_UL["vitamin_a"] == 3000.0
    assert NUTRIENT_UNITS["vitamin_a"] == "ug RE"
    assert EFSA_UL["beta_carotene"] is None
    assert NUTRIENT_UNITS["beta_carotene"] == "mg"


def test_national_limits_keep_retinol_and_provitamin_a_separate():
    assert NATIONAL_LIMITS["fr"]["values"]["vitamin_a"] == 1000.0
    assert NATIONAL_LIMITS["fr"]["values"]["beta_carotene"] == BETA_CAROTENE_FRANCE_REFERENCE_MG == 7.0
    assert NATIONAL_LIMITS["fr"]["binding"] is False
    assert NATIONAL_LIMITS["ch"]["values"]["vitamin_a"] == 0.0
    assert NATIONAL_LIMITS["ch"]["values"]["beta_carotene"] == BETA_CAROTENE_SWITZERLAND_REFERENCE_MG == 8.16
    assert NATIONAL_LIMITS["de"]["values"]["vitamin_a"] == 200.0


def test_generic_vitamin_a_iu_note_is_the_published_text():
    assert GENERIC_VITAMIN_A_IU_NOTE.startswith("Generic 'Vitamin A' in IU assumed as preformed retinol")
    assert "0.3 ug RE" in GENERIC_VITAMIN_A_IU_NOTE
    assert "3,000 ug RE" in GENERIC_VITAMIN_A_IU_NOTE
