from cryptography.fernet import Fernet

from app.core.security import (
    EncryptedVault,
    create_access_token,
    decode_access_token,
    hash_password,
    mask_secret,
    verify_password,
)
from app.engines.risk_guard import calculate_position_size


def test_password_hash_and_jwt_roundtrip():
    h = hash_password("SuperSecretTrading2026!")
    assert verify_password("SuperSecretTrading2026!", h) is True
    assert verify_password("WrongPassword", h) is False

    token = create_access_token("user-123", {"role": "operator"})
    decoded = decode_access_token(token)
    assert decoded is not None
    assert decoded["sub"] == "user-123"
    assert decoded["role"] == "operator"
    assert decode_access_token("invalid.token.xyz") is None


def test_encrypted_vault_roundtrip_and_masking():
    key = Fernet.generate_key().decode()
    v = EncryptedVault(key_override=key)
    api_key = "binance_live_abc123456789xyz"
    encrypted = v.encrypt(api_key)
    assert encrypted != api_key
    assert v.decrypt(encrypted) == api_key
    assert mask_secret(api_key).startswith("bina")
    assert mask_secret(api_key).endswith("9xyz")
    assert "abc123456789" not in mask_secret(api_key)


def test_atr_position_sizer_respects_risk_and_max_cap():
    qty = calculate_position_size(
        equity_usd=100_000.0,
        risk_pct=1.0,  # $1,000 max risk
        entry_price=50_000.0,
        stop_loss_price=49_000.0,  # 2% stop distance -> $50k notional capped at max_position_pct 25% = $25k = 0.5 BTC
        max_position_pct=25.0,
    )
    assert abs(qty - 0.5) < 1e-6

    qty_wide = calculate_position_size(
        equity_usd=100_000.0,
        risk_pct=1.0,  # $1,000 max risk
        entry_price=50_000.0,
        stop_loss_price=45_000.0,  # 10% stop distance -> $10k notional = 0.2 BTC
        max_position_pct=25.0,
    )
    assert abs(qty_wide - 0.2) < 1e-6
