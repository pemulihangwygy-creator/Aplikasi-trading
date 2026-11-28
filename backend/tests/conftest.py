import os
import tempfile

import pytest_asyncio
from httpx import ASGITransport, AsyncClient

# Ensure isolated test DB & simulated market mode before importing app modules
_tmp_dir = tempfile.mkdtemp(prefix="aetherquant_test_")
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_tmp_dir}/test.db"
os.environ["DATA_DIR"] = _tmp_dir
os.environ["MARKET_FEED_MODE"] = "simulated"
os.environ["ALLOW_LOCAL_AUTO_LOGIN"] = "true"

from app.core.database import init_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest_asyncio.fixture
async def client():
    await init_db()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
