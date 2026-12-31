"""Publication state. Single function used by the publish route and the results route, so they cannot disagree.

The automated verdict is never rewritten by a review. A review adds a separate record. The publication decision is
derived from the automated verdict and the latest review:

- BLOCK is never publishable, whatever the review says.
- A latest review of reject or request_changes closes the gate, whatever the verdict.
- GO is publishable (unless the above applies).
- FLAG is publishable only after a reviewer approves.
"""
from app.database.models import Review

OUTCOME_TO_STATUS = {"approve": "approved", "reject": "rejected", "request_changes": "changes_requested"}


def publication_state(verdict: str, reviews: list[Review]) -> dict:
    latest = reviews[-1] if reviews else None  # reviews are ordered by creation time
    review_status = OUTCOME_TO_STATUS.get(latest.outcome, "none") if latest else "none"
    if verdict == "BLOCK":
        authorised, reason = False, "BLOCK is never publishable"
    elif review_status in ("rejected", "changes_requested"):
        authorised, reason = False, f"Latest review: {review_status}"
    elif verdict == "GO":
        authorised, reason = True, "Automated verdict GO"
    elif verdict == "FLAG":
        authorised = review_status == "approved"
        reason = "FLAG approved by a reviewer" if authorised else "FLAG needs reviewer approval"
    else:
        authorised, reason = False, "Unknown verdict"
    return {"automated_verdict": verdict, "review_status": review_status,
            "publication_authorized": authorised, "publication_reason": reason,
            "latest_review_id": str(latest.id) if latest else None}
