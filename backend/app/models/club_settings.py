from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.models.fields import Baht, EditForm, Handle

PromptPayType = Literal["phone", "national_id", "ewallet"]
PaymentMethod = Literal["promptpay", "bank_account", "bank_account_qr", "uploaded_qr"]


class ClubSettingsUpdate(EditForm):
    NOT_NULL = frozenset(
        {"payment_method", "promptpay_id", "promptpay_type", "default_court_fee_per_person", "default_shuttlecock_price_per_game", "pass_price", "default_buffet_price"}
    )

    payment_method: PaymentMethod | None = None
    promptpay_id: Handle | None = None
    promptpay_type: PromptPayType | None = None
    bank_name: Handle | None = None
    bank_account_number: Handle | None = None
    bank_account_name: Handle | None = None
    default_court_fee_per_person: Baht | None = None
    default_shuttlecock_price_per_game: Baht | None = None
    default_buffet_price: Baht | None = None
    pass_price: Annotated[int, Field(ge=1, le=100000)] | None = None


class ClubSettings(BaseModel):
    payment_method: PaymentMethod
    promptpay_id: str
    promptpay_type: PromptPayType
    bank_name: str | None = None
    bank_account_number: str | None = None
    bank_account_name: str | None = None
    uploaded_qr_url: str | None = None
    default_court_fee_per_person: float
    default_shuttlecock_price_per_game: float
    default_buffet_price: float = 250
    """What the buffet switch fills in when a night is opened (0053)."""
    pass_price: int = 249
    """Credits for a 30-day Niddeaw Pass (0045_niddeaw_pass.sql)."""
