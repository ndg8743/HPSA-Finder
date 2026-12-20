"""HRSA download locations and per-discipline facts."""

from __future__ import annotations

from dataclasses import dataclass

HRSA_BASE = "https://data.hrsa.gov/DataDownload/DD_Files"
SITES_FILE = "Health_Center_Service_Delivery_and_LookAlike_Sites.csv"
SITES_URL = f"{HRSA_BASE}/{SITES_FILE}"


@dataclass(frozen=True)
class Discipline:
    code: str
    label: str
    filename: str
    max_score: int
    class_match: str  # substring of "HPSA Discipline Class"
    default_profession: str

    @property
    def url(self) -> str:
        return f"{HRSA_BASE}/{self.filename}"


DISCIPLINES: dict[str, Discipline] = {
    "primary-care": Discipline(
        "primary-care",
        "Primary Care",
        "BCD_HPSA_FCT_DET_PC.csv",
        25,
        "Primary",
        "primary care physician",
    ),
    "dental": Discipline("dental", "Dental Health", "BCD_HPSA_FCT_DET_DH.csv", 26, "Dental", "dentist"),
    "mental-health": Discipline(
        "mental-health",
        "Mental Health",
        "BCD_HPSA_FCT_DET_MH.csv",
        25,
        "Mental",
        "psychiatrist",
    ),
}

# NHSC Loan Repayment gives top priority to sites at or above this score (primary care).
NHSC_PRIORITY_SCORE = 21

STATUS_DESIGNATED = "Designated"
STATUS_PROPOSED_WITHDRAWAL = "Proposed For Withdrawal"

SETTING_COL = "Health Center Service Delivery Site Location Setting Description"
BHCMIS_COL = "BHCMIS Organization Identification Number"
