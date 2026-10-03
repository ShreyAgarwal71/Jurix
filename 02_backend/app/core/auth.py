from typing import Annotated

from fastapi import Depends, HTTPException


def require_research_user() -> str:
    """Integration seam: return verified provider identity after current terms acceptance.

    Khue's authentication integration must replace this deny-by-default implementation.
    Never accept a user ID from a request body or an unverified token.
    """
    raise HTTPException(status_code=401, detail="authentication_required")


ResearchUser = Annotated[str, Depends(require_research_user)]
