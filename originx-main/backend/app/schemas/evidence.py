from pydantic import BaseModel


class Verification(BaseModel):
    digest_matches: bool
    signature_valid: bool
    signed_by_current_server_key: bool
    asset_integrity: bool
    notice: str
