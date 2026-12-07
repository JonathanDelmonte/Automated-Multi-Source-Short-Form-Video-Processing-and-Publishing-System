import os
import sys

# Make the repo root importable so tests can import the app modules directly.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Tests always run the app in self-host (BYOK) mode. app.py freezes
# BILLING_ENABLED at import time and load_dotenv never overrides an existing
# variable, so this must be set here — before any test module imports app — or
# the suite's behavior would depend on the developer's personal .env.
os.environ["BILLING_ENABLED"] = "0"

import pytest


@pytest.fixture(autouse=True)
def _sem_conexao_vencida_de_outro_teste():
    """A marca de conexao vencida do cofre `env` mora na memoria do processo
    (`publishers.base._VENCIDAS`, etapa 7.11): um teste que a pos nao pode
    deixar a conta do teste seguinte presa na fila manual."""
    yield
    base = sys.modules.get("publishers.base")
    if base is not None:
        base._VENCIDAS.clear()
